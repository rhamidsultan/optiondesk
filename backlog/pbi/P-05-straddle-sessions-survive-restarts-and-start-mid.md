---
key: P-05
title: "Straddle sessions survive restarts and start mid-day by their own rules"
type: story
epic: Paper
release: v0.4
risk: r2
size: M
requirements: [PAP-04, PAP-05, NFR-02]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03, B-11]
---
## Story
As the straddle trader, I want sessions that resume after a restart or update without duplicate entries, and that follow the straddle's rules when started late, so that a restart never adds or loses a leg.

## Acceptance criteria
- AC1 Given a session with open legs and re-entries used, When the process restarts, Then it resumes with the same legs, stops, re-entry counts and day P&L, and makes no new entry.
- AC2 Given a session started at 10:05 with entry time 09:20, When it starts, Then it does not enter at once; it waits for the next day unless "start a fresh cycle now" is chosen before the last-entry time.
- AC3 Given the gap filter on a mid-day start, When it is checked, Then it uses today's open, not the start time's price.
- AC4 Given a restart lasting n seconds, When the session resumes, Then the recording for those seconds is replayed first, so stops and re-entries hit during the downtime are applied at their recorded prices.

## Test cases
- TC-P-05-1 (AC1, AC4, unit) A day with a restart every seven minutes is the day without one, trade by trade; minutes that were missed are
  made up for.
- TC-P-05-2 (AC2, unit) A session started at 10:05 sells nothing that day and says so; it begins on the next trading day.

- TC-P-05-3 (unit) An update of the app in the middle of the day: if it works the morning out differently, the day does not count and says why.
- TC-P-05-4 (AC4, unit) A price that comes a few minutes late is waited for as long as the entry waits; later the day stays without trades and
  its backtest says "other".

## Built with P-03 (30 Dec 2026)
- AC1, AC2 (but "start a fresh cycle now") and AC4. AC3 holds because the gap always uses the day's opening price (B-11).
