---
key: B-08
title: "Straddle legs sell at the bid and buy back at the ask, never at an impossible price"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-04, BT-05]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, F-08, F-09b]
---
## Story
As the straddle researcher, I want entries and exits filled at bid/ask (or a measured spread model) with volume checks, so that the straddle's premium is not overstated.

## Acceptance criteria
- AC1 Given recorded bid/ask, When a leg is sold or bought back, Then it fills at the bid or ask; otherwise at last price ∓ half the spread from reference/spread_model.csv (by strike distance and time of day, measured from recorded bid/ask, source dates stated; created here), and the run refuses to start if a needed bucket is missing.
- AC2 Given a buy-back below intrinsic value, When the fill is computed, Then it is raised to intrinsic.
- AC3 Given a fill larger than `settings.max_volume_share` (default 10%) of the minute's volume, When it happens, Then the trade is flagged; with `skip_thin` on, the entry is skipped and the reason logged.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, golden.
