---
key: F-16
title: "Event calendar the straddle's day filter reads"
type: story
epic: Market rules
release: v0.1
risk: r1
size: S
requirements: [MKT-08]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-01]
---
## Story
As the straddle researcher, I want scheduled events (RBI policy, Budget, elections, major data, index rebalances) in a dated table, so that the straddle can skip event days and results can show event days apart.

## Acceptance criteria
- AC1 Given reference/scheduled_events.csv (date, exchange, kind, title, source; separate from F-10's market_events.csv), When events.on(d) is called, Then it returns that day's events.
- AC2 Given an event row without a source, When the tables load, Then loading fails.
- AC3 Given a date after the table's declared events_complete_until, When events.on(d) is called, Then it raises "event calendar not covered" and the day filter skips the day with that reason.

## Test cases
- TC-F-16-1 (AC1, unit) The events of a day; six RBI decisions and one Budget a year, all on trading days; the meeting that was moved.
- TC-F-16-2 (AC2, unit) A row without a source, of another kind, without a title or outside the table's time stops the table.
- TC-F-16-3 (AC3, unit) A day before or after the table's time raises, so the day filter can say so.

## Changed when built (29 Dec 2026)
- The table is `src/optiondesk/reference_data/events/scheduled.csv`; `known.csv` beside it says from when to when it is complete: 1 Oct
  2024 to 31 Jan 2027. The day of the 2027 Budget is not announced yet.
- It has the kinds Algo Lab's filter uses: RBI policy decisions, Union Budgets, results of general elections (none in this time). Major
  data and index rebalances are left out: no strategy setting asks for them (Claude, to confirm).
