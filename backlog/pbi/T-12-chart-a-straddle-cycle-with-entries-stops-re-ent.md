---
key: T-12
title: "Chart a straddle cycle with entries, stops, re-entries and exits marked"
type: story
epic: Results
release: v0.3
risk: r0
size: M
requirements: [UX-07]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-15, F-08, B-21]
---
## Story
As the straddle researcher, I want to tap a cycle and see both legs' prices and the index with every entry, stop, trail move, re-entry and exit marked, so that I see why the day went as it did.

## Acceptance criteria
- AC1 Given a cycle, When its chart opens, Then CE, PE and NIFTY are drawn for the day with markers for each event in B-15.
- AC2 Given a stop level, When it moves (trail to cost), Then the stop line steps on the chart at that time.
- AC3 Given any symbol, When I open it from search, Then its 1-minute chart for a chosen day is shown.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e.
