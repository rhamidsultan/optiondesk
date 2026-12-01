---
key: L-24
title: "Exposure view across straddle sessions"
type: story
epic: Risk
release: v1.0
risk: r2
size: M
requirements: [RISK-09]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-20]
---
## Story
As the straddle trader, I want net delta, gamma, vega, margin use and the worst case at ±x% across my sessions, so that several straddles don't add up to more than I think.

## Acceptance criteria
- AC1 Given open sessions, When the exposure view opens, Then it shows net Greeks, margin use, worst case at ±1/2/3% spot (at stop limits) and concentration by expiry.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit.
