---
key: B-09
title: "The straddle backtest uses the dated lots, expiries, calendar and charges, and never fills on stale prices"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-06, DATA-10, DATA-11]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, F-02, F-03, F-04, F-05]
---
## Story
As the straddle researcher, I want each day's lot size, expiry, session and charges taken from the dated tables, and no fill on a holiday or stale price, so that a backtest across rule changes stays right.

## Acceptance criteria
- AC1 Given a day across a lot-size change, When the straddle sizes its legs, Then each contract uses the lot size of its own expiry.
- AC2 Given a holiday or a missing day, When the backtest reaches it, Then no entry is made and the day is listed as skipped with its reason.
- AC3 Given a leg's last price older than settings.max_price_age_s, When a fill is due, Then it waits for a fresh price and the wait is counted; with none before the contract's own close (`calendar.contract_close`), the leg closes at the contract's official close and the day is flagged "stale exit".
- AC4 Given model (estimated) option prices, When the default run happens, Then they are not used; with them switched on, every model-priced fill is labelled and counted.
- AC5 Given test data with Tue 10 Nov 2026 a holiday in F-03, When the nearest expiry at least min_dte days away is picked on Fri 6 and Mon 9 Nov, Then it is the 9 Nov contract from F-04; with min_dte 1 on 9 Nov it is the next expiry.
- AC6 Given a leg open at the contract's own close on its expiry day, When the day ends, Then it settles at the store's settlement price with F-05's STT on exercised options, and the day is flagged "settled at expiry".

## Notes
What the stored prices are (functional-reviewer, 29 Dec 2026; `src/optiondesk/prices/store.py`):
- A `missing` or `not known` day is skipped with that reason. A `thin` day is traded only if every gap lies after the exit time or
  before the entry; otherwise it is skipped with the coverage reason (Claude, to confirm).
- Coverage looks at the nearest expiry, six strikes on each side of the money. The run also checks the minutes of the strikes it
  holds, and of its own expiry when `min_dte` is 1 or more.
- A bar with volume 0 is no price. Bars outside the session are not read. Nothing is used before its `known_at`.
- The run says which source each fill came from and counts days that mix sources.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
