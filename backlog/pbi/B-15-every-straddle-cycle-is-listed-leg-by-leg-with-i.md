---
key: B-15
title: "Every straddle cycle is listed leg by leg with its reasons and the data it used"
type: story
epic: Results
release: v0.2
risk: r1
size: S
requirements: [BT-12, DATA-09]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, F-11]
---
## Story
As the straddle researcher, I want each day's cycle with every leg, fill, time, reason and charge, so that I can check any day by hand.

## Acceptance criteria
- AC1 Given a run, When the trade list is built, Then each cycle lists entry, stops, trail-to-cost moves, re-entries, day-limit closes and square-off, each with time, price, reason and charges.
- AC2 Given each fill, When it is listed, Then it says which data it used (1-second, 1-minute source, or model) and the run's header shows the share of fills on real prices.
- AC3 Given a cycle, When it is exported, Then the CSV has the same rows as the screen.
- AC4 Given a run, When its header is built, Then it shows how many days were complete, thin or missing in F-11 and which were excluded.

## Test cases
- TC-B-15-1 (AC1, unit) The page of the day worked out by hand for B-04: every line with its time, price and reason, the result after charges.
- TC-B-15-2 (AC2, unit) The sources; a day from TrueData alone says that a stop may have been missed; a thin day says so.
- TC-B-15-3 (AC3, unit) The file has the lines of the page, and its charges add up to the page's.
- TC-B-15-4 (e2e) At 320, 390 and 1440 px, light and dark: nothing is cut off, every target is 44 px high, the same day can be asked again.

## Changed when built (29 Dec 2026)
- First for one day at a time, `/backtest`, with the default settings: it needs no stored run. The list of a run's days and AC4's header
  come with the runs (B-14, B-18).
- Days priced from TrueData alone are marked: its highs reach less far than Zerodha's in about two of three minutes (functional-reviewer).
- The list of a run's days, and AC4's count of complete, thin and missing days, are on the run's page since B-18 (30 Dec 2026).
