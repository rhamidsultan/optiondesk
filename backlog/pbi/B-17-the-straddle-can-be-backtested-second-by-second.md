---
key: B-17
title: "The straddle can be backtested second by second on the 1-second recordings"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-22]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, F-09b]
---
## Story
As the straddle researcher, I want the straddle stepped every second on recorded 1-second bid/ask, so that leg stops and re-entries inside a minute are seen as they happened.

## Acceptance criteria
- AC1 Given a 1-second day, When the straddle runs, Then it is stepped every second and fills at that second's bid or ask.
- AC2 Given a strict data set, When a price is missing, Then the order waits for the next recorded price in the same set; no fallback to 1-minute, earlier days or the model.
- AC3 Given a run, When results are shown, Then they say "Data used: 100% NIFTY 1-second" or list every wait and stale-valued leg.
- AC4 Given one day run in 1-minute and 1-second mode, When both finish, Then every stop or re-entry present in one and not the other is listed with time and both prices.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
