---
key: L-31
title: "An incident page for every critical straddle alert"
type: story
epic: Incidents
release: v1.0
risk: r3
size: M
requirements: [MON-14]
reviewers: [order-execution-reviewer, ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-13]
---
## Story
As the straddle trader, I want any critical alert to open a page with what happened, what the system did, my current exposure and the next safe action, so that I can act calmly.

## Acceptance criteria
- AC1 Given a critical alert, When I open it, Then the page shows a timeline, actions taken, open legs with their broker stops, and one safe action from a table per incident type (stop gone → re-protect; mismatch → resize per L-16; one-sided → close per L-13b), run through L-30 behind a slide.
- AC2 Given the incident is resolved, When I close it, Then it stays in the history with my note.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: e2e.
