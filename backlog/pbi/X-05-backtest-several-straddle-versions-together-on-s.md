---
key: X-05
title: "Backtest several straddle versions together on shared capital"
type: story
epic: Research
release: v1.x
risk: r1
size: M
requirements: [BT-26]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, B-12, B-13, B-14]
---
## Story
As the straddle researcher, I want several straddle specs run together with one capital, one day limit and one margin, so that I see the combined account.

## Acceptance criteria
- AC1 Given 2+ specs, When the portfolio run happens, Then each spec's fills equal its solo run on days the shared limits never bind.
- AC2 Given simultaneous entries with margin for only one, When they are due, Then the first-listed spec enters and the other is counted "refused: margin".
- AC3 Given the combined day loss reached, When it is reached, Then every spec squares off and nothing re-enters that day.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: golden.
