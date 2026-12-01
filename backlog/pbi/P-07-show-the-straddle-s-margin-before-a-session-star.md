---
key: P-07
title: "Show the straddle's margin before a session starts and on its card"
type: story
epic: Paper
release: v0.4
risk: r2
size: S
requirements: [PAP-08, UX-11]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03, P-29, B-13]
---
## Story
As the straddle trader, I want the broker's basket margin for the straddle shown before I start a session and on its card, so that a session I couldn't fund is flagged.

## Acceptance criteria
- AC1 Given the live environment, When the start sheet opens, Then the broker basket margin for the ATM straddle at the chosen lots is shown; outside live, B-13's estimate, labelled "estimate".
- AC2 Given a re-entry during the day, When margin needed exceeds free capital, Then the re-entry is marked "unfunded" in paper.
- AC3 Given the basket-margin call refused or timed out, When the sheet opens, Then B-13's estimate is shown labelled "estimate (broker unavailable)".

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, e2e.
