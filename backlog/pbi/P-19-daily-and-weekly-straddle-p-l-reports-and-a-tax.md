---
key: P-19
title: "Daily and weekly straddle P&L reports and a tax export"
type: story
epic: Reports
release: v0.4
risk: r1
size: M
requirements: [MON-08, MON-09]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-14, P-03]
---
## Story
As the straddle trader, I want daily and weekly P&L net of charges (paper and live apart), the last day's result after the close, and a tax-ready export, so that I always know where the straddle stands.

## Acceptance criteria
- AC1 Given a day, When it closes, Then a daily report shows net P&L per session, paper and live totals apart; until the next open, Home shows that dated result instead of zeros.
- AC2 Given a financial year, When I export, Then realised trades are listed with buy and sell values, charges and dates, in CSV.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, e2e.
