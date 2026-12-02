---
key: B-14
title: "Straddle results are net of charges and show the full set of figures"
type: story
epic: Results
release: v0.2
risk: r1
size: M
requirements: [BT-10, BT-11]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, B-13, F-16]
---
## Story
As the straddle researcher, I want each run to show net P&L and every figure the requirements list, so that I judge the straddle on what it would really have earned.

## Acceptance criteria
- AC1 Given a run, When results are built, Then they show net P&L, max drawdown, win rate, average win and loss, expectancy, trades, charges, stop slippage, P&L by year and month, parameters and dates; gross is never shown alone.
- AC2 Given a run, When results are built, Then they also show Sortino, Calmar, return on margin, peak and average margin, unfunded entries, P&L on event days vs others, P&L by weekday and by days to expiry, and the index move during each cycle.
- AC3 Given re-entries, When results are built, Then they show cycles with 0, 1, … re-entries and the P&L of each group, and the P&L of re-entered legs alone.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
