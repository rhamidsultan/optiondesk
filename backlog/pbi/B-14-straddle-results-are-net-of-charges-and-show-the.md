---
key: B-14
title: "Straddle results are net of charges and show the full set of figures"
type: story
epic: Results
release: v0.2
risk: r1
size: M
requirements: [BT-10, BT-11]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, B-13, F-16]
---
## Story
As the straddle researcher, I want each run to show net P&L and every figure the requirements list, so that I judge the straddle on what it would really have earned.

## Acceptance criteria
- AC1 Given a run, When results are built, Then they show net P&L, max drawdown, win rate, average win and loss, expectancy, trades, charges, stop slippage, P&L by year and month, parameters and dates; gross is never shown alone.
- AC2 Given a run, When results are built, Then they also show Sortino, Calmar, return on margin, peak and average margin, unfunded entries, P&L on event days vs others, P&L by weekday and by days to expiry, and the index move during each cycle.
- AC3 Given re-entries, When results are built, Then they show cycles with 0, 1, … re-entries and the P&L of each group, and the P&L of re-entered legs alone.

## Test cases
Eight days written by hand; every figure is worked out in the test.
- TC-B-14-1 (AC1, unit) Net, charges, slippage, wins and losses, the average day, the deepest fall with its days, Sortino and Calmar.
- TC-B-14-2 (AC2, unit) Every grouping (year, month, weekday, days to expiry, re-entries, event days) adds up to the run.
- TC-B-14-3 (AC3, unit) What the legs that were sold again made, after their own charges.

## Decided when built (29 Dec 2026)
- `optiondesk.backtest.results`; the command line prints it. The page comes with the stored runs (B-18, #41).
- Sortino is yearly, from the days' rupees; Calmar is the average day times 252 over the deepest fall. Neither needs the capital.
- Return on margin, peak and average margin and unfunded entries need the margin model (B-13, #36). The index's move during a cycle is
  not shown yet. Until then AC2 is partly open.
- The page is the one of a stored run, `/runs?id=…` (30 Dec 2026, with B-18).
