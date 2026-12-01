---
key: X-01a
title: "Backtest and paper-trade the straddle on BANKNIFTY and SENSEX"
type: story
epic: Straddle variants
release: v1.x
risk: r1
size: M
requirements: [MKT-09, MKT-01, BT-06]
nn: true
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-02, F-03, F-04, F-05, F-07, F-17, B-09]
---
## Story
As the straddle trader, I want the same straddle backtested and paper-traded on BANKNIFTY (monthly) and SENSEX (BSE weekly), so that I can judge other indices once NIFTY is proven.

## Acceptance criteria
- AC1 Given a spec with underlying BANKNIFTY or SENSEX, When it runs, Then expiries, lots, strike step, charges (BFO for SENSEX) and calendar come from that index's dated rows.
- AC2 Given a date with no dated row for that index, When it runs, Then it refuses and names the missing table.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit, golden.
