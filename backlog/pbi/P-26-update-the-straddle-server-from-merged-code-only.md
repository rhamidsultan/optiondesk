---
key: P-26
title: "Update the straddle server from merged code only, never in market hours, with rollback"
type: story
epic: Deploy
release: v0.4
risk: r2
size: M
requirements: [SEC-04, SEC-07]
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [S0-06, P-05, F-03]
---
## Story
As the owner, I want one-tap updates to accepted versions with automatic rollback, refused during market hours, so that an update never disturbs a running straddle.

## Acceptance criteria
- AC1 Given an accepted version, When I tap Update, Then the server pulls that image, restarts, runs its health check and rolls back by itself if the check fails.
- AC2 Given a trading day in F-03, When an update is requested from settings.deploy_block_before_min before the open until the F&O close, Then it is refused unless the owner types HOTFIX, which is logged and alerted.
- AC3 Given running sessions, When an update completes, Then every session resumes (P-05) and the version is shown in the app.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
