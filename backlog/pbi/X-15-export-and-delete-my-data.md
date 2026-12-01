---
key: X-15
title: "Export and delete my data"
type: story
epic: Users
release: v1.x
risk: r2
size: M
requirements: [USR-08, REG-06]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-20, P-17, P-27, L-29]
---
## Story
As a user, I want to export all my data and delete my account, so that my data duties are met.

## Acceptance criteria
- AC1 Given export, When I request it, Then a file with my specs, runs, sessions, journal and activity log is produced within 24 hours and holds no keys or tokens.
- AC2 Given deletion, When confirmed, Then my data is removed except logs inside the dated, sourced retention period, which are kept and marked; broker keys are destroyed; backups expire within P-27's cycle.
- AC3 Given open positions, working orders or armed sessions, When I ask to delete, Then deletion is refused and names them.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: e2e.
