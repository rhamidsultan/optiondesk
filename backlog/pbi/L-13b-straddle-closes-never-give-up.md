---
key: L-13b
title: "Straddle closes never give up"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-20, OMS-04]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-13a, L-06]
---
## Story
As the straddle trader, I want an exit that doesn't fill pushed further through the price until it does, so that a leg is never left open or unstopped.

## Acceptance criteria
- AC1 Given an exit unfilled after settings.chase_s, When it is retried, Then it is re-sent through the best price in settings.close_steps (default 2, 5, 10, 20, 30%) for settings.close_retry_s, never past the circuit; a refused step is not retried.
- AC2 Given it is still unfilled, When the steps run out, Then the protective stop is put back (old trigger or 1.2 × price, whichever is higher) unless a buy may still fill, and the session goes closing-only, retrying every 30 s.
- AC3 Given a restart mid-close, When the service starts, Then the working order is resolved by tag before anything is resent.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
