---
key: T-15
title: "Data page: is there enough data to backtest the straddle?"
type: story
epic: Data
release: v0.3
risk: r0
size: S
requirements: [DATA-13]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-08, F-11, B-21]
---
## Story
As the straddle researcher, I want a page with the coverage calendar, per-expiry folding, disk use, last import and last check, so that I know which days the straddle can be tested on.

## Acceptance criteria
- AC1 Given the coverage API, When the page opens, Then each trading day is coloured complete, thin or missing, with the reason on tap.
- AC2 Given expiries, When the page is folded by expiry, Then each NIFTY weekly shows its coverage for the ATM±10 strikes.
- AC3 Given the page, When it opens, Then disk use, last import time and last check time are shown.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e.
