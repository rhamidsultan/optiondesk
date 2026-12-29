---
key: F-10
title: Data-quality check after every import, market events told apart from faults
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-08]
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-08, F-03]
---
## Story
As a researcher, I want each day's data checked before I use it, with real market events labelled as such,
so that a backtest never silently trades on bad prices.

## Acceptance criteria
- AC1 Given a day's bars, When the check runs, Then it reports: missing minutes against the F-03 session (for a contract: `calendar.contract_close`, earlier on its expiry day) for spot, futures and options within ATM±`settings.dq_strikes` (for an option, only minutes after its first trade that day); duplicate bars; prices ≤ 0; bars outside the session; and option closes below intrinsic value by more than `settings.dq_intrinsic_tol` (default ₹1).
- AC2 Given a holiday, a special session, a halt listed in `reference/market_events.csv` (columns date, exchange, start, end, kind, source; created by this PBI, loaded through F-01), or the index frozen in F-03's closing auction (from 15:15 between 2026-08-03 and 2026-12-04, from 15:30 since 2026-12-07), When the check runs, Then those are labelled `market_event`, not `fault`.
- AC3 Given the check ends, When its report is written, Then each issue has day, instrument, kind, count and an example timestamp, saved as `dq/<date>.json`.
- AC4 Given the same input, When the check runs twice, Then the report is byte-identical.

## Out of scope
Spot vs futures vs options consistency (a separate PBI for v0.2).

## Test cases
- TC-F-10-1 (AC1, unit) Fixture with one gap, one duplicate, one zero price → three issues.
- TC-F-10-3 (AC1, unit) Option ₹20 below intrinsic with tolerance ₹1 → flagged; ₹0.50 below → not flagged.
- TC-F-10-6 (AC1, unit) An option first traded at 11:00 has no "missing" minutes before 11:00.
- TC-F-10-2 (AC2, unit) Index flat 15:15–15:30 on 2026-08-04 → market event; on 2026-07-30 → fault.
- TC-F-10-7 (AC2, unit) Missing minutes inside a fixture halt row → market_event; the same minutes with no row → fault.
- TC-F-10-5 (AC3, unit) Every issue in the JSON has all five fields.
- TC-F-10-4 (AC4, unit) Two runs, same bytes.
