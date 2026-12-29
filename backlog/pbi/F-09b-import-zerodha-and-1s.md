---
key: F-09b
title: Import Zerodha minutes and the Algo Lab 1-second archive as 1-minute bars
type: story
epic: Data
release: v0.1
risk: r1
size: S
requirements: [DATA-01, DATA-03, DATA-06]
reviewers: [data-reviewer, backtest-auditor]
review: READY (round 2)
depends: [F-09a]
---
## Story
As a researcher, I want recent Zerodha minutes and the 1-second recordings in the store,
so that Oct–Nov 2026, after the TrueData trial ended, is covered too.

## Acceptance criteria
- AC1 Given Zerodha 1-minute files, When imported, Then bars are stored with `source=zerodha`.
- AC2 Given 1-second recordings from 2026-10-27 on, When imported, Then they are aggregated into 1-minute bars labelled by start: open = first, high = max, low = min, close = last, volume = sum of per-second volume differences, OI = last; a minute with no 1-second rows is not created; `source=from_1s`.
- AC3 Given a file already imported, When the import runs again, Then nothing changes.
- AC4 Given 20 samples per source chosen with seed 42, When compared with the raw files (or their aggregation), Then all match.
- AC5 Given the import ends, When F-10's check runs, Then its report is saved with the import log.

## Test cases
- TC-F-09b-1 (AC1, unit) Zerodha fixture stored with its source.
- TC-F-09b-2 (AC2, unit) A 60-row 1-second fixture gives the expected OHLC, volume and OI; a fixture with a silent minute creates no bar for it.
- TC-F-09b-3 (AC3, unit) Re-import writes nothing.
- TC-F-09b-4 (AC4, unit) Seeded samples match.
- TC-F-09b-5 (AC5, unit) DQ report saved.

## Changed when built (29 Dec 2026)
- A minute is made only where the recording has a second in each ten seconds of that minute (measured on NIFTY's own file); the
  others are left out, because half a minute looks like a quiet one.
- The day's high at the exchange raises the high of the minute in which it changed: a trade between two seconds is not lost.
- After a hole the volume of the first minute is empty, because it would hold everything that was traded in the hole.
