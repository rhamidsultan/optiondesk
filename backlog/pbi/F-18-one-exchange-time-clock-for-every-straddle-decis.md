---
key: F-18
title: "One exchange-time clock for every straddle decision"
type: story
epic: Platform
release: v0.1
risk: r1
size: S
requirements: [NFR-06, DATA-07]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: []
---
## Story
As the developer, I want all logic to read time from one clock in exchange time, simulated in backtests and real in paper and live, so that 09:20 entry, 14:00 last entry and 15:15 exit mean the same thing everywhere.

## Acceptance criteria
- AC1 Given any module under src/, When CI runs, Then a check fails on datetime.now(, datetime.utcnow(, datetime.today(, time.time( or date.today( outside optiondesk.clock.
- AC2 Given a real clock and an NTP source more than settings.max_clock_offset_ms off, When clock.health() is called, Then it returns healthy=False with the offset (consumed by P-15 and P-16).
- AC3 Given a simulated clock, When a backtest runs, Then `clock.now()` returns the simulated exchange time with zone Asia/Kolkata.

## Test cases
Written by test-designer when release v0.1 is refined. Expected levels: unit.
