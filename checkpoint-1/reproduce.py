"""Read-only audit. Run from case folder: python3 checkpoint-1/reproduce.py
Requires openpyxl. Prints aggregated JSON, no contacts or free text. Files selected by unique prefix.
"""

import argparse
import json
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from openpyxl import load_workbook

DEFAULT_SOURCES = Path(__file__).resolve().parent.parent
TZ = timezone(timedelta(hours=3))
START = datetime(2026, 7, 1)
END = datetime(2026, 10, 1)


def source_workbook(source_dir, prefix):
    """Select one workbook by its stable numeric filename prefix."""
    matches = list(source_dir.glob(f"{prefix}_*.xlsx"))
    if len(matches) != 1:
        raise ValueError(
            f"Expected one {prefix}_*.xlsx workbook in {source_dir}, found {len(matches)}"
        )
    return matches[0]


def source_rows(source_dir, prefix, sheet, header=1):
    workbook = load_workbook(
        source_workbook(source_dir, prefix), read_only=True, data_only=True
    )
    try:
        data_rows = workbook[sheet].iter_rows(min_row=header + 1, values_only=True)
        for row_number, values in enumerate(data_rows, header + 1):
            if any(value is not None for value in values):
                yield row_number, values
    finally:
        workbook.close()


def normalize_ticket_id(x):
    if x is None:
        return None
    s = str(x).upper().translate(str.maketrans({"Т": "T", "К": "K"}))
    s = re.sub("\\s+", "", s)
    m = re.fullmatch("(?:TK-?)?(\\d+)(?:\\.0)?", s)
    return "TK-" + str(int(m[1])).zfill(6) if m else s


def parse_case_timestamp(x, t=None, yearless=False):
    """Return Moscow-local naive time; retain date-only precision when time is absent."""
    if isinstance(x, datetime):
        d = x
    elif x is None:
        return None
    else:
        s = str(x).strip()
        s = re.sub("^(?:Пн|Вт|Ср|Чт|Пт|Сб|Вс)\\s+", "", s)
        d = None
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            pass
        if d is None:
            for f in (
                "%d.%m.%Y %H:%M:%S",
                "%d.%m.%Y %H:%M",
                "%d.%m.%Y",
                "%m/%d/%y",
                "%d.%m.%y",
            ):
                try:
                    d = datetime.strptime(s, f)
                    break
                except ValueError:
                    pass
        if d is None and yearless:
            months = {
                "янв": 1,
                "фев": 2,
                "мар": 3,
                "апр": 4,
                "май": 5,
                "июн": 6,
                "июл": 7,
                "авг": 8,
                "сен": 9,
                "окт": 10,
                "ноя": 11,
                "дек": 12,
            }
            m = re.fullmatch("(\\d{1,2})\\s+([а-я]+)", s.lower())
            try:
                if m:
                    d = datetime(2026, months[m[2][:3]], int(m[1]))
                elif re.fullmatch("\\d{1,2}\\.\\d{1,2}", s):
                    d = datetime.strptime(s + ".2026", "%d.%m.%Y")
            except (ValueError, KeyError):
                pass
        if d is None:
            return None
    if d.tzinfo:
        d = d.astimezone(TZ).replace(tzinfo=None)
    if d.time() == time() and t is not None:
        try:
            tt = t if isinstance(t, time) else None
            if tt is None:
                for fmt in ("%H:%M", "%H.%M", "%H:%M:%S"):
                    try:
                        tt = datetime.strptime(str(t).strip(), fmt).time()
                        break
                    except ValueError:
                        pass
            if tt is None:
                raise ValueError("Unrecognized separate time")
            d = datetime.combine(d.date(), tt)
        except (ValueError, TypeError):
            pass
    return d


