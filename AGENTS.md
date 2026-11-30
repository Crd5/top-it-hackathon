# AGENTS.md

## Model preference

Use `gpt-6.1-sol` (GPT-6.1 Sol) for all sessions and all subagents unless the user explicitly requests another model. Explicitly select this model when creating sessions or spawning subagents.

## Workspace and case brief

This folder contains the Navicon hackathon case «Терминал молчит». The task is to design a BPMSoft service operation for the fictional fintech company «ПлатиЛегко» and support the design with reproducible analysis. The workspace has no application source, package manifest, build, or test suite.

Use [README.md](README.md) to find the checkpoint artifacts and [TEAM.md](TEAM.md) for ownership, branch boundaries, and review milestones. Reproduce the evidence with `checkpoint-1/reproduce.py` and a local copy of the source workbooks.

Read `Кейс2_Терминал_молчит.docx` first. Sections 6–8 define the work, business constraints, and confirmed BPMSoft capabilities. Sections 10–11 define submissions and scoring. Use Russian source labels when referring to fields, statuses, and tariffs. Match local files by the literal filename or unique numeric prefix where available. Two filenames contain a decomposed `й`.

## Source inventory

The case supplies synthetic data for July–September 2026 with deliberate defects. The counts below are raw populated worksheet rows after the header, including the phone export footer. They describe export size.

| Workbook | Sheets and populated rows |
| --- | --- |
| `00_Справочники_CRM_и_склад.xlsx` | `Клиенты (CRM)` 11,254 · `Торговые точки` 12,693 · `Терминалы (склад)` 15,407 · `Сотрудники` 57 · `Уровни обслуживания` 3 |
| `01_Журнал_заявок_телефон.xlsx` | `Выгрузка` 126,164 |
| `02_Обращения_почта_и_форма_ЛК.xlsx` | `Почта (support@)` 21,940 messages · `Форма ЛК` 9,655 events across 1,351 `request_id` values |
| `03_Обращения_чаты_и_менеджеры_сетей.xlsx` | `Чат-бот (лог сообщений)` 80,921 messages across 5,648 `chat_id` values · `Сети — Ольга` 1,346 · `Сети — Дмитрий` 1,330 · `Сети — Карина` 1,107 · `Сети — Тимур (уволен 21.08)` 597 |

## Working with the data

- Keep the supplied DOCX and XLSX files read-only during analysis. Python with `python-docx` for the brief and `openpyxl` in `read_only=True` mode for the workbooks works for local inspection. Save requested scripts and derived deliverables as separate files. Use aggregates or masked examples for contacts and free-text excerpts in shared materials.
- In `Выгрузка`, use Excel row 4 as the header and skip the `Итого строк:` footer. Read `Источник` explicitly because it includes phone, email variants, and blanks. Reconstruct ticket histories under `№ заявки`. Profile exact duplicates separately from legitimate repeated events. Ticket IDs appear as numbers and as strings with Latin and Cyrillic prefixes, variable spacing, and blanks. Keep raw IDs alongside any normalized ID and check for collisions before grouping.
- Group email by `ConversationID`, portal events by `request_id`, and chat messages by `chat_id`. Preserve unlinked records. Use `№ заявки (если заведена)` and `linked_ticket` as candidate cross-channel links and measure coverage before deduplicating. In the supplied files, only 2,090 of 6,699 populated mail link rows match a phone ticket after basic ID normalization. None of the 1,166 populated chat link rows match under the same rule. For the four manager logs, respect merged customer cells within their actual ranges, preserve source rows, and map each sheet’s date and status columns explicitly.
- The main reference path is terminal serial number → `ID точки` → `ID клиента`. Look up tariffs on `Торговые точки`. CRM client IDs and terminal serials include duplicates, and `ИНН` has blanks and repeats. Check key uniqueness, unmatched keys, and row counts before and after joins. Keep IDs as strings and report ambiguous matches. Reconcile `Бизнес+ (пилот)` in the point data with the lookup’s September 1 pilot and the rollout described in the brief.
- Parse dates by source. The phone export mixes Excel datetimes and text `Дата` plus a separate `Время`. Mail includes Russian weekday prefixes. Portal `event_ts` is ISO UTC, chat `ts` is Unix seconds, and manager logs include dates with no year and Russian month names. Record timezone and year assumptions, check ambiguous or out-of-window records, and preserve original timestamps for audit.
- For each KPI, state the unit, period, source, grouping, denominator, exclusions, and calculation. Keep case-brief baselines and targets traceable to §7, and report workbook estimates alongside them with coverage and limitations. `Форма ЛК.sla_due` is entirely blank. A measured SLA requires defensible event times, a tariff calendar, and rules for pauses. Use a labeled proxy or mark a metric unavailable when evidence is insufficient. For mass-incident examples, trace the symptom and time cluster back to source rows and label the strength of the attribution.

## Case constraints and submissions

- The MVP has 8 weeks, followed by 2 weeks of buffer and training before the «Бизнес+» launch. Design for the existing 42 support staff and the seasonal peak, with one analyst and two low-code specialists for implementation. The case requires at least two integrations in the design and caps new MVP integrations at two. Standard telephony, email, and portal channels are exempt from that cap. Use email for the bank in the MVP. Account for the contractual two-working-day response limit on financial cases and the monthly report. Use §8 for confirmed BPMSoft features and flag unconfirmed features for expert review.
- «Бизнес+» critical service has a 15-minute response and 4-hour resolution commitment around the clock, with one free month if the critical resolution deadline is missed. Keep reaction and resolution clocks distinct. Define priority, calendar, pause, escalation, and compensation behavior consistently across the SLA matrix, lifecycle, automation, and KPI calculations. Headline targets include at least 95% on-time resolution, 60% first-contact resolution, and CSAT 4.4/5.
- Day 1 at 18:00 requires a strategy, AS-IS process, service catalog, initial data model, SLA, roles and statuses, data defects and KPI recalculation, and a work plan. Day 2 at 18:00 requires the refined model and SLA, final lifecycle, root causes, mass-incident examples, automations, knowledge base and self-service, integrations, and dashboard mockups. The final is Day 3 at 12:00, with final artifacts, an 8-week MVP roadmap with success metrics and rollback conditions, a risk map, quantified effects, and a presentation of up to 7 minutes. The BPMSoft prototype is optional and has its own rubric points.
- Before handing off case work, check §§10–11 for complete evidence and consistency across artifacts. Include 8–12 services with owners and base priorities, at least 6 automation rules tied to metrics, and 6–8 defined KPIs for the service director and shift lead. Record AI tools, open libraries, and sources of reused code in the solution description as required by §11.6.
