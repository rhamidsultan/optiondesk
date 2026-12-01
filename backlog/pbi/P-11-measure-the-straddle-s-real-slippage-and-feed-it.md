---
key: P-11
title: "Measure the straddle's real slippage and feed it back into backtests"
type: story
epic: Compare
release: v0.4
risk: r1
size: M
requirements: [BT-25]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-04, P-09]
---
## Story
As the straddle researcher, I want slippage measured on paper (and later live) fills by strike distance and time of day, so that backtest slippage defaults come from what the straddle actually got.

## Acceptance criteria
- AC1 Given fills, When the analysis runs, Then it reports slippage against the arrival price and against the stop trigger, by session, strike distance from ATM and half hour.
- AC2 Given 4 weeks of fills, When the owner accepts the result, Then `settings.stop_slippage` and the spread model are updated in a dated row.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
