---
key: L-28
title: "A live straddle starts at one lot, grows only after review, and drops back to paper on its kill criteria"
type: story
epic: Promotion
release: v1.0
risk: r3
size: M
requirements: [PROM-04, RISK-11, PROM-06, PROM-07]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-25, P-24]
---
## Story
As the straddle trader, I want each live session to start at the minimum size for its first 5 days, size raised only after a reviewed period, and automatic demotion to paper on its kill criteria, so that size follows evidence.

## Acceptance criteria
- AC1 Given a new live session, When it starts, Then lots are 1 for settings.min_size_days trading days (default 5) whatever the spec says.
- AC2 Given a request to raise lots, When it is made, Then it is refused unless a PROM-05 review at the current size is recorded as passed.
- AC3 Given a kill criterion breached, When it happens, Then the session exits safely, is disarmed and restarted in paper; the spec version is kept across stages.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit.
