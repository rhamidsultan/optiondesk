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
- TC-P-06-1 (AC1, unit) Closed days; no price, no fill; a day with more than 5 minutes without a price of a sold option does not count; a day
  whose prices stop is closed the next day; what the page says about the prices.

- TC-P-06-2 (unit) Trading days on which nothing ran are listed afterwards and marked as worked out afterwards. A stored day that is shown
  again, and a day its backtest leaves out, are in no total.
- TC-P-06-3 (AC1, unit) An open page is told when prices stop coming or the runner is gone, as long as anything is sold.
- TC-P-06-4 (unit) Before the entry a session says that the closing prices of the day before are missing.

## Built with P-03 (30 Dec 2026)
- AC1 but the alert (P-12). The page warns when prices are more than 2 minutes behind. AC2, setting a day aside by hand, is open.
