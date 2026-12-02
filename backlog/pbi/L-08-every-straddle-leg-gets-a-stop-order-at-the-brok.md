---
key: L-08
title: "Every straddle leg gets a stop order at the broker as soon as it fills"
type: story
epic: Stops
release: v1.0
risk: r3
size: M
requirements: [OMS-06, RISK-01]
nn: true
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-05, F-06]
---
## Story
As the straddle trader, I want a stop-limit BUY at the broker for each sold leg the moment it fills, so that the leg is protected even if the app dies.

## Acceptance criteria
- AC1 Given a leg fill (entry or re-entry), When the fill is seen, Then a stop-limit BUY with trigger = sold × (1 + leg_stop_pct) and limit = trigger × (1 + `settings.stop_limit_buffer`) is placed in the same handler.
- AC2 Given the stop is refused, When the refusal arrives, Then L-09 runs, then the leg is closed with a critical alert; given the outcome is unknown, Then L-04 resolves it first and no close or second stop is sent before then.
- AC3 Given any open leg, When the minute check runs, Then a stop counts as gone only if the broker says not found and two order-book reads miss it; positions are read twice to confirm the leg is still held before it is re-protected or closed, and "stop gone" is alerted.
- AC4 Given a trigger or limit, When it is set, Then both are rounded up to the tick size from the instrument master.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
