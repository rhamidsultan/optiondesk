---
key: B-11
title: "The straddle's day filters skip unsafe days and say why"
type: story
epic: Straddle spec
release: v0.2
risk: r1
size: S
requirements: [STR-09, MKT-08, RISK-10]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, F-16]
---
## Story
As the straddle trader, I want the VIX band, VIX jump, opening gap and event-day filters checked before entry, so that the straddle sits out the days it tends to lose on.

## Acceptance criteria
- AC1 Given VIX outside the band, a VIX jump above the setting, a gap from yesterday's exchange close above the setting, or an event in F-16's table, When the entry time comes, Then no trade is made and the day is labelled with that reason.
- AC2 Given the VIX-jump and gap checks need the previous trading day's NIFTY and VIX closes, When a backtest starts, Then that day (from F-03) is read as warm-up, neither traded nor counted; with no previous close the day is skipped with "no previous close".
- AC3 Given the filter's daily history, When a session restarts, Then the history is restored with the session's state.

## Notes
The first stored bar of a day is not always the opening: the 1-second recordings often lack 09:15. Without a bar that starts at the
opening the gap is not known, and the day is skipped with "no opening price" (functional-reviewer, 29 Dec 2026).

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
