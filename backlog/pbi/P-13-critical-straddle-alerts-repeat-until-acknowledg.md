---
key: P-13
title: "Critical straddle alerts repeat until acknowledged; others can be muted"
type: story
epic: Alerts
release: v0.4
risk: r2
size: S
requirements: [MON-02, MON-03, UX-18]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-12, F-03]
---
## Story
As the straddle trader, I want critical alerts (stop not placed, stop gone, mismatch, rejection, kill switch, day limit hit, runner down, logged out in market hours) repeated until I acknowledge them, and informational ones mutable, so that nothing urgent is missed and nothing trivial wakes me.

## Acceptance criteria
- AC1 Given a critical alert, When it is not acknowledged, Then it repeats every 2 minutes on every channel.
- AC2 Given an informational type (entry, exit, stop moved, re-entry, daily summary), When it is muted, Then it is not sent; quiet hours apply only outside market hours.
- AC3 Given quiet hours, When a critical alert fires, Then it is sent anyway.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
