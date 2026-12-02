---
key: L-09
title: "Straddle stops above the circuit limit are capped inside it"
type: story
epic: Stops
release: v1.0
risk: r3
size: M
requirements: [OMS-07, MKT-07]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-08, F-07]
---
## Story
As the straddle trader, I want a stop trigger that would sit above the upper circuit placed one tick below it, and a circuit refusal re-placed rather than treated as lost, so that the 19 Nov 2026 Algo Lab failure can't happen again.

## Acceptance criteria
- AC1 Given a trigger at or above the upper circuit, read from a quote no older than settings.circuit_max_age_s, When the stop is placed, Then trigger = circuit − 1 tick and limit = circuit; it is logged as "stop capped at X (wanted Y)" and the strategy uses X.
- AC2 Given the broker refuses a stop for the circuit limit, When the refusal arrives, Then the stop is placed again one tick below the current circuit and the refusal is not treated as a lost answer.
- AC3 Given no stop can be placed inside the band, When that happens, Then the leg is bought back and a critical alert is sent.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
