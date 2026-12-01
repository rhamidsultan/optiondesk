---
key: B-05
title: "Straddle decisions use only data known at the time; fills come after it"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-01, DATA-06]
nn: true
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04]
---
## Story
As the straddle researcher, I want the ATM strike, filters, stops and re-entries decided only from data known at that moment and filled at the next tradeable price, so that backtests never peek ahead.

## Acceptance criteria
- AC1 Given the entry decision at 09:20, When the ATM strike is picked, Then it uses the index price known at 09:20, not the price of the bar the order fills in.
- AC2 Given a decision at time t on 1-minute data, When the order fills, Then it fills at the next bar's open or an intrabar point after t, never inside the bar that produced the decision.
- AC3 Given the day filter's gap check, When it runs, Then it uses yesterday's exchange close and today's opening price only.
- AC4 Given a hand-built fixture day, When the backtest runs, Then the backtest-auditor's lookahead checklist passes with each trade re-derived from raw prices.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
