---
key: L-12
title: "A triggered straddle stop that doesn't fill is chased until it does"
type: story
epic: Stops
release: v1.0
risk: r3
size: M
requirements: [OMS-21, MKT-12]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-11]
---
## Story
As the straddle trader, I want a stop that triggered but stayed unfilled raised toward the ask in steps until it fills, so that a fast market never leaves a leg unprotected.

## Acceptance criteria
- AC1 Given a stop triggered and still open after settings.chaser_wait_s, When the chaser runs, Then the limit is raised to the ask (or 3 ticks up with no ask) every settings.chaser_step_s for settings.chaser_tries, then to ask + settings.chaser_pct, never above the circuit; each step is read back, one working order per leg, and alerted.
- AC2 Given the modification count nears the broker's limit per order, When the next step is due, Then the order is cancelled (confirmed) and replaced instead.
- AC3 Given a partial fill during a cancel and replace, When it is replaced, Then only the remaining quantity is replaced.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
