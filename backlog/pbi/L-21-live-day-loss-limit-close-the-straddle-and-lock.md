---
key: L-21
title: "Live day loss limit: close the straddle and lock until the next open"
type: story
epic: Risk
release: v1.0
risk: r3
size: M
requirements: [RISK-04, RISK-15, RISK-01]
nn: true
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-13b, L-20, F-05]
---
## Story
As the straddle trader, I want the day's realised plus open P&L, after charges, checked on every price, and the session closed and locked when it reaches the day loss limit, so that one bad day stays one bad day.

## Acceptance criteria
- AC1 Given day P&L ≤ −day loss limit (spec and account, strictest), When it is reached, Then every leg is exited through L-13a, no re-entry is made, and LIVE is locked for the user until the next trading day's open.
- AC2 Given the lock, When I try to arm or resume live in the app, Then it is refused until the next open; paper keeps running.
- AC3 Given day P&L at or above day_target (when above 0), When reached, Then all legs are exited through L-13b and nothing re-enters; no lock.
- AC4 Given a re-entry working when a day limit is reached, When it is handled, Then the re-entry is cancelled (confirmed) before the exits; a fill is exited.
- AC5 Given prices older than settings.stale_s, When the day limit cannot be computed, Then a critical alert says broker stops are the only cap.
- AC6 Given a restart, When the service starts, Then the day lock persists.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
