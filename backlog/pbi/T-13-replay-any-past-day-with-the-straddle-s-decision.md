---
key: T-13
title: "Replay any past day with the straddle's decisions"
type: story
epic: Research
release: v0.3
risk: r0
size: M
requirements: [BT-19]
reviewers: [ui-reviewer, backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, B-10, T-12]
---
## Story
As the straddle researcher, I want to play or step through a past day minute by minute with the chart, the straddle's decisions and its legs, so that I can watch it trade.

## Acceptance criteria
- AC1 Given a day and a spec version, When replay plays, Then the clock steps one minute at a time (or faster) and the chart, legs and P&L update.
- AC2 Given a decision (entry, stop, re-entry, close), When replay reaches it, Then it pauses and shows the reason.
- AC3 Given the same day and spec, When replay ends, Then its trades equal the backtest's for that day.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e, golden.
