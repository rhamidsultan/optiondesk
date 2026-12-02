---
key: L-16
title: "On a straddle mismatch, stops are resized first and the session waits for me"
type: story
epic: Reconciliation
release: v1.0
risk: r3
size: M
requirements: [OMS-14, OMS-23, OMS-24]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-15]
---
## Story
As the straddle trader, I want a mismatch handled by first resizing each broker stop to the real position, then stopping the session, so that a wrong-sized stop never leaves me long or naked.

## Acceptance criteria
- AC1 Given a broker stop for a quantity other than the position (for example 130 on 65), When the mismatch is handled, Then the stop is resized to the broker-held quantity before anything else; if the broker holds nothing or a long, the stop is cancelled (confirmed); a lost or refused resize raises a critical alert and the session stays stopped.
- AC2 Given the resize, When it is done, Then the affected session stops; resuming re-runs reconciliation and needs my deliberate confirmation.
- AC3 Given a contract another live session of the user holds, When an entry on it would be sent, Then it is refused at the pre-trade check.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
