---
key: B-22
title: "Straddle results readable on the phone"
type: story
epic: Results
release: v0.2
risk: r0
size: M
requirements: [BT-10, BT-12]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-14, B-15, B-19, B-21]
---
## Story
As the straddle trader, I want a results screen for each run, so that I can read a straddle backtest on my phone in the evening.

## Acceptance criteria
- AC1 Given a run, When I open it, Then the headline shows net P&L, max drawdown, win rate and trades, with the full figures below.
- AC2 Given a run, When I tap a cycle, Then I see its legs, fills, reasons and charges (B-15).
- AC3 Given research mode or model prices were used, When the screen opens, Then that label is shown above the headline.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: e2e.
