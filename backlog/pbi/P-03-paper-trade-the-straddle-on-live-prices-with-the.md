---
key: P-03
title: "Paper-trade the straddle on live prices with the backtest's own engine"
type: story
epic: Paper
release: v0.4
risk: r2
size: M
requirements: [PAP-01, PAP-03, STR-14]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-01, B-02, B-04, B-10, F-03]
---
## Story
As the straddle trader, I want paper sessions that run the backtest engine on live prices, several side by side, so that a paper day and a backtest of that day match trade by trade.

## Acceptance criteria
- AC1 Given a paper session for a spec version, When the market is open, Then the same strategy code and engine as B-10 run, fed by the live recording.
- AC2 Given several sessions (different straddle settings), When they run, Then each has its own state, P&L and log.
- AC3 Given a finished paper day, When the same spec is backtested on that day's recording, Then fills match within `settings.paper_tolerance` (time and price).
- AC4 Given a re-entry order pending and day_stop reached, When the limit hits, Then the pending re-entry is cancelled before the close and never fills.
- AC5 Given a leg closed manually in paper, When its price returns to the re-entry level, Then it does not re-enter; Resume before last_entry_time starts a fresh cycle.
- AC6 Given a version about to start in paper, When the start sheet opens, Then T-03's diff against the version running there is shown first.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e, replay.
