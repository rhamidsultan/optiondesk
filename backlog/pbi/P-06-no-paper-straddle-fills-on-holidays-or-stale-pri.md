---
key: P-06
title: "No paper straddle fills on holidays or stale prices, and bad days can be set aside"
type: story
epic: Paper
release: v0.4
risk: r2
size: S
requirements: [PAP-06, RISK-07]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03, F-03]
---
## Story
As the straddle trader, I want paper to refuse fills on holidays and stale prices, and to let me exclude a bad day's cycles while keeping them, so that paper results stay honest.

## Acceptance criteria
- AC1 Given a holiday, weekend, missing day or a price older than settings.max_price_age_s, When a paper fill is due, Then no fill happens, no new entries start, open legs keep their stops, the first fresh price beyond a stop fills as a gap (B-07), and a warning alert is raised.
- AC2 Given a day the owner excludes, When results are shown, Then its cycles are labelled "excluded: <reason>" and left out of totals but not deleted.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
