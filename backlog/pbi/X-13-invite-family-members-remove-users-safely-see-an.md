---
key: X-13
title: "Invite family members; remove users safely; see and revoke devices"
type: story
epic: Users
release: v1.x
risk: r3
size: M
requirements: [USR-04, USR-10, OMS-16, USR-03]
nn: true
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-19, B-20, L-19, P-12, X-18]
---
## Story
As the owner, I want to invite users with one-time codes, remove them safely and see and revoke every signed-in device, so that more people can run the straddle on their own accounts.

## Acceptance criteria
- AC1 Given an invite, When the code is older than 48 hours or used, Then it is refused.
- AC2 Given a removed user, When removed, Then entries stop at once, L-19 runs on their live sessions, the owner gets a critical alert if they are not flat within 60 s, and the audit trail is kept.
- AC3 Given a revoked device, When it sends requests, Then they are refused within 5 s and logged; a new-device sign-in alerts the user through P-12.
- AC4 Given areas research, paper, live, settings and users with levels none / view / use, When a user without access tries an action, Then it is refused and logged.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit, e2e, failure-path.
