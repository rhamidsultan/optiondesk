---
key: T-08
title: "Warn how much of the best straddle setting could be luck"
type: story
epic: Research
release: v0.3
risk: r1
size: S
requirements: [BT-16]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [T-06]
---
## Story
As the straddle researcher, I want a luck estimate when the best of many settings is chosen, so that I don't mistake selection for edge.

## Acceptance criteria
- AC1 Given a sweep of N combinations, When the best is shown, Then the Deflated Sharpe Ratio (Bailey & López de Prado 2014) using N, skew and kurtosis is shown beside the raw score, matching a golden fixture to 3 decimals.
- AC2 Given out-of-sample net P&L within ±1 standard error of zero, When results are shown, Then they say "Out-of-sample is flat".

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
