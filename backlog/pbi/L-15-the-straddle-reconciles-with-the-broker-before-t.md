---
key: L-15
title: "The straddle reconciles with the broker before trading, after restarts and all day"
type: story
epic: Reconciliation
release: v1.0
risk: r3
size: M
requirements: [OMS-12, OMS-13]
nn: true
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-04, L-31]
---
## Story
As the straddle trader, I want my positions and orders compared with Zerodha's before the first order, after every restart, every 60 s and on every fill, so that the app never trades on a wrong picture.

## Acceptance criteria
- AC1 Given any of those moments, When reconciliation runs, Then broker net quantity per contract and product is compared with the sum of the user's live sessions, plus expected open stops.
- AC2 Given a mismatch, When it is found, Then new entries are blocked and a critical alert opens the incident page (L-31).
- AC3 Given a manual close of a held leg in Kite, When detected, Then it is booked as closed, its stop cancelled and no re-entry made that cycle; any other manual trade on a held contract stops the session unless the user adopts it.
- AC4 Given positions, When they are read, Then they are read twice and must agree; an empty answer never counts as flat; a broker unreadable for 2 minutes raises one alert, not a mismatch.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
