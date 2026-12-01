---
key: P-16
title: "Morning pre-flight and login reminders before the straddle's entry"
type: story
epic: Health
release: v0.4
risk: r2
size: M
requirements: [MON-10, LIVE-03]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-29, P-12, F-03]
---
## Story
As the straddle trader, I want a pre-flight before the open and reminders to log in to the broker, so that the 09:20 entry never fails for a reason I could have fixed.

## Acceptance criteria
- AC1 Given a trading day, When pre-flight runs at `settings.preflight_time`, Then it checks broker token per user, static IP, feed, clock offset (alert above 100 ms), disk, and each session armed for today.
- AC2 Given no broker login yet, When F-03's open minus settings.login_reminder_min (defaults 45 and 30) comes, Then a reminder is sent, and the home screen counts down to the entry time.
- AC3 Given a failed check, When pre-flight ends, Then a warning alert names it and the session card shows it.
- AC4 Given a non-live environment, When pre-flight runs, Then the broker and IP checks are reported "skipped: not live" with zero gateway calls.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
