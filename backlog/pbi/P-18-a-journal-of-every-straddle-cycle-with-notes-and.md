---
key: P-18
title: "A journal of every straddle cycle with notes and tags"
type: story
epic: Journal
release: v0.4
risk: r0
size: M
requirements: [MON-07, UX-08]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-15, T-12]
---
## Story
As the straddle trader, I want each cycle in a journal with its legs, re-entries, prices, reasons, charges and slippage vs plan, plus my notes and tags, so that I learn from each day.

## Acceptance criteria
- AC1 Given a closed cycle, When it is in the journal, Then it has its own page with legs, events, charges, slippage and a link to its chart (T-12).
- AC2 Given a cycle, When I add a note or tag, Then it is saved and searchable; stats by tag are shown.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
