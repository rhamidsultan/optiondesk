---
key: B-12
title: "The framework risk layer guards the straddle in backtests too, with a labelled research mode"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-07, RISK-02, RISK-06]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10]
---
## Story
As the straddle researcher, I want the same limits as live (max lots, max orders a day, day loss lock, framework backstop) applied in backtests, so that results match what live would allow.

## Acceptance criteria
- AC1 Given the framework layer, When the straddle tries to exceed max lots or max orders per day, Then the order is refused and counted in the result.
- AC2 Given the strategy's own stop is misconfigured (for example 0 in research), When a leg loses `settings.backstop_multiple` × its premium, Then the framework backstop closes it.
- AC3 Given research mode, When a backtest runs with limits relaxed, Then every result screen and export shows "Research mode: limits relaxed".
- AC4 Given strategy code, When it runs, Then it cannot change the framework's limits (the limits object is read-only to it).
- AC5 Given limits.max_day_loss, When realised plus open P&L net of charges reaches it, Then all legs close, no order is made until the next trading day, and the lock is listed in the result.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
