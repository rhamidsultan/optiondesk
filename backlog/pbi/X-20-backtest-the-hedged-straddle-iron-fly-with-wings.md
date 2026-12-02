---
key: X-20
title: "Backtest the hedged straddle (iron fly) with wings"
type: story
epic: Straddle variants
release: v1.x
risk: r1
size: S
requirements: [STR-01, MKT-06]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-02, B-10, B-13]
---
## Story
As the straddle researcher, I want wings N steps out added to the straddle in backtests, with their margin benefit, so that I can see whether capping gap losses pays for the wings.

## Acceptance criteria
- AC1 Given wings at N steps, When the backtest enters, Then wings fill first (B-05 timing) and are closed last.
- AC2 Given wings, When margin is estimated (B-13), Then the hedged margin row is used and shown beside the unhedged one.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit, golden.
