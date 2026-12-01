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
Written by test-designer when release v0.1 is refined. Expected levels: unit.
