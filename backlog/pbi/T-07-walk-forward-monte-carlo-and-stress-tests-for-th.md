---
key: T-07
title: "Walk-forward, Monte Carlo and stress tests for the chosen straddle settings"
type: story
epic: Research
release: v0.3
risk: r1
size: M
requirements: [BT-15]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [T-06]
---
## Story
As the straddle researcher, I want walk-forward, Monte Carlo reshuffles, +50% charges and extra slippage applied to the chosen settings, and lone peaks flagged, so that I see how fragile they are.

## Acceptance criteria
- AC1 Given chosen settings, When walk-forward runs with N windows, Then each window re-runs T-06's sweep on its in-sample part and reports its out-of-sample part, and the joined out-of-sample curve is shown.
- AC2 Given the trade list, When 1,000 reshuffles run with a fixed seed, Then the 5th and 95th percentile max drawdown are shown.
- AC3 Given charges × 1.5, or stop slippage × settings.stress_slippage_mult (default 2), When the stress runs, Then the result is shown beside the base.
- AC4 Given a chosen setting whose neighbours (one step either way on each swept setting) lose money, When results are shown, Then it is flagged "lone peak".

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
