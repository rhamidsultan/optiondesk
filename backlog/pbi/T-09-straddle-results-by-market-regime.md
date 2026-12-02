---
key: T-09
title: "Straddle results by market regime"
type: story
epic: Research
release: v0.3
risk: r1
size: S
requirements: [BT-17]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-11, B-15]
---
## Story
As the straddle researcher, I want results split by VIX band, trend vs range days and gap days, so that I know when the straddle earns and when it bleeds.

## Acceptance criteria
- AC1 Given a run, When the regime view opens, Then P&L, win rate and cycles are shown per VIX band, per trend/range day (index range vs open-to-close move, rule in settings) and per gap size band.
- AC2 Given a regime with fewer than 20 cycles, When it is shown, Then it is marked "too few cycles".

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
