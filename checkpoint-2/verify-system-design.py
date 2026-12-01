#!/usr/bin/env python3
"""Приёмочные примеры модели v2 на локальном минимальном контракте SQLite."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path


DATABASE_V1 = Path(__file__).resolve().parents[1] / 'checkpoint-1/sqlite/platilegko-v1.sqlite'


def one(db, sql, parameters=()):
    row = db.execute(sql, parameters).fetchone()
    assert row is not None, sql
    return row


def night_s01(v1, db):
    first, registered, owner, queue, result, evidence = one(v1, '''
        SELECT first_contact_at, registered_at, owner_id, queue_id, result_at, result_evidence
        FROM request WHERE id='REQ-01'
    ''')
    assert (owner, queue, result[11:16]) == ('EMP-TECH', '2Л-Т-PLUS', '03:45')
    assert 'DEMO-TEST-01' in evidence
    first, registered = map(datetime.fromisoformat, (first, registered))
    assert registered - first == timedelta(minutes=2)
    clocks = v1.execute('''
        SELECT kind, start_at, due_at, fulfilled_at, fulfillment_event_id
        FROM sla_clock WHERE request_id='REQ-01' ORDER BY id
    ''').fetchall()
    assert len(clocks) == 2
    for clock, minutes, event_id in zip(clocks, (15, 240), ('EV-02', 'EV-03')):
        _, started, due, fulfilled, event = clock
        assert datetime.fromisoformat(started) == first
        assert datetime.fromisoformat(due) == first + timedelta(minutes=minutes)
        assert datetime.fromisoformat(fulfilled) <= datetime.fromisoformat(due)
        assert event == event_id
    assert clocks[0][3][11:16] == '23:58'
    assert one(v1, "SELECT decided_at, applied_at FROM assignment WHERE id='A-01'")[1][11:16] == '23:54'
    assert one(v1, "SELECT service_id, status FROM repair_task WHERE id='REP-01'") == ('S07', 'В работе')

    reserve_due = first + timedelta(minutes=5)
    db.execute('''CREATE TABLE reserve_dispatch (
        request_id TEXT NOT NULL, episode_id TEXT NOT NULL, stage TEXT NOT NULL,
        recipient_id TEXT NOT NULL, due_at TEXT NOT NULL,
        PRIMARY KEY (request_id, episode_id, stage, recipient_id)
    )''')
    attempts = [
        ('no-answer', first, registered, None, first + timedelta(minutes=4)),
        ('no-answer', first, registered, None, reserve_due),
        ('no-answer', first, registered, None, reserve_due),
        ('accepted', first, registered, reserve_due, reserve_due),
        ('late-classification', first, reserve_due + timedelta(minutes=1), None, reserve_due + timedelta(minutes=1)),
    ]
    worsened = first + timedelta(hours=1)
    attempts.extend([
        ('worsened', worsened, worsened, None, worsened + timedelta(minutes=4)),
        ('worsened', worsened, worsened, None, worsened + timedelta(minutes=5)),
    ])
    for episode, basis, classified, applied, now in attempts:
        due_at = basis + timedelta(minutes=5)
        if now >= max(due_at, classified) and (applied is None or applied > now):
            db.execute('''INSERT INTO reserve_dispatch VALUES ('REQ-01', ?, 'backup', 'EMP-L3', ?)
                          ON CONFLICT DO NOTHING''', (episode, due_at.isoformat()))
    assert db.execute('SELECT episode_id, due_at FROM reserve_dispatch ORDER BY episode_id').fetchall() == [
        ('late-classification', reserve_due.isoformat()), ('no-answer', reserve_due.isoformat()),
        ('worsened', (worsened + timedelta(minutes=5)).isoformat())]
    print('OK 1. S01: 23:50 → 00:05 / 03:50, результат в 03:45, S07 открыт, один вызов на ветке 23:55')


def waiting_for_bank(v1):
    assert one(v1, "SELECT status, group_id, owner_id FROM request WHERE id='REQ-02'") == (
        'Ожидает внешнюю сторону', '2Л-Ф', 'EMP-FIN')
    assert one(v1, "SELECT reply_status, reply_event_id FROM bank_handoff WHERE request_id='REQ-02'") == (
        'В обработке', 'EV-06')
    assert one(v1, '''SELECT due_at, response_event_id, terms_status FROM financial_response
                      WHERE request_id='REQ-02' ''') == ('2026-09-09T10:00:00+03:00', 'EV-04', 'Требует подтверждения')
    assert one(v1, "SELECT due_at, fulfilled_at, outcome FROM v_obligations WHERE id='SLA-02-S'") == (
        '2026-09-07T14:00:00+03:00', None, 'Открытая просрочка')
    assert one(v1, "SELECT count(*) FROM sla_pause WHERE clock_id='SLA-02-S'") == (0,)
    assert one(v1, "SELECT count(*) FROM breach WHERE clock_id='SLA-02-S'") == (1,)
    assert one(v1, 'SELECT status, free_months FROM benefit JOIN benefit_link ON benefit.id=benefit_id '
                   "WHERE breach_id='BREACH-02'") == ('На проверке', 0)
    print('OK 2. S03: ответ банка промежуточный, решение открыто и просрочено, компенсация на проверке')


def apply_processing_event(db, event_id, external_id, occurred_at, revision, state, *, replay=False):
    payload = (external_id, occurred_at, revision, state)
    with db:
        existing = db.execute('''SELECT external_id, occurred_at, revision, state, outcome
                                 FROM processing_history WHERE event_id=?''', (event_id,)).fetchone()
        if existing is None:
            db.execute("INSERT INTO processing_history VALUES (?, ?, ?, ?, ?, 'quarantined')", (event_id, *payload))
        else:
            if existing[:4] != payload:
                return 'conflict'
            if not replay or existing[4] != 'quarantined':
                return existing[4]

        mapping = db.execute('SELECT asset_id FROM processing_mapping WHERE external_id=?', (external_id,)).fetchone()
        if mapping is None:
            return 'quarantined'
        (asset_id,) = mapping
        current = db.execute('SELECT state, occurred_at FROM processing_current WHERE asset_id=? AND revision=?',
                             (asset_id, revision)).fetchone()
        if current is not None and current != (state, occurred_at):
            return 'quarantined'
        changed = db.execute('''
            INSERT INTO processing_current VALUES (?, ?, ?, ?)
            ON CONFLICT (asset_id) DO UPDATE SET
                revision=excluded.revision, state=excluded.state, occurred_at=excluded.occurred_at
            WHERE excluded.revision > processing_current.revision
        ''', (asset_id, revision, state, occurred_at)).rowcount
        outcome = 'applied' if changed else 'historical'
        db.execute('UPDATE processing_history SET outcome=? WHERE event_id=?', (outcome, event_id))
        if changed:
            db.execute('INSERT INTO processing_effect VALUES (?)', (event_id,))
        return outcome


def processing(db):
    db.executescript('''
        CREATE TABLE processing_history (event_id TEXT NOT NULL PRIMARY KEY,
            external_id TEXT NOT NULL, occurred_at TEXT NOT NULL, revision INTEGER NOT NULL,
            state TEXT NOT NULL, outcome TEXT NOT NULL);
        CREATE TABLE processing_current (asset_id TEXT NOT NULL PRIMARY KEY,
            revision INTEGER NOT NULL, state TEXT NOT NULL, occurred_at TEXT NOT NULL);
        CREATE TABLE processing_mapping (external_id TEXT NOT NULL PRIMARY KEY, asset_id TEXT NOT NULL);
        INSERT INTO processing_mapping VALUES ('ext-1', 'TERM-01');
        CREATE TABLE processing_effect (event_id TEXT NOT NULL PRIMARY KEY);
        CREATE TABLE processing_reader (cursor TEXT NOT NULL, last_success TEXT NOT NULL, stale INTEGER NOT NULL);
        INSERT INTO processing_reader VALUES ('p9', '2026-09-04T23:54:00+03:00', 0);
    ''')
    page = [('p11', 'ext-1', '23:52', 11, 'offline'), ('p12', 'ext-1', '23:54', 12, 'online'),
            ('p10', 'ext-1', '23:51', 10, 'offline')]
    assert apply_processing_event(db, *page[0]) == 'applied'
    assert apply_processing_event(db, *page[0]) == 'applied'
    assert apply_processing_event(db, 'p11', 'ext-1', '23:52', 11, 'online') == 'conflict'
    assert apply_processing_event(db, *page[1]) == 'applied'
    assert apply_processing_event(db, *page[2]) == 'historical'
    cursor, saved_success = one(db, 'SELECT cursor, last_success FROM processing_reader')
    last_success = datetime.fromisoformat(saved_success)
    failed_read_at = last_success + timedelta(minutes=6)
    db.execute('UPDATE processing_reader SET stale=?', (failed_read_at - last_success > timedelta(minutes=5),))
    assert one(db, 'SELECT cursor, stale FROM processing_reader') == ('p9', 1)
    assert one(db, 'SELECT revision, state, occurred_at FROM processing_current') == (12, 'online', '23:54')
    assert cursor == 'p9'
    for event, expected in zip(page, ('applied', 'applied', 'historical')):
        assert apply_processing_event(db, *event) == expected
    db.execute("UPDATE processing_reader SET cursor='p12', last_success=?, stale=0", (failed_read_at.isoformat(),))
    assert one(db, 'SELECT cursor, stale FROM processing_reader') == ('p12', 0)
    assert one(db, 'SELECT count(*) FROM processing_history') == (3,)
    assert one(db, "SELECT occurred_at FROM processing_history WHERE event_id='p10'") == ('23:51',)
    unknown = ('p13', 'ext-2', '23:55', 13, 'online')
    assert apply_processing_event(db, *unknown) == 'quarantined'
    db.execute("INSERT INTO processing_mapping VALUES ('ext-2', 'TERM-02')")
    assert apply_processing_event(db, *unknown) == 'quarantined'
    assert apply_processing_event(db, *unknown, replay=True) == 'applied'
    assert apply_processing_event(db, *unknown, replay=True) == 'applied'
    assert one(db, "SELECT count(*) FROM processing_effect WHERE event_id='p13'") == (1,)
    print('OK 3. Процессинг: online rev. 12 сохранён, повтор страницы не дублирует факты, карантин применён один раз')


def reserve(db, operation_id, expected_version, asset_id):
    existing = db.execute('SELECT version, asset_id, state FROM warehouse_reserve WHERE operation_id=?',
                          (operation_id,)).fetchone()
    if existing is not None:
        return existing[2] if existing[:2] == (expected_version, asset_id) else 'conflict'
    version, current_asset = one(db, 'SELECT version, asset_id FROM warehouse_stock')
    active = db.execute("SELECT 1 FROM warehouse_reserve WHERE asset_id=? AND state='reserved'", (asset_id,)).fetchone()
    if (expected_version, asset_id) != (version, current_asset):
        state = 'stale'
    else:
        state = 'unavailable' if active else 'reserved'
    db.execute('INSERT INTO warehouse_reserve VALUES (?, ?, ?, ?)', (operation_id, expected_version, asset_id, state))
    return state


def warehouse(db):
    db.executescript('''
        CREATE TABLE warehouse_stock (version INTEGER NOT NULL, asset_id TEXT NOT NULL);
        INSERT INTO warehouse_stock VALUES (42, 'TERM-02');
        CREATE TABLE warehouse_reserve (operation_id TEXT NOT NULL PRIMARY KEY,
            version INTEGER NOT NULL, asset_id TEXT NOT NULL, state TEXT NOT NULL);
        CREATE UNIQUE INDEX active_reserve ON warehouse_reserve(asset_id) WHERE state='reserved';
        CREATE TABLE replacement (visit_id TEXT NOT NULL PRIMARY KEY, evidence TEXT NOT NULL, verified_at TEXT NOT NULL);
        CREATE TABLE deployment_test (asset_id TEXT NOT NULL, point_id TEXT NOT NULL,
            valid_from TEXT NOT NULL, valid_to TEXT, PRIMARY KEY(asset_id, valid_from));
        INSERT INTO deployment_test VALUES ('TERM-01', 'POINT-01', '2026-09-04T00:00', NULL);
    ''')
    observed = datetime.fromisoformat('2026-09-04T23:30:00+03:00')
    assert observed + timedelta(minutes=25) > observed + timedelta(minutes=15)
    assert reserve(db, 'reserve-old', 41, 'TERM-02') == 'stale'
    assert reserve(db, 'reserve-new', 42, 'TERM-02') == 'reserved'
    assert reserve(db, 'reserve-new', 42, 'TERM-02') == 'reserved'
    assert reserve(db, 'competing-key', 42, 'TERM-02') == 'unavailable'
    assert one(db, "SELECT count(*) FROM warehouse_reserve WHERE state='reserved'") == (1,)
    assert one(db, 'SELECT count(*) FROM replacement') == (0,)
    installed = '2026-09-05T03:30'
    for _ in range(2):
        with db:
            new_act = db.execute("INSERT INTO replacement VALUES ('VIS-01', 'DEMO-TEST-01', '03:45') ON CONFLICT DO NOTHING")
            if new_act.rowcount:
                db.execute("UPDATE deployment_test SET valid_to=? WHERE asset_id='TERM-01' AND valid_to IS NULL", (installed,))
                db.execute("INSERT INTO deployment_test VALUES ('TERM-02', 'POINT-01', ?, NULL)", (installed,))
    assert db.execute('SELECT evidence, verified_at FROM replacement').fetchall() == [('DEMO-TEST-01', '03:45')]
    for at, expected in [('2026-09-05T03:29', 'TERM-01'), (installed, 'TERM-02')]:
        assert db.execute('''SELECT asset_id FROM deployment_test
                             WHERE valid_from<=? AND (valid_to IS NULL OR valid_to>?)''', (at, at)).fetchall() == [(expected,)]
    print('OK 4. Склад: старая версия отклонена, один резерв, акт подмены меняет историю размещения один раз')


def ambiguous_terminal(v1, db):
    db.executescript('''
        CREATE TABLE terminal_candidates (reported_serial TEXT NOT NULL, asset_id TEXT NOT NULL);
        INSERT INTO terminal_candidates VALUES ('DEMO-SHARED', 'CAND-01'), ('DEMO-SHARED', 'CAND-02');
    ''')
    assert one(db, "SELECT count(*) FROM terminal_candidates WHERE reported_serial='DEMO-SHARED'") == (2,)
    assert one(v1, "SELECT count(*) FROM request_terminal WHERE request_id='REQ-03'") == (0,)
    assert one(v1, "SELECT status, queue_id, coverage_id FROM request WHERE id='REQ-03'") == (
        'Классификация', 'CLARIFY', None)
    times = v1.execute('''SELECT scope, start_at, due_at FROM sla_clock
                          WHERE request_id='REQ-03' ORDER BY due_at''').fetchall()
    assert times == [('Защитный', '2026-09-08T21:00:00+03:00', '2026-09-08T21:15:00+03:00'),
                     ('Защитный', '2026-09-08T21:00:00+03:00', '2026-09-09T01:00:00+03:00')]
    print('OK 5. Спорная КЕ: два кандидата, нет подтверждённой привязки, уточнение с защитными сроками')


def unique_effects(db):
    db.executescript('''
        CREATE TABLE notification_trigger (event_id TEXT NOT NULL PRIMARY KEY,
            kind TEXT NOT NULL, request_id TEXT NOT NULL);
        CREATE TABLE notification_outbox (incident_id TEXT NOT NULL, request_id TEXT NOT NULL,
            phase TEXT NOT NULL, recipient_id TEXT NOT NULL,
            PRIMARY KEY (incident_id, request_id, phase, recipient_id));
        CREATE TABLE breach (series_id TEXT NOT NULL PRIMARY KEY, clock_id TEXT NOT NULL, detected_at TEXT NOT NULL);
    ''')
    events = [
        ('E-CONFIRM', 'INCIDENT_CONFIRMED', 'REQ-01', 'start', 'CON-01'),
        ('E-LINK-01', 'INCIDENT_LINKED', 'REQ-01', 'start', 'CON-01'),
        ('E-LINK-01', 'INCIDENT_LINKED', 'REQ-01', 'start', 'CON-01'),
        ('E-RESTORE', 'INCIDENT_RESTORED', 'REQ-01', 'restored', 'CON-01'),
        ('E-LINK-04', 'INCIDENT_LINKED', 'REQ-04', 'restored', 'CON-04'),
        ('E-LINK-04', 'INCIDENT_LINKED', 'REQ-04', 'restored', 'CON-04'),
    ]
    for event_id, kind, request_id, phase, recipient_id in events:
        with db:
            db.execute('INSERT INTO notification_trigger VALUES (?, ?, ?) ON CONFLICT DO NOTHING',
                       (event_id, kind, request_id))
            db.execute("INSERT INTO notification_outbox VALUES ('INC-01', ?, ?, ?) ON CONFLICT DO NOTHING",
                       (request_id, phase, recipient_id))
    assert one(db, "SELECT count(*) FROM notification_trigger WHERE kind IN ('INCIDENT_CONFIRMED', 'INCIDENT_LINKED') "
                   "AND request_id='REQ-01'") == (2,)
    assert db.execute('''SELECT request_id, phase FROM notification_outbox
                         ORDER BY request_id, phase''').fetchall() == [
        ('REQ-01', 'restored'), ('REQ-01', 'start'), ('REQ-04', 'restored')]

    deadline = datetime.fromisoformat('2026-09-05T03:50:00+03:00')
    for clock_id, result in [('v1', deadline), ('v1', deadline + timedelta(minutes=10)),
                             ('v2', deadline + timedelta(minutes=10))]:
        if result > deadline:
            db.execute("INSERT INTO breach VALUES ('clock-series', ?, ?) ON CONFLICT DO NOTHING",
                       (clock_id, result.isoformat()))
        else:
            assert one(db, 'SELECT count(*) FROM breach') == (0,)
    assert db.execute('SELECT series_id, clock_id FROM breach').fetchall() == [('clock-series', 'v1')]
    print('OK 6. Повтор: одна запись на фазу и адресата, события сохранены, одно нарушение по серии')


def main():
    with closing(sqlite3.connect(DATABASE_V1.as_uri() + '?mode=ro', uri=True)) as v1:
        with closing(sqlite3.connect(':memory:')) as db:
            night_s01(v1, db)
            waiting_for_bank(v1)
            processing(db)
            warehouse(db)
            ambiguous_terminal(v1, db)
            unique_effects(db)
    print('Пройдены 6 локальных проверок. Требуется Python 3.8+ и SQLite 3.24+.')


if __name__ == '__main__':
    main()
