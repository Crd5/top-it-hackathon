"""Read-only checkpoint 2 audit. Outputs aggregates and worksheet row numbers."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import runpy

V1 = runpy.run_path(str(Path(__file__).resolve().parents[1] / "checkpoint-1/reproduce.py"))
SYMPTOMS = {
    "не проходит оплата картой", "нет связи у терминала", "ошибка 05 на терминале",
    "терминал не включается", "терминал завис", "не работает бесконтакт",
    "оплата телефоном не проходит", "пишет «отказ»", "черный экран",
    "терминал перезагружается сам", "не печатает чек",
}
REOPENED = {"переоткрыта", "открыта повторно", "повторно", "возобновлена"}


def label(value):
    return str(value or "").strip().lower()


def window(rows, start, minutes):
    return [row for row in rows if start <= row[0] < start + timedelta(minutes=minutes)]


def describe(rows):
    by_id = defaultdict(set)
    for _, _, ticket, point in rows:
        by_id[ticket].update([point] if point else [])
    linked = [next(iter(points)) for points in by_id.values() if len(points) == 1]
    return dict(events=len(rows), histories=len(by_id), linked=len(linked),
                points=len(set(linked)), conflicts=sum(len(p) > 1 for p in by_id.values()),
                rows=sorted(row[1] for row in rows))


def quarter_controls(rows, start, observed):
    """Compare the candidate with the same clock time on other quarter dates."""
    daily = Counter()
    same_weekday = Counter()
    control = V1["START"].replace(hour=start.hour, minute=start.minute,
                                  second=start.second, microsecond=start.microsecond)
    while control + timedelta(minutes=30) <= V1["END"]:
        if control.date() != start.date():
            summary = describe(window(rows, control, 30))
            for counts in (daily, same_weekday) if control.weekday() == start.weekday() else (daily,):
                counts["windows"] += 1
                counts["no_histories"] += summary["histories"] == 0
                counts["max_histories"] = max(counts["max_histories"], summary["histories"])
                counts["max_points"] = max(counts["max_points"], summary["points"])
                counts["at_least_as_many_histories"] += summary["histories"] >= observed["histories"]
                counts["at_least_as_many_points"] += summary["points"] >= observed["points"]
        control += timedelta(days=1)
    return {"same_clock": dict(daily), "same_clock_and_weekday": dict(same_weekday)}


def audit(sources, phone_rows):
    read = V1["source_rows"]
    point_rows = defaultdict(list)
    for n, r in read(sources, "00", "Торговые точки"):
        if r[0]:
            point_rows[str(r[0]).strip()].append(n)
    known_points = {point for point, rows in point_rows.items() if len(rows) == 1}
    serials = defaultdict(set)
    stock_rows = defaultdict(list)
    for n, r in read(sources, "00", "Терминалы (склад)"):
        if r[0]:
            serial = str(r[0]).strip().upper()
            serials[serial].add(str(r[3]).strip())
            stock_rows[serial].append(n)
    points = {serial: next(iter(matches)) for serial, matches in serials.items()
              if len(matches) == 1 and matches <= known_points}
    event_serials = {}
    grouped = defaultdict(list)
    raw = defaultdict(list)
    histories = defaultdict(list)
    seen = set()
    exclusions = Counter()
    for number, row in phone_rows:
        if str(row[0]).startswith("Итого строк:"):
            continue
        duplicate = row in seen
        seen.add(row)
        ticket = V1["normalize_ticket_id"](row[0])
        stamp = V1["parse_case_timestamp"](row[1], row[2])
        if not ticket or not stamp or not V1["START"] <= stamp < V1["END"]:
            exclusions["missing_id_or_outside_or_bad_date"] += 1
            continue
        if not duplicate:
            histories[ticket].append((stamp, number, row))
        symptom = label(row[10])
        if symptom not in SYMPTOMS or label(row[3]) != "телефон" or label(row[13]) not in {"новая", "создана"}:
            continue
        if stamp.time() == time() and not isinstance(row[2], time) and label(row[2]) not in {"00:00", "00:00:00", "00.00"}:
            exclusions["ambiguous_midnight_symptom_rows"] += 1
            continue
        serial = str(row[8]).strip().upper()
        event_serials[number] = serial
        event = (stamp, number, ticket, points.get(serial))
        raw[symptom].append(event)
        if not duplicate:
            grouped[symptom].append(event)
    candidates = []
    for symptom, rows in grouped.items():
        rows.sort()
        end = 0
        for index, (start, *_) in enumerate(rows):
            while end < len(rows) and rows[end][0] < start + timedelta(minutes=30):
                end += 1
            summary = describe(rows[index:end])
            candidates.append((summary["points"], summary["histories"], start, symptom))
    best = []
    for _, _, start, symptom in sorted(candidates, reverse=True):
        if any(abs(start - old) < timedelta(hours=2) for old, _ in best):
            continue
        best.append((start, symptom))
        if len(best) == 2:
            break
    clusters = []
    for start, symptom in best:
        clusters.append(dict(start=start.isoformat(), timezone="MSK UTC+03:00", symptom=symptom,
            windows={m: describe(window(grouped[symptom], start, m)) for m in (15, 30, 60)},
            raw_30=describe(window(raw[symptom], start, 30)),
            earlier_week=describe(window(grouped[symptom], start - timedelta(days=7), 30))))
    causes = Counter(histories=len(histories))
    for events in histories.values():
        values = [r for _, _, r in events]
        states = {label(r[13]) for r in values}
        causes["line2"] += any(label(r[15]).startswith("2л") for r in values)
        causes["reopened"] += bool(states & REOPENED)
        causes["serial_missing"] += not any(r[8] for r in values)
        causes["bank_wait"] += "ожидает банк" in states
        finance = any(label(r[11]) in {"финансы", "деньги", "фин. вопрос", "зачисление", "не зачислено", "расхождение"} for r in values)
        causes["finance_category"] += finance
        causes["finance_and_bank_wait"] += finance and "ожидает банк" in states
    for cluster, (start, symptom) in zip(clusters, best):
        main_rows = window(grouped[symptom], start, 30)
        cluster["registration_times_msk"] = {
            number: stamp.isoformat() for stamp, number, _, _ in main_rows
        }
        short_windows = [
            (stamp, describe(window(main_rows, stamp, 15)))
            for stamp in sorted({row[0] for row in main_rows})
        ]
        short_start, short_summary = max(
            short_windows, key=lambda item: (item[1]["points"], item[1]["histories"])
        )
        cluster["best_15_within_main_sample"] = {
            "start": short_start.isoformat(),
            "end": (short_start + timedelta(minutes=15)).isoformat(),
            **short_summary,
        }
        cluster["quarter_controls"] = quarter_controls(
            grouped[symptom], start, cluster["windows"][30]
        )
        cluster["point_source_rows"] = {
            number: {"stock": stock_rows[serial], "point": point_rows[points[serial]]}
            for number in cluster["windows"][30]["rows"]
            if (serial := event_serials[number]) in points
        }
        cluster["other_channels"] = corroboration(sources, start, symptom)
    forecast = {
        name: float((45 * (1 - Decimal(share))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
        for name, share in {"conservative": "0.20", "base": "0.35"}.items()
    }
    baseline = V1["audit"](sources)
    return dict(clusters=clusters, exclusions=dict(exclusions), causes=dict(causes),
                forecast=forecast, baseline=baseline)


def corroboration(sources, start, symptom):
    """Count literal symptom matches separately by channel without merging histories."""
    result = {}
    sheets = (("02", "Почта (support@)", (5, 6)),
              ("02", "Форма ЛК", (5, 6)),
              ("03", "Чат-бот (лог сообщений)", (4,)))
    for prefix, sheet, columns in sheets:
        rows = []
        groups = set()
        seen = set()
        for number, row in V1["source_rows"](sources, prefix, sheet):
            if row in seen:
                continue
            seen.add(row)
            if symptom not in " ".join(label(row[i]) for i in columns):
                continue
            if prefix == "03" and label(row[2]) not in {"client", "user", "клиент"}:
                continue
            try:
                stamp = (datetime.fromtimestamp(float(row[1]), V1["TZ"]).replace(tzinfo=None)
                         if prefix == "03" else V1["parse_case_timestamp"](row[1]))
            except (ValueError, TypeError, OverflowError, OSError):
                continue
            if stamp and start <= stamp < start + timedelta(minutes=30):
                rows.append(number)
                if label(row[0]):
                    groups.add(str(row[0]))
        result[sheet] = dict(rows=rows, histories=len(groups))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sources", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(audit(args.sources, V1["source_rows"](args.sources, "01", "Выгрузка", 4)),
                     ensure_ascii=False, indent=2))
