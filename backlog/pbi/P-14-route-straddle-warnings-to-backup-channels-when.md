---
key: P-14
title: "Route straddle warnings to backup channels when the phone is away"
type: story
epic: Alerts
release: v0.4
risk: r2
size: S
requirements: [MON-11]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-12]
---
## Story
As the straddle trader, I want warnings sent to Telegram or email too when my phone has been disconnected for about a minute, so that I hear about my straddle when the app is closed.

## Acceptance criteria
- AC1 Given no live connection from any of the user's devices for 60 s, When a warning fires, Then it also goes to the backup channels.
- AC2 Given a device reconnects, When the next warning fires, Then it goes to push only (unless critical).

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
