---
key: P-09
title: "Compare each straddle session after the close with its 1-minute and 1-second backtests"
type: story
epic: Compare
release: v0.4
risk: r1
size: M
requirements: [BT-23]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-02, P-03, B-15, B-17]
---
## Story
As the straddle researcher, I want each paper session compared after the close with 1-minute and 1-second backtests of the same day, so that differences in entries, stops and re-entries are found the same evening.

## Acceptance criteria
- AC1 Given a closed day, When the comparison runs (refused during market hours), Then per session it shows paper, 1-minute and 1-second results with each fill matched or unmatched.
- AC2 Given matched trades, When they are listed, Then entry and exit time and price differences are shown, and labels (late start, carried in, holiday fill) explain the rest.
- AC3 Given a re-entry on one side only, When it is listed, Then it shows the price path that triggered it on that side.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, replay.
