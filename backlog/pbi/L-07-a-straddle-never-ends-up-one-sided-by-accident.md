---
key: L-07
title: "A straddle never ends up one-sided by accident"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-04]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-06, L-08, L-13a]
---
## Story
As the straddle trader, I want a refusal, partial fill or timeout on either leg handled so that I never hold one leg I didn't mean to, so that the straddle's risk stays the one I chose.

## Acceptance criteria
- AC1 Given either leg filled and the other refused or unfilled after the chase, When the entry ends, Then the filled leg is closed through L-13b, the session pauses for the day, and a critical alert is sent ("one-sided entry closed").
- AC2 Given a partial fill, When the chase ends, Then the remainder is cancelled and the cancel confirmed, the stop sized to the final filled quantity, and the other leg reduced to the same quantity.
- AC3 Given a re-entry of one leg is refused, When it happens, Then the leg stays flat, no further re-entry is tried for it today, and an alert is sent.
- AC4 Given one leg's outcome is unknown, When the entry is handled, Then nothing is done to the other leg until L-04 resolves it.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
