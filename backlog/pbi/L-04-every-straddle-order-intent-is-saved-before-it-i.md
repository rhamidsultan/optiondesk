---
key: L-04
title: "Every straddle order intent is saved before it is sent, and never resent blindly"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-01, OMS-18, NFR-02]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-02]
---
## Story
As the straddle trader, I want each order written with a unique tag before it goes to the broker, and looked up by tag when its outcome is unknown, so that a crash or timeout never doubles a leg.

## Acceptance criteria
- AC1 Given an order, When it is about to be sent, Then its intent (session, leg, purpose, side, qty, price, tag) is committed with status SENDING first.
- AC2 Given a timeout or network error, When the outcome is unknown, Then no other order is sent for that leg until the tag is resolved: found → adopted; absent from two order-book reads at least 10 s apart and from trades → NOT_PLACED; a later appearance is still adopted. A refusal is never treated as unknown.
- AC3 Given a restart, When the order service starts, Then every SENDING intent is resolved by tag before any session resumes.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
