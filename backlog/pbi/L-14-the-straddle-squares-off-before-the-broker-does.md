---
key: L-14
title: "The straddle squares off before the broker does, and nothing is left at the broker"
type: story
epic: Orders
release: v1.0
risk: r3
size: S
requirements: [OMS-11, OMS-17, MKT-11]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-13b, F-03]
---
## Story
As the straddle trader, I want the straddle closed at its exit time, always before the broker's auto square-off, and an end-of-day check that no stop or order is left, so that I never pay the auto square-off fee or keep an orphan stop.

## Acceptance criteria
- AC1 Given exit_time, When it comes, Then every open leg is closed through L-13b; a spec whose exit_time is later than the broker's square-off time minus settings.squareoff_buffer_min is refused for live; a leg still open at that buffer raises a critical alert with the Kite steps.
- AC2 Given exit_time + settings.orphan_check_delay_min (before F-03's session end), When the orphan check runs, Then a stop or order is cancelled only for a leg that two positions reads show flat, and it is reported.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
