---
key: B-06
title: "Inside a minute, leg stops and re-entries resolve in a conservative order"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-02]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04]
---
## Story
As the straddle researcher, I want each minute visited open, then high or low in the likelier order, then close, so that a stop and a re-entry in the same minute are not resolved in my favour.

## Acceptance criteria
- AC1 Given a 1-minute option bar, When the engine walks it, Then it visits open, the extreme closer to the open first, the other extreme, then close.
- AC2 Given a leg's stop and its re-entry price both touched in one minute, When the minute is walked, Then the stop is taken first and the re-entry only after a later visit to the re-entry price.
- AC3 Given both legs' stops touched in one minute, When the minute is walked, Then both stop out, and trail-to-cost does not save the second leg.
- AC4 Given the walk order between the two legs is a guess, When a result is shown, Then it counts the minutes where both legs crossed a level.
- AC5 Given a minute whose low reaches a stopped leg's first sold price but whose close is above it, When the minute is walked, Then the leg re-enters at that price less settings.reentry_slippage (never at the low), and the result counts intrabar-only re-entries.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
