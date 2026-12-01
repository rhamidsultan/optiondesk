---
key: T-06
title: "Sweep the straddle's settings in-sample and show them out-of-sample"
type: story
epic: Research
release: v0.3
risk: r1
size: M
requirements: [BT-14]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-14, B-18]
---
## Story
As the straddle researcher, I want to sweep settings like leg stop, re-entries and last-entry time on one period and see the chosen ones on a later period, so that I pick settings that hold, not ones that fit.

## Acceptance criteria
- AC1 Given ranges for up to 4 settings, at most settings.max_sweep_combos combinations, and an in-sample / out-of-sample split, When a sweep runs, Then every combination is backtested on the in-sample period as parallel low-priority jobs.
- AC2 Given the results, When they are ranked, Then the score is return ÷ max drawdown × share of profitable months on the in-sample period, never net P&L alone.
- AC3 Given the top settings, When they are shown, Then the chosen set is stored first, and only then are out-of-sample results revealed, for the chosen set only.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit, e2e.
