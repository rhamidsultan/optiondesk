---
key: P-20
title: "Home answers \"is my straddle safe and what is it making?\" at a glance"
type: story
epic: Home
release: v0.4
risk: r0
size: M
requirements: [UX-03, UX-06]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03, P-21, B-21]
---
## Story
As the straddle trader, I want Home to show today's P&L (paper and live apart), each open leg with distance to its stop, re-entries left, alerts needing action and the index strip, refreshing every second, so that one glance tells me where I stand.

## Acceptance criteria
- AC1 Given open sessions, When Home is open, Then each session card shows both legs with price, distance to stop, re-entries left, and day P&L.
- AC2 Given Home visible, When prices change, Then it refreshes about once a second without moving scroll position or closing sections; slower in the background.
- AC3 Given the index strip, When Home opens, Then NIFTY, BANKNIFTY, SENSEX and VIX are shown.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
