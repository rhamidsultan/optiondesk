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
Written by test-designer when release v0.4 is refined. Expected levels: unit, replay.
