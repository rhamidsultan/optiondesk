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

## Notes
Days priced from TrueData alone are marked: its highs reach less far than Zerodha's in about two of three minutes, so a stop can be
missed (functional-reviewer, 29 Dec 2026; measured on the days both have).

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit.
