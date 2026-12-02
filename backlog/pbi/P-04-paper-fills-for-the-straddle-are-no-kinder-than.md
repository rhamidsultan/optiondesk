---
key: P-04
title: "Paper fills for the straddle are no kinder than backtest fills"
type: story
epic: Paper
release: v0.4
risk: r2
size: M
requirements: [PAP-02, PAP-10]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-02, P-03, B-07, B-08, B-17, F-07]
---
## Story
As the straddle trader, I want paper fills to use the same fill model as backtests, 1-second bid/ask when recorded, so that paper results don't flatter the straddle.

## Acceptance criteria
- AC1 Given a paper sell or buy-back, When it fills, Then it uses that second's bid or ask if recorded, else the 1-minute price with the stated slippage, and the fill says which.
- AC2 Given a leg stop, When it fills in paper, Then it fills with the same stop slippage as B-07, never exactly at the trigger by default.
- AC3 Given a stop trigger above the leg's upper circuit (F-07), When it is placed in paper, Then it is capped as L-09 does live.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, replay.
