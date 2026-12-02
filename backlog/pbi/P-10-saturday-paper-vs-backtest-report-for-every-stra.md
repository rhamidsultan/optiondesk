---
key: P-10
title: "Saturday paper-vs-backtest report for every straddle session"
type: story
epic: Compare
release: v0.4
risk: r2
size: M
requirements: [PAP-07, MON-13]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-09, P-12]
---
## Story
As the straddle trader, I want an automatic Saturday report per session of paper vs backtest over the week, with a plain verdict, so that I know whether paper still tracks the backtest.

## Acceptance criteria
- AC1 Given the week, When the report runs on Saturday, Then per session it shows paper P&L, backtest P&L on the same days, the gap, matched vs unmatched fills, average fill difference, stop slippage, late starts and thin-data days.
- AC2 Given the data used, When the report is built, Then it shows the last sync time, last bar and report time, and refuses to give a verdict if data is older than a day.
- AC3 Given the report, When it is ready, Then it is sent by push and email.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
