---
key: X-04a
title: "Positional straddle variant: GTT stops protect legs held overnight"
type: story
epic: Straddle variants
release: v1.x
risk: r3
size: M
requirements: [OMS-22, OMS-08, MKT-12, RISK-16]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-06, L-08, L-14, L-26]
---
## Story
As the straddle trader, I want a GTT stop placed after the close for every leg of a positional variant, so that legs are protected while I am logged out.

## Acceptance criteria
- AC1 Given short legs after the close and `hold_overnight` on, When day stops are confirmed gone, Then a GTT BUY per leg is placed (trigger = stop trigger) and confirmed active by lookup.
- AC2 Given a GTT that is refused, unconfirmed, or over F-06's open-GTT limit, When it happens, Then a repeating critical alert fires and the leg shows "unprotected".
- AC3 Given no passed one-lot overnight GTT test for the account, When an overnight variant is armed, Then it is refused; cards show "gap risk uncapped" without wings.

## Notes
The core straddle never holds overnight (docs/STRATEGY.md). This variant needs an owner decision and the spec setting `hold_overnight` (default off) before it is refined.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: failure-path, live-smoke.
