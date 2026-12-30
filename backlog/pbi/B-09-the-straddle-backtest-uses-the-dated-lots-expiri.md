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
- A `missing` or `not known` day is skipped with that reason. So is a day on which something was found wrong with the index or with its own
  two options, and one on which an option it had sold had no price for more than 5 minutes (`fills.most_unseen_minutes`), because its
  stop could not be seen. A `thin` day with neither is used (Claude, to confirm).
- Coverage looks at the nearest expiry, six strikes on each side of the money; the 5 minutes also hold for a strike or an expiry outside
  that, on complete days too.
- A bar with volume 0 is no price. Bars outside the session are not read. Nothing is used before its `known_at`.
- The run says which source each fill came from and counts days that mix sources.

## Test cases
- TC-B-09-1 (AC1, unit) 25, 75 and 65 units, by the contract's expiry, also a contract of January sold in December.
- TC-B-09-2 (AC2, unit) A holiday is not listed; days with missing, unchecked or absent prices are, with the reason.
- TC-B-09-3 (AC3, unit) Holes are counted, and an order waits for the next price.
- TC-B-09-5 (AC5, unit) The expiry moved to Mon 9 Nov 2026, with `min_dte` 0, 1, 3 and 4.
- TC-B-09-6 (AC6, unit) A leg still open when its contract stops is closed at its last price, and the trade says so.
- TC-B-09-7 (notes, unit) Which days are used: other strikes' faults, our own, holes of 5 and of 6 minutes, thin and complete.

## Decided when built (29 Dec 2026)
- AC3: with one price a minute, "older than `max_price_age_s`" is a minute without a price. Waits are counted (`waited`), and so are
  minutes in which an option it had sold had no price (`unseen`).
- AC4: no estimated prices exist, so there is nothing to switch off.
- AC6: the store holds no settlement prices, so the last traded price stands in, marked "last price of the day". It can only happen when
  `exit_time` is after the contract's own close, or when nobody traded the option from the exit time on.
