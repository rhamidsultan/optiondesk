---
key: P-23
title: "Hide amounts, light and dark themes, readable and accessible straddle screens"
type: story
epic: Home
release: v0.4
risk: r0
size: S
requirements: [UX-09, UX-12]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-21]
---
## Story
As the straddle trader, I want to hide amounts in public, switch themes and read the screens at arm's length with a screen reader if needed, so that the app works wherever I am.

## Acceptance criteria
- AC1 Given "hide amounts", When it is on, Then rupee amounts are masked and only percentages are shown.
- AC2 Given any screen, When checked, Then text scales with the system setting, touch targets are at least 44 px and every control has a screen-reader label.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
