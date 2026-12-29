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
- TC-P-03-1 (AC1, unit) A day as far as it is known: at every minute the trades so far are the first ones of the whole day; the end is the
  backtest's day, also on wild random days. The runner is a process of its own.
- TC-P-03-2 (AC2, unit) Two sessions with other settings side by side.
- TC-P-03-3 (AC3, unit) After the day its backtest is compared trade by trade: the same, near (1 minute, ₹0.50), or other.
- TC-P-03-4 (unit) The pages of a session before, during and after its day; starting one.
- TC-P-03-5 (AC5, unit) What the owner closes is bought at the next minute's price and not sold again that day.
- TC-P-03-6 (e2e) From starting to stopping at 320, 390 and 1440 px, light and dark.

## Decided when built (30 Dec 2026)
- A session is not a program that remembers: its day is worked out again from the first minute each time a new minute is complete, from the
  stored prices, the settings and what the owner closed by hand, with the backtest's own engine. So paper fills are the backtest's (P-04),
  and a restart can neither lose nor repeat a trade (P-05).
- It is a minute behind: what happens in a minute is shown when the minute is over.
- Where the live prices come from is open (`docs/DECISIONS.md`); `paper.feed` only asks that they are in the store, minute by minute.
  `OD_REPLAY="2026-12-29 09:10 x60"` shows a stored day again, for tests and for trying the app; never on live.
- "The backtest makes the same trades" proves only that no price changed: both use the same stored minutes. The page says so, and it is
  asked again whenever prices are brought in (functional-reviewer, 30 Dec).
- AC4: a day limit wins over a re-entry in the same minute (B-10). AC5's Resume and AC6 (what changed against the running version) are open.
