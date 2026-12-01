---
key: L-17
title: "A broker token that dies mid-day pauses the straddle but keeps its stops"
type: story
epic: Orders
release: v1.0
risk: r3
size: S
requirements: [OMS-25]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-03, L-15]
---
## Story
As the straddle trader, I want an expired or invalidated broker token treated as an outage, so that entries and re-entries pause while broker stops keep protecting the legs.

## Acceptance criteria
- AC1 Given a token error mid-day, When it happens, Then new entries and re-entries pause, broker stops stay, and a critical alert asks me to log in again.
- AC2 Given I log in again, When the token is valid, Then reconciliation runs before the session resumes.
- AC3 Given an exit, chase or trail modify in flight when the token dies, When I log in again, Then it is resolved by tag, and the alert meanwhile states "broker stops only; worst case ₹X".

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
