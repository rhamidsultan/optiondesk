---
key: L-13a
title: "Straddle exits convert the resting stop, never double up"
type: story
epic: Orders
release: v1.0
risk: r3
size: S
requirements: [OMS-20]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-06, L-08]
---
## Story
As the straddle trader, I want every exit (square-off, day limit, manual, kill switch) to turn the resting stop into the exit, so that a leg can never be bought back twice and flipped long.

## Acceptance criteria
- AC1 Given an exit of a leg with a resting stop, When it is sent, Then the stop is modified into a LIMIT exit; if the broker refuses the type change, the stop is cancelled and the cancel confirmed before the exit is sent.
- AC2 Given a stop fill and an exit at the same moment, When both are processed, Then the net position never goes past zero (fake broker race test).
- AC3 Given the modify answer is lost, or the cancel is refused because the stop already filled, When that happens, Then the order is read back and no exit is sent for quantity already closed.
- AC4 Given any exit, When it is about to be sent, Then positions are read twice first and nothing is sent beyond the broker-held quantity.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
