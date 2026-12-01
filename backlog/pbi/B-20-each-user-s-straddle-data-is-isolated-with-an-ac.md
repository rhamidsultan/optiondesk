---
key: B-20
title: "Each user's straddle data is isolated, with an activity log"
type: story
epic: App
release: v0.2
risk: r2
size: M
requirements: [USR-01, USR-05]
nn: true
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-19]
---
## Story
As the owner, I want every straddle spec, run, session and log tied to its user and an activity log, so that no user can see or change another's straddle.

## Acceptance criteria
- AC1 Given two users, When either reads specs, runs, sessions or logs, Then only their own rows are returned (enforced in the data layer and by a Postgres row-level policy).
- AC2 Given sign-ins, settings changes, spec changes and run starts or deletions, When they happen, Then each is appended to the user's activity log with time, device and outcome.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, e2e.
