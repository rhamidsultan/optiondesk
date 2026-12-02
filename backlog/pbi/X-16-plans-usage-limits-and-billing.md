---
key: X-16
title: "Plans, usage limits and billing"
type: story
epic: Users
release: v1.x
risk: r2
size: M
requirements: [USR-06]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-13, X-18, B-18]
---
## Story
As the operator, I want plans with limits on backtest compute, live sessions and users per organisation, with billing, so that the platform can serve more people at a known cost.

## Acceptance criteria
- AC1 Given a plan, When a user exceeds a limit, Then the action is refused naming the limit.
- AC2 Given usage, When a month ends, Then an invoice line per user is produced.
- AC3 Given a limit reached, When the user exits, tightens a stop or uses the kill switch, Then it is never refused, and running sessions are never stopped.

## Notes
Ask a chartered accountant whether invoices need GST before refining.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
