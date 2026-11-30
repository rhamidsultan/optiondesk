---
key: F-01
title: Market rules live in dated reference tables, never in code
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-01]
nn: true
reviewers: [data-reviewer, backtest-auditor]
review: fixed after round 2; owner to confirm
depends: [S0-02]
---
## Story
As a researcher, I want every market rule read from a dated table for the date in question,
so that a backtest across a rule change sizes and times every trade by the rule that applied.

## Acceptance criteria
- AC1 Given tables in `reference/*.csv` with columns `name, key, value, valid_from, valid_to` (both inclusive; empty `valid_to` = open), `source` and `basis` (`trade_date` or `expiry`), When `rules.get(name, key, on=d)` is called, Then it returns the value of the one row whose range contains `d`. A `basis=expiry` rule is read only with `rules.get(name, key, expiry=e)` and a `basis=trade_date` rule only with `on=d`; the wrong keyword raises `WrongBasis(name, basis)`.
- AC2 Given no row contains the date, When the lookup runs, Then it raises `RuleMissing(name, key, date)`; it never returns a default.
- AC3 Given two rows for the same name and key overlap in dates, When the tables load, Then loading fails and names both rows.
- AC4 Given a row with an empty `source` or `basis`, When the tables load, Then loading fails.
- AC5 Given code under `src/` outside `src/optiondesk/rules/`, When CI runs, Then a check fails on any int or float literal other than 0 and 1, any `time(...)` literal, or any ISO-date string used in an expression, unless the line ends `# not-a-rule: <reason>`.

## Notes
Lot size is set by contract expiry: from 20 Nov 2024 NIFTY contracts with lot 25 and with lot 75 traded side by side. A trade-date lookup would mis-size one of them.

## Out of scope
The table contents (F-02 to F-06).

## Test cases
- TC-F-01-1 (AC1, unit) Fixture lot rule with basis `expiry`: 25 for expiries ≤ 2024-12-26, 75 from 2025-01-01. `expiry=2024-12-26` → 25; `expiry=2025-01-30` → 75.
- TC-F-01-7 (AC1, unit) `rules.get("lot_size", "NIFTY", on=2025-01-30)` on the expiry-basis fixture raises WrongBasis.
- TC-F-01-6 (AC1, unit) `valid_to` is inclusive: the last day returns the old value, the next day the new one.
- TC-F-01-2 (AC2, unit) A date before the first row raises RuleMissing.
- TC-F-01-3 (AC3, unit) Overlapping rows fail to load, naming both.
- TC-F-01-4 (AC4, unit) Empty `source`, and empty `basis`, each fail to load.
- TC-F-01-5 (AC5, unit) The check flags `qty * 75` and `time(15, 30)`; passes `rules.get(...)` and `x = 30  # not-a-rule: retry count`.
