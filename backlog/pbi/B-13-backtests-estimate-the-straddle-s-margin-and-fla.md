---
key: B-13
title: "Backtests estimate the straddle's margin and flag days it could not be funded"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-06, BT-11]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10]
---
## Story
As the straddle trader, I want peak and average margin and return on margin estimated per day, so that I know what capital the straddle really needs.

## Acceptance criteria
- AC1 Given each entry and re-entry, When margin is estimated, Then it uses reference/margin.csv (date, index, span_pct, exposure_pct, source; created here, loaded through F-01).
- AC2 Given `capital` in the run, When estimated margin exceeds it, Then the entry is marked "unfunded" and counted; with `skip_unfunded` on, it is not taken.
- AC3 Given a finished run, When margin is computed, Then peak, average and return on margin are stored on the run record for B-14 to show.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit.
