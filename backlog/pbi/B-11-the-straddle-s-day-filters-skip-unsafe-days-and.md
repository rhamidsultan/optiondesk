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

## Test cases
- TC-B-11-1 (AC1, unit) Each limit, reached exactly and passed by a paisa; the reasons in words; events from the dated table.
- TC-B-11-2 (AC2, unit) What is not known keeps the strategy out, unless its filter is off: the first day, a day after a missing one.
- TC-B-11-3 (AC1, B-05 AC3, unit) The day is judged on the prices known at the entry time and the closing values of the day before.

## Decided when built (29 Dec 2026)
- The gap is the index's FIRST price of the day against the last one of the trading day before (the exchange's closing value where it
  is stored), as `docs/STRATEGY.md` says. Algo Lab's filter compares the price at the entry time instead (Hamid to choose).
- The 1-second recordings often lack 09:15. A first price up to 5 minutes after the opening is taken for the opening; without one the day
  is left alone.
- AC3 (history restored after a restart) comes with paper trading.
