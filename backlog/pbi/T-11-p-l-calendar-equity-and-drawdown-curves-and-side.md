---
key: T-11
title: "P&L calendar, equity and drawdown curves, and side-by-side straddle runs"
type: story
epic: Results
release: v0.3
risk: r0
size: M
requirements: [BT-13, UX-08]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-14, B-15, B-22]
---
## Story
As the straddle researcher, I want a calendar by close day, equity and drawdown curves and up to three runs side by side, so that I compare straddle settings at a glance.

## Acceptance criteria
- AC1 Given a run, When the calendar opens, Then each trading day shows the cycle's net P&L, coloured and signed.
- AC2 Given a run, When the curves open, Then equity and drawdown are drawn on the same dates.
- AC3 Given 2–3 runs, When compared, Then their headline figures and curves sit side by side with settings that differ highlighted.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e.
