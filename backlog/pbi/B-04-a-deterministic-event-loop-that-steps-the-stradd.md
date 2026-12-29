---
key: B-04
title: "A deterministic event loop that steps the straddle minute by minute"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-08, NFR-05, STR-07]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, F-03, F-08, F-18]
---
## Story
As the straddle researcher, I want one event loop that feeds the straddle bars and fills in exchange time, so that results are deterministic and the strategy sees prices at the simulated moment.

## Acceptance criteria
- AC1 Given a day, When the loop runs, Then it steps every session minute from F-03's calendar and calls the strategy with the clock at that minute's end.
- AC2 Given the strategy asks for a leg's price or open P&L, When it is answered, Then it uses the price at the clock's simulated moment, never a later bar's price.
- AC3 Given money values, When they are computed, Then they are integer paise; prices are decimals rounded to tick size; no floats in P&L.
- AC4 Given two runs with the same inputs, When their outputs are compared, Then they are byte-identical.
- AC5 Given a day on or after the date F-03 starts the closing auction, When the loop runs after the index freeze, Then option legs still price and fill until the contract's own close (`calendar.contract_close`: 15:30 on its expiry day since 7 Dec 2026), the frozen index is not counted as stale, and any use of it is labelled "index frozen".

## Test cases
Prices are made up and simple enough to work the day out by hand; days, hours, expiries, lots and charges come from the tables.
- TC-B-04-1 (AC1, AC2, unit) A whole day by hand; the session gets the bars of one minute at a time, also of one without a price.
- TC-B-04-3 (AC3, unit) Every amount is a whole number of paise; an order above the exchange's limit goes out in parts.
- TC-B-04-4 (AC4, unit) Two runs, and a store written in another order, give the same bytes.
- TC-B-04-5 (AC5, unit) On 29 Dec 2026 the expiring contract is followed to 15:30 and the next one to 15:45.

## Decided when built (29 Dec 2026)
- The index is used once, at the entry time, so no decision can rest on a frozen index unless `entry_time` is that late (AC5).
- `python -m optiondesk.backtest <store> --from ... --to ...` runs it and prints a line for each day.