def audit(source_dir):
    """Calculate aggregate evidence without modifying or publishing source rows."""
    out = {}
    phone = defaultdict(list)
    variants = defaultdict(set)
    seen = {}
    duplicate_examples = []
    raw_missing = 0
    dup = missing = footer = 0
    sources = Counter()
    bad = outwindow = 0
    for n, r in source_rows(source_dir, "01", "Выгрузка", 4):
        if str(r[0]).startswith("Итого строк:"):
            footer += 1
            continue
        sources[str(r[3])] += 1
        raw_missing += r[0] is None
        if r in seen:
            dup += 1
            if len(duplicate_examples) < 3:
                duplicate_examples.append([seen[r], n])
            continue
        seen[r] = n
        key = normalize_ticket_id(r[0])
        d = parse_case_timestamp(r[1], r[2])
        bad += d is None
        outwindow += bool(d and (not START <= d < END))
        if key is None:
            missing += 1
            continue
        variants[key].add((type(r[0]).__name__, str(r[0])))
        phone[key].append((d, n, r))
    closed = {
        "закрыто",
        "закрыта",
        "архив",
        "решено",
        "сделано",
        "ок",
        "выполнено",
        "решена",
    }
    reopened = {"переоткрыта", "открыта повторно", "повторно", "возобновлена"}
    cancelled = {"отменена", "ошибочно создана", "дубль", "отмена"}
    closed_statuses = {"закрыто", "закрыта"}
    strict_closed = closed_statuses | {"решено", "решена"}
    metrics = Counter()
    closed_categories = Counter()
    durations = []
    strict_durations = []
    line2_sensitivity = defaultdict(Counter)
    month = Counter()
    cats = Counter()
    newest = Counter()
    hours = Counter()
    invalid_ticket = 0
    confirmed_phone = 0
    for events in phone.values():
        valid = [e for e in events if e[0] and START <= e[0] < END]
        if not valid:
            invalid_ticket += 1
            continue
        valid.sort(key=lambda e: (e[0], e[1]))
        first, last = (valid[0], valid[-1])
        month[first[0].strftime("%Y-%m")] += 1
        states = [str(e[2][13]).strip().lower() for e in valid]
        lines = {str(e[2][15]) for e in valid}
        has_line2 = any(x.startswith("2Л") for x in lines)
        phone_labeled = any(e[2][3] == "Телефон" for e in valid)
        cohorts = ["all", "month_" + first[0].strftime("%Y-%m")]
        if states[-1] not in cancelled:
            cohorts.append("excluding_latest_cancelled")
        if states[-1] in closed:
            cohorts.append("latest_terminal")
        if phone_labeled:
            cohorts.append("phone_labeled")
        for cohort in cohorts:
            line2_sensitivity[cohort]["histories"] += 1
            line2_sensitivity[cohort]["any_line2"] += has_line2
        metrics["tickets_with_valid_time"] += 1
        metrics["any_reopen"] += bool(set(states) & reopened)
        metrics["any_line2"] += has_line2
        metrics["any_missing_line"] += "None" in lines
        metrics["all_missing_line"] += lines == {"None"}
        metrics["latest_resolved"] += states[-1] in closed
        metrics["latest_cancelled"] += states[-1] in cancelled
        metrics["single_event"] += len(valid) == 1
        metrics["any_missing_serial"] += all(not e[2][8] for e in valid)
        confirmed_phone += phone_labeled
        cat = next(
            (str(e[2][11]).strip().lower() for e in reversed(valid) if e[2][11]),
            "нет категории",
        )
        cats[cat] += 1
        metrics["other"] += cat in {"прочее", "другое"}
        metrics["category_missing"] += cat == "нет категории"
        if states[-1] in closed_statuses:
            closed_categories[cat] += 1
        newest[states[-1]] += 1
        if states[-1] in closed:
            dur = (last[0] - first[0]).total_seconds() / 86400
            durations.append(dur)
            if states[-1] in strict_closed:
                strict_durations.append(dur)
            metrics["closed_only_line1_no_reopen"] += (
                lines <= {"1Л", "None"}
                and "1Л" in lines
                and (not set(states) & reopened)
            )
        hours[first[0].strftime("%Y-%m-%d %H")] += 1
    closed_count = sum(closed_categories.values())
    closed_other = closed_categories["прочее"] + closed_categories["другое"]
    out["phone"] = {
        "event_rows_before_exact_dedup": sum(sources.values()),
        "exact_duplicate_rows": dup,
        "duplicate_row_pairs": duplicate_examples,
        "raw_missing_id": raw_missing,
        "footer_rows": footer,
        "missing_id_after_dedup": missing,
        "invalid_date_after_dedup": bad,
        "out_of_window_after_dedup": outwindow,
        "sources": dict(sources),
        "raw_id_representations": sum(map(len, variants.values())),
        "normalized_ticket_ids": len(phone),
        "ids_with_multiple_representations": sum(len(s) > 1 for s in variants.values()),
        "ids_with_multiple_contact_phones": sum(
            len({re.sub("\\D", "", str(e[2][5])) for e in v if e[2][5]}) > 1
            for v in phone.values()
        ),
        "tickets_no_valid_in_period_time": invalid_ticket,
        "metrics": dict(metrics),
        "confirmed_phone_tickets": confirmed_phone,
        "line2_sensitivity": {
            cohort: {
                **dict(counts),
                "percent": round(100 * counts["any_line2"] / counts["histories"], 2),
            }
            for cohort, counts in sorted(line2_sensitivity.items())
        },
        "strict_terminal_duration": {
            "latest_status_values": sorted(strict_closed),
            "histories": len(strict_durations),
            "mean_calendar_days": (
                round(statistics.mean(strict_durations), 4)
                if strict_durations
                else None
            ),
        },
        "tickets_by_first_observed_month": dict(month),
        "latest_status": dict(newest),
        "category_latest_nonblank": dict(cats),
        "other_among_closed": {
            "histories": closed_count,
            "other": closed_other,
            "missing_category": closed_categories["нет категории"],
            "percent": round(100 * closed_other / closed_count, 2) if closed_count else None,
        },
        "mean_days_first_to_last_terminal_status": round(statistics.mean(durations), 4),
        "median_days_first_to_last_terminal_status": round(
            statistics.median(durations), 4
        ),
        "top_start_hours": hours.most_common(5),
    }
    for prefix, sheet, keycol, linkcol, datecol in [
        ("02", "Почта (support@)", 0, 12, 1),
        ("02", "Форма ЛК", 0, None, 1),
        ("03", "Чат-бот (лог сообщений)", 0, 8, 1),
    ]:
        groups = defaultdict(list)
        link_rows = matched = bad = outside = duplicates = 0
        seen = set()
        missing_group_rows = 0
        row_count = 0
        sla = 0
        for n, r in source_rows(source_dir, prefix, sheet):
            if r in seen:
                duplicates += 1
            seen.add(r)
            row_count += 1
            if r[keycol] is None or str(r[keycol]).strip() == "":
                missing_group_rows += 1
            else:
                groups[str(r[keycol])].append((n, r))
            if linkcol is not None and r[linkcol] is not None:
                link_rows += 1
                matched += normalize_ticket_id(r[linkcol]) in phone
            try:
                d = (
                    datetime.fromtimestamp(float(r[datecol]), TZ).replace(tzinfo=None)
                    if prefix == "03"
                    else parse_case_timestamp(r[datecol])
                )
            except (ValueError, TypeError, OverflowError):
                d = None
            bad += d is None
            outside += bool(d and (not START <= d < END))
            if sheet == "Форма ЛК":
                sla += r[10] is not None
        assert row_count == sum(len(v) for v in groups.values()) + missing_group_rows
        item = {
            "rows": row_count,
            "groups": len(groups),
            "missing_group_id_rows": missing_group_rows,
            "exact_duplicate_rows": duplicates,
            "populated_link_rows": link_rows,
            "matched_phone_link_rows": matched,
            "invalid_dates": bad,
            "out_of_window": outside,
        }
        if sheet == "Форма ЛК":
            item["populated_sla_due"] = sla
            item["reopened_requests"] = sum(
                any((str(r[8]).lower() == "reopened" for _, r in v))
                for v in groups.values()
            )
            latest = Counter()
            dur = []
            for v in groups.values():
                vv = sorted(
                    [
                        (parse_case_timestamp(r[1]), n, r)
                        for n, r in v
                        if parse_case_timestamp(r[1])
                    ],
                    key=lambda e: (e[0], e[1]),
                )
                if not vv:
                    continue
                latest[str(vv[-1][2][8])] += 1
                if str(vv[-1][2][8]) in {"closed", "resolved"}:
                    dur.append((vv[-1][0] - vv[0][0]).total_seconds() / 86400)
            item["latest_status"] = dict(latest)
            item["closed_mean_calendar_days"] = round(statistics.mean(dur), 4)
        if prefix == "03":
            values = []
            rated_groups = 0
            invalid_ratings = Counter()
            for v in groups.values():
                vr = []
                for n, r in v:
                    if r[7] is not None:
                        try:
                            val = float(r[7])
                            if not 1 <= val <= 5:
                                raise ValueError("Rating outside the 1–5 scale")
                            stamp = datetime.fromtimestamp(float(r[1]), TZ)
                            vr.append((stamp, n, val))
                        except (ValueError, TypeError, OverflowError, OSError):
                            invalid_ratings["invalid rating or timestamp"] += 1
                if vr:
                    values.append(max(vr, key=lambda e: (e[0], e[1]))[2])
                    rated_groups += 1
            item["rated_chats"] = rated_groups
            item["rating_mean_last_per_chat"] = round(statistics.mean(values), 4)
            item["invalid_rating_values"] = dict(invalid_ratings)
        out[sheet] = item
    ref = {}
    sets = {}
    for sheet in [
        "Клиенты (CRM)",
        "Торговые точки",
        "Терминалы (склад)",
        "Сотрудники",
        "Уровни обслуживания",
    ]:
        data = [r for _, r in source_rows(source_dir, "00", sheet)]
        cnt = Counter(str(r[0]).strip() for r in data if r[0] is not None)
        sets[sheet] = set(cnt)
        ref[sheet] = {
            "rows": len(data),
            "unique_primary_keys": len(cnt),
            "duplicate_key_values": sum(x > 1 for x in cnt.values()),
            "excess_key_rows": sum(x - 1 for x in cnt.values()),
        }
        if sheet == "Клиенты (CRM)":
            inn = Counter(str(r[3]).strip() for r in data if r[3])
            ref[sheet].update(
                blank_inn=sum(not r[3] for r in data),
                duplicate_nonblank_inn=sum(x > 1 for x in inn.values()),
            )
        if sheet == "Торговые точки":
            ref[sheet]["tariffs"] = dict(Counter(r[4] for r in data))
            ref[sheet]["unmatched_client_rows"] = sum(
                str(r[1]).strip() not in sets["Клиенты (CRM)"] for r in data
            )
        if sheet == "Терминалы (склад)":
            ref[sheet]["blank_point_rows"] = sum(
                r[3] is None or str(r[3]).strip() == "" for r in data
            )
            ref[sheet]["blank_point_statuses"] = dict(
                Counter(r[4] for r in data if r[3] is None or str(r[3]).strip() == "")
            )
            ref[sheet]["dangling_nonblank_point_rows"] = sum(
                r[3] is not None
                and str(r[3]).strip() != ""
                and (str(r[3]).strip() not in sets["Торговые точки"])
                for r in data
            )
    out["references"] = ref
    manager = {}
    p = source_workbook(source_dir, "03")
    with zipfile.ZipFile(p) as z:
        ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        for index, sheet in enumerate(
            [
                "Сети — Ольга",
                "Сети — Дмитрий",
                "Сети — Карина",
                "Сети — Тимур (уволен 21.08)",
            ],
            2,
        ):
            xml = ET.fromstring(z.read(f"xl/worksheets/sheet{index}.xml"))
            ranges = []
            for e in xml.findall(".//s:mergeCell", ns):
                m = re.fullmatch("A(\\d+):A(\\d+)", e.attrib["ref"])
                if m:
                    ranges.append(tuple(map(int, m.groups())))
            data = list(source_rows(source_dir, "03", sheet))
            known = {n: r[0] for n, r in data}
            covered = {n: known.get(a) for a, b in ranges for n in range(a, b + 1)}
            statuscol = {
                "Сети — Ольга": 5,
                "Сети — Дмитрий": 3,
                "Сети — Карина": 4,
                "Сети — Тимур (уволен 21.08)": 4,
            }[sheet]
            manager[sheet] = {
                "rows": len(data),
                "merged_A_ranges": len(ranges),
                "blank_client_outside_merges": sum(
                    (r[0] is None and n not in covered for n, r in data)
                ),
                "bad_dates": sum(
                    (parse_case_timestamp(r[1], yearless=True) is None for n, r in data)
                ),
                "status_values": dict(Counter((str(r[statuscol]) for _, r in data))),
            }
    out["managers"] = manager
    assert sum(month.values()) == metrics["tickets_with_valid_time"]
    assert len(phone) == metrics["tickets_with_valid_time"] + invalid_ticket
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sources",
        type=Path,
        default=DEFAULT_SOURCES,
        help="Directory containing the four local source XLSX files",
    )
    args = parser.parse_args()
    sources = args.sources.expanduser().resolve()
    print(json.dumps(audit(sources), ensure_ascii=False, indent=2))
