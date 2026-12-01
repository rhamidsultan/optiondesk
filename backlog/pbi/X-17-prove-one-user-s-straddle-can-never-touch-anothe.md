---
key: X-17
title: "Prove one user's straddle can never touch another's"
type: story
epic: Users
release: v1.x
risk: r3
size: M
requirements: [USR-01, NFR-08, NFR-09]
nn: true
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-20, B-18, L-01, L-05, L-29, L-30]
---
## Story
As the operator, I want isolation tested end to end (orders, positions, keys, logs, load) and the server cost per user measured, so that many users can run straddles without affecting each other.

## Acceptance criteria
- AC1 Given two users with fake-broker live sessions, When one sends commands for the other's session ID, Then they are refused and logged.
- AC2 Given user A running a 2-year sweep on 8 workers plus 10 paper sessions, When user B's stop is due, Then it is sent within 1 s in 100 of 100 trials on the fake broker.
- AC3 Given A's order service, When it asks for B's token, Then it is refused and logged.
- AC4 Given B-20 AC1, When it is re-run end to end across logs and journals, Then it passes.
- AC5 Given the load test, When it ends, Then CPU, memory and cost per user are recorded in STATUS.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: e2e, failure-path.
