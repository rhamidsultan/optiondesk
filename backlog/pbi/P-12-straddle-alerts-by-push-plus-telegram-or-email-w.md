---
key: P-12
title: "Straddle alerts by push plus Telegram or email, with a test send"
type: story
epic: Alerts
release: v0.4
risk: r2
size: M
requirements: [MON-01, MON-12]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-21]
---
## Story
As the straddle trader, I want alerts on my phone and on at least one more channel, so that a straddle problem reaches me even if push fails.

## Acceptance criteria
- AC1 Given a user, When they open alert settings, Then they can enable push, Telegram and email and send a test to each.
- AC2 Given a critical alert, When it is sent, Then it goes to push and every other enabled channel; push alone is never enough.
- AC3 Given a channel send refused or timed out, When it fails, Then it is retried settings.alert_retries times and the failure shows in health.
- AC4 Given push is the only working channel, When a paper session starts, Then it warns that critical alerts need a second channel.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, e2e.
