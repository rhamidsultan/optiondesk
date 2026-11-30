---
key: F-04
title: Expiry dates from dated rules, moved for holidays
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-04]
reviewers: [backtest-auditor]
review: fixed after round 2; owner to confirm
depends: [F-01, F-03]
---
## Story
As a researcher, I want each index's weekly and monthly expiry dates worked out from dated rules and the calendar,
so that strategies pick the right contract on every day, across rule changes and holiday shifts.

## Acceptance criteria
- AC1 Given an index and a date d, When `expiries(index, on=d, horizon_days=90)` is called, Then it returns the weekly and monthly expiries in [d, d+90] in date order, each from the rule valid for that expiry.
- AC2 Given the expiry weekday is a holiday, When the expiry is worked out, Then it moves to the nearest earlier trading day, skipping consecutive holidays.
- AC3 Given NIFTY, When weekly expiries in Oct 2025 are listed, Then they are 2025-10-07, 2025-10-14, 2025-10-20 (Monday; Tuesday 21 Oct was a holiday) and 2025-10-28 (weekly expiry moved from Thursday to Tuesday in Sep 2025).
- AC4 Given BANKNIFTY or FINNIFTY after their last weekly contract (Nov 2024), When expiries are listed, Then only monthly expiries appear.
- AC5 Given SENSEX, When weekly expiries are listed, Then they fall on Friday in 2024, Tuesday from Jan 2025 and Thursday from Sep 2025.

## Out of scope
Comparing computed expiries with the instrument master (F-13).

## Test cases
- TC-F-04-5 (AC1, unit) NIFTY on 2026-11-02: dates ordered, all within 90 days, weekly and monthly flagged.
- TC-F-04-1 (AC2, unit) NIFTY weekly expiries on Mon 2026-11-09 and Mon 2026-11-23 (Tuesday holidays), as recorded by Algo Lab.
- TC-F-04-7 (AC2, unit) Fixture with Tue and Mon both holidays → Friday.
- TC-F-04-2 (AC3, unit) NIFTY weekly expiries in Oct 2025 equal [2025-10-07, 2025-10-14, 2025-10-20, 2025-10-28].
- TC-F-04-3 (AC4, unit) BANKNIFTY and FINNIFTY in Jan 2025 have no weekly expiry.
- TC-F-04-6 (AC5, unit) One SENSEX weekly date in each of the three periods has the expected weekday.
