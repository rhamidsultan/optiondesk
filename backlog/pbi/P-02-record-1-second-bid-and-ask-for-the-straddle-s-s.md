---
key: P-02
title: "Record 1-second bid and ask for the straddle's strikes, keep and archive them"
type: story
epic: Recording
release: v0.4
risk: r2
size: M
requirements: [DATA-16, DATA-02]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-01]
---
## Story
As the straddle researcher, I want last price, bid and ask recorded every second for the subscribed options, so that 1-second backtests and fill audits see the straddle's real spreads.

## Acceptance criteria
- AC1 Given the recorder, When a second passes, Then it stores last price, best bid, best ask and cumulative volume for each subscribed option, NIFTY and VIX.
- AC2 Given `settings.keep_1s_days` (default 5 trading days), When a day becomes older, Then it is archived (compressed, checksummed) and removed from the server only after the archive is verified.
- AC3 Given a late start (for example 09:30), When the day is saved, Then the first recorded second is written in the day's manifest.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
