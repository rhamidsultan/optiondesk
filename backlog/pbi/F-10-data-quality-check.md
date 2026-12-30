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
## Changed when built, from the owner's real prices (29 Dec 2026)
- AC1, first trade: minutes before the day's first trade of *any* contract count as missing for all of them. On 9 Nov 2026 the
  recording began at 09:30, and the rule as written hid that.
- AC1, intrinsic: as written it flagged 53,387 of 617,060 prices in 40 days, because a put in the money is worth less than strike
  minus index before expiry and the two prices are not from the same second. Now an option is flagged when its *highest* price in a
  minute is more than ₹5 below the least it was worth in that minute, by the index's range and the forward from the pair at the
  money: 32 in the same prices. In the last 30 minutes of its last day it is not compared (it follows the settlement average).
- `dq_strikes` is 6, not 10: from 7 strikes in the money an option is not traded every minute, which is no fault of the data.
- The report is `dq/<underlying>/<date>.json`; the index's closing value, published up to 10 minutes after the close, is a market event.
- Prices that are there but wrong (data-reviewer, 29 Dec): strike + call - put compared between strikes and with the index, a day
  shifted by a minute, a lone high or low; each limit widens by the index's range in the minute. A bar with volume 0 is no price.
  The strikes at the money are expected from the first minute of the session, traded or not.
- The near future is checked only on days that have it: Zerodha's files and the recordings do not.
