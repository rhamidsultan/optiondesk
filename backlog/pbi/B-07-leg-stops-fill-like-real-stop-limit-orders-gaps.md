---
key: B-07
title: "Leg stops fill like real stop-limit orders, gaps and slippage included"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-03]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-06, F-06, F-07]
---
## Story
As the straddle researcher, I want leg stops modelled as stop-limit orders that can gap and stay unfilled, so that backtested stop losses are as bad as real ones.

## Acceptance criteria
- AC1 Given a leg's price opens above its stop, When the stop is processed, Then it fills at the gap price plus slippage, not at the trigger.
- AC2 Given price passes the stop's limit (settings.stop_limit_pct above the trigger) inside a minute, When the stop is processed, Then it stays unfilled, its limit rises by settings.chase_step_pct at each later visit up to settings.chase_tries, then it fills at the next visit's ask plus stop_slippage; each chase is listed.
- AC3 Given `settings.stop_slippage` per unit, When any stop fills, Then the slippage is applied and reported as its own result line.
- AC4 Given default settings, When a stop fills, Then it never fills exactly at the trigger.
- AC5 Given a leg's stop above that day's recorded upper circuit for the contract, When the stop is set, Then trigger and limit are capped one tick below it; with no recorded circuit, the stop stays and the cycle is flagged "circuit unknown".

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
