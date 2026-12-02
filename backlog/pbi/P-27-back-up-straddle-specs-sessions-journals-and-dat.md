---
key: P-27
title: "Back up straddle specs, sessions, journals and data, and prove the restore"
type: story
epic: Deploy
release: v0.4
risk: r2
size: M
requirements: [SEC-05]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [S0-06]
---
## Story
As the owner, I want nightly backups and a monthly restore drill to staging, so that losing the server never loses the straddle's history.

## Acceptance criteria
- AC1 Given the database and the data store, When the nightly job runs, Then a backup encrypted with a key that is not stored on the server is written off the server and its checksum recorded.
- AC2 Given the monthly drill, When the restore runs on staging, Then broker keys, tokens and alert credentials are excluded, staging's check asserts none are present (SEC-08), and row counts and the last cycle match.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
