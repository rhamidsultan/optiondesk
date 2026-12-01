---
key: L-11
title: "The straddle notices a stop fill within seconds and applies its rules"
type: story
epic: Stops
release: v1.0
risk: r3
size: M
requirements: [OMS-10, NFR-01]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-08]
---
## Story
As the straddle trader, I want a broker stop fill noticed within 5 seconds, the position updated, and trail-to-cost, re-entry and day-limit rules applied, so that live follows the strategy.

## Acceptance criteria
- AC1 Given a stop fill, When it happens, Then it is detected within 5 s via order updates merged with a 2-second order-book poll while orders are open.
- AC2 Given the fill, When it is processed, Then the leg's re-entry count, trail-to-cost (L-10) and day P&L are updated in one transaction.
- AC3 Given the decision to send an order, When the triggering tick or bar arrives, Then the order is sent within 1 s (measured and alerted if slower).
- AC4 Given the same fill from the stream and the poll, When both arrive, Then it is applied once (by trade ID).
- AC5 Given a partial stop fill, When it arrives, Then the position is reduced, the rest stays stopped, and no re-entry happens until the stop is complete.
- AC6 Given a restart, When the service starts, Then fills since the last saved state are read from trades and applied before any order, and then L-21 is evaluated.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path, e2e.
