---
key: P-01
title: "Record the NIFTY options the straddle may sell, all market day"
type: story
epic: Recording
release: v0.4
risk: r2
size: M
requirements: [DATA-04]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-29, F-03, F-07, F-12]
---
## Story
As the straddle researcher, I want the live stream recorded every market day for NIFTY, VIX and the option strikes the straddle could sell, so that today's paper day is tomorrow's backtest data.

## Acceptance criteria
- AC1 Given a trading day in the live environment, When the recorder runs, Then it records 1-minute bars for NIFTY, India VIX and ATM±30 strikes of the two nearest expiries from F-03's session open to each contract's own close for that date (`calendar.contract_close`).
- AC2 Given the ATM moves during the day, When it crosses a strike, Then the subscription widens so ATM±30 is always covered.
- AC3 Given a gap in the recording, When the close comes, Then F-12's gap repair is triggered for it.
- AC4 Given any environment except live, When the recorder runs, Then it replays the latest recorded day from the store instead of the broker (zero gateway calls).

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit, e2e.
