---
key: L-18
title: "Exit a leg, tighten a stop or exit all from the phone, deliberately"
type: story
epic: Control
release: v1.0
risk: r3
size: M
requirements: [OMS-15, UX-04]
reviewers: [order-execution-reviewer, ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-30, L-10, L-13b]
---
## Story
As the straddle trader, I want per-leg exit and stop-tightening and per-session exit-all and pause, each behind a slide with the exact rupees and lots, so that I can step in without accidents.

## Acceptance criteria
- AC1 Given a live leg, When I slide "Exit", Then the sheet first shows lots, price and estimated P&L, and the exit follows L-13a.
- AC2 Given "Tighten stop", When I choose a new level, Then loosening is not offered.
- AC3 Given "Pause new entries", When it is on, Then no re-entry is made; open legs keep their stops.
- AC4 Given each action, When it is done, Then it is in the activity log.
- AC5 Given "Exit all", When I slide it, Then every leg is exited through L-13b.
- AC6 Given a leg I exit, When its price returns to the re-entry level, Then it does not re-enter that cycle; Resume before last_entry_time starts a fresh cycle, and after it nothing.
- AC7 Given the phone offline, When I open the session, Then the actions are disabled, never queued.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: e2e, failure-path.
