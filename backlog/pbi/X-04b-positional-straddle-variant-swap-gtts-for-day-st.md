---
key: X-04b
title: "Positional straddle variant: swap GTTs for day stops each morning without a gap"
type: story
epic: Straddle variants
release: v1.x
risk: r3
size: M
requirements: [OMS-08, OMS-20, OMS-12]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-04a, L-03, L-13a, L-15]
---
## Story
As the straddle trader, I want each morning's GTT replaced by a day stop make-before-break, so that a held leg is never without a stop and never closed twice.

## Acceptance criteria
- AC1 Given a valid token and price inside the trigger, When the session starts, Then the day stop is confirmed before the GTT is deleted.
- AC2 Given the market opens past the trigger, When the GTT fires, Then its fill is looked up and only an unfilled remainder is exited.
- AC3 Given no broker login by the entry time, When it passes, Then the GTT stays and a critical alert fires.
- AC4 Given a restart mid-swap, When it resumes, Then reconciliation leaves exactly one stop per leg.
- AC5 Given a stop order id the broker no longer knows, When seen, Then it is treated as "stop gone" at once.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: failure-path.
