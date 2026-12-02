---
key: X-08b
title: "Signed webhook signals as a paper-only entry condition"
type: story
epic: Strategies
release: v1.x
risk: r2
size: M
requirements: [STR-15]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, P-03, B-20]
---
## Story
As a researcher, I want signed webhooks from a charting tool usable as an entry condition in paper, so that outside signals can be tested.

## Acceptance criteria
- AC1 Given a webhook with an invalid HMAC-SHA256 signature, a timestamp older than 60 s, or a reused nonce, When it arrives, Then it is refused and logged.
- AC2 Given more than the per-minute limit (default 6), When they arrive, Then the extra ones are refused.
- AC3 Given a live session, When a webhook arrives, Then it never drives its entries.

## Out of scope
Live use of webhooks needs its own r3 PBI.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
