---
key: P-22
title: "Every straddle screen is designed for empty, stale, offline and reconnecting states"
type: story
epic: Home
release: v0.4
risk: r0
size: M
requirements: [UX-10, UX-13, UX-14]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-21, P-20, F-06]
---
## Story
As the straddle trader, I want each screen to say what to do when there is no data, stale data, no connection or a reconnect, so that I never decide on stale numbers.

## Acceptance criteria
- AC1 Given no server connection, When the app opens, Then it shows the last snapshot greyed with "last seen hh:mm", disables live commands (never queues them) and shows the broker emergency number from F-06's broker table.
- AC2 Given a reconnect, When data returns, Then prices and feed age appear first, then positions, then any pending prompt.
- AC3 Given empty, loading, stale, error and logged-out states, When each occurs, Then the screen says what it means and the next step.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
