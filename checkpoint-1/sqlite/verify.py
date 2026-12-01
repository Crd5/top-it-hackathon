#!/usr/bin/env python3
"""Проверка реальных SQL-ограничений в новой БД (только стандартная библиотека)."""
import sqlite3
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def verify(db):
    assert db.execute('PRAGMA foreign_keys').fetchone()[0] == 1
    assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
    assert not db.execute('PRAGMA foreign_key_check').fetchall()
    assert db.execute('SELECT count(*) FROM service').fetchone()[0] == 10
    assert db.execute('SELECT count(*) FROM request').fetchone()[0] == 3
    assert db.execute("SELECT due_at FROM sla_clock WHERE id='SLA-01-R'").fetchone()[0] == '2026-09-05T00:05:00+03:00'
    assert db.execute("SELECT due_at FROM sla_clock WHERE id='SLA-01-S'").fetchone()[0] == '2026-09-05T03:50:00+03:00'
    assert db.execute("SELECT outcome FROM v_obligations WHERE id='SLA-01-S'").fetchone()[0] == 'В срок'
    assert db.execute("SELECT outcome FROM v_obligations WHERE id='SLA-02-S'").fetchone()[0] == 'Открытая просрочка'
    assert db.execute("SELECT status FROM repair_task WHERE id='REP-01'").fetchone()[0] == 'В работе'
    assert db.execute("SELECT client_id,service_id FROM request WHERE id='REQ-03'").fetchone() == (None,None)
    assert db.execute("SELECT owner_id FROM request WHERE id='REQ-01'").fetchone()[0] == 'EMP-TECH'
    assert db.execute("SELECT status FROM assignment WHERE id='A-02'").fetchone()[0] == 'Предложено'
    # Каждая попытка выполняется в savepoint: даже успешное нарушение не портит fixture.
    bad = [
        ('удаление снимка SLA', "DELETE FROM sla_clock WHERE id='SLA-03-R'"),
        ('переписывание события', "UPDATE interaction SET content='Иной результат' WHERE id='EV-03'"),
        ('NULL первичный ключ', "INSERT INTO support_group VALUES (NULL,'Новая группа')"),
        ('решение назначения неизменно', "UPDATE assignment SET from_owner_id='EMP-TECH' WHERE id='A-01'"),
        ('чужая точка/клиент', "UPDATE request SET client_id='CLI-02' WHERE id='REQ-01'"),
        ('чужой договор/точка', "UPDATE coverage SET client_id='CLI-02' WHERE id='COV-01'"),
        ('чужой контакт', "UPDATE request SET contact_id='CON-02' WHERE id='REQ-01'"),
        ('первое время неизменно', "UPDATE request SET first_contact_at='2026-09-05T01:00:00+03:00' WHERE id='REQ-01'"),
        ('сроки неизменны', "UPDATE sla_clock SET due_at='2026-09-06T03:50:00+03:00' WHERE id='SLA-01-S'"),
        ('стабильный ID', "UPDATE request SET id='OTHER' WHERE id='REQ-03'"),
        ('смена владельца без принятия', "UPDATE request SET owner_id='EMP-FIN' WHERE id='REQ-01'"),
        ('неполный intake не решён', "UPDATE request SET status='Решено' WHERE id='REQ-03'"),
        ('принятие без автора', "UPDATE assignment SET status='Принято',decided_at='2026-09-05T00:16:00+03:00',accepted_by=NULL WHERE id='A-02'"),
        ('принятое назначение при INSERT', "INSERT INTO assignment SELECT 'A-BAD',request_id,from_owner_id,to_owner_id,to_queue_id,offered_at,actor_id,reason,status,decided_at,accepted_by,applied_at FROM assignment WHERE id='A-01'"),
        ('дубль нарушения', "INSERT INTO breach SELECT 'B-DUP',clock_id,detected_at,observed_at,evidence FROM breach LIMIT 1"),
        ('пересечение размещений', "INSERT INTO deployment VALUES ('D-BAD','TERM-01','POINT-01','2026-09-01T00:00:00+03:00',NULL,1,'демо')"),
        ('пересечение покрытия', "INSERT INTO coverage SELECT 'COV-BAD',contract_id,client_id,point_id,tariff_id,valid_from,valid_to,policy_version,evidence FROM coverage LIMIT 1"),
        ('неверный тариф очереди', "UPDATE request SET queue_id='2Л-Т-BASE' WHERE id='REQ-01'"),
        ('SLA с нового контакта', "INSERT INTO sla_clock SELECT 'SLA-BAD',request_id,kind,scope,coverage_id,tariff_snapshot,priority_snapshot,policy_version,calendar_snapshot,timezone, '2026-09-05T00:00:00+03:00',budget_minutes,due_at,NULL,NULL FROM sla_clock WHERE id='SLA-01-R'"),
    ]
    for name, sql in bad:
        db.execute('SAVEPOINT negative')
        try:
            db.execute(sql)
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError('Не отклонено: '+name)
        finally:
            db.execute('ROLLBACK TO negative')
            db.execute('RELEASE negative')
    print(f'OK: integrity_check, foreign_key_check, 10 сценарных проверок, {len(bad)} отрицательных проверок')

if __name__ == '__main__':
    import sys

    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('PRAGMA foreign_keys=ON')
        if len(sys.argv) == 2:
            source_uri = Path(sys.argv[1]).resolve().as_uri() + '?mode=ro'
            with closing(sqlite3.connect(source_uri, uri=True)) as source:
                source.backup(db)
        else:
            for name in ('schema.sql', 'demo-data.sql'):
                db.executescript((ROOT / name).read_text(encoding='utf-8'))
        verify(db)
