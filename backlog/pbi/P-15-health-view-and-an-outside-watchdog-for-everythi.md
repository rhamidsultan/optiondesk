---
key: P-15
title: "Health view and an outside watchdog for everything the straddle depends on"
type: story
epic: Health
release: v0.4
risk: r2
size: M
requirements: [MON-04, MON-05]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-01, P-03, P-12, F-03]
---
## Story
As the straddle trader, I want one health view (feed, recorder, runner, broker login, disk, last job, version) and an outside watchdog, so that I know the straddle can trade before it tries.

## Acceptance criteria
- AC1 Given the checks run every settings.health_interval_s, When one fails once, Then it is amber; twice in a row, red.
- AC2 Given the runner and recorder, When they stop sending heartbeats for 2 minutes during F-03 market hours, Then a watchdog on a host other than the server (named in docs/STATUS.md) alerts by email and Telegram.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, e2e.
