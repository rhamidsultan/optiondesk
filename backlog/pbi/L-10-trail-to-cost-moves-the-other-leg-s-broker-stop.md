---
key: L-10
title: "Trail-to-cost moves the other leg's broker stop, tighten only"
type: story
epic: Stops
release: v1.0
risk: r3
size: M
requirements: [OMS-09]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-11, L-13a]
---
## Story
As the straddle trader, I want trail-to-cost done by modifying the other leg's resting broker stop to its sold price, so that the live straddle behaves like the backtest.

## Acceptance criteria
- AC1 Given one leg's stop fills and trail-to-cost is on, When the fill is seen, Then the other leg's broker stop is modified to trigger = its sold price and limit = trigger × (1 + settings.stop_limit_buffer), after an order-book refresh, and the modify is read back.
- AC2 Given the new trigger is already crossed by the market, When the modify would be sent, Then the leg is exited at once instead.
- AC3 Given any modify, When it would loosen a stop, Then it is refused.
- AC4 Given the other leg's stop already triggered or filled, When trail-to-cost is due, Then no modify is sent; L-12 and L-11 apply.
- AC5 Given the modify is refused or its outcome unknown, When that happens, Then the app watches the cost level and exits through L-13a if it is crossed until the modify is confirmed, with a critical alert.
- AC6 Given re-entries, When trail-to-cost runs, Then it matches B-10's golden cases (a re-entered leg keeps its own leg_stop_pct stop).

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
