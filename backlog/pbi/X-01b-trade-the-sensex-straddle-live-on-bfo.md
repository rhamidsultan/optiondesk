---
key: X-01b
title: "Trade the SENSEX straddle live on BFO"
type: story
epic: Straddle variants
release: v1.x
risk: r3
size: M
requirements: [MKT-09, LIVE-02]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-01a, L-01, L-02, L-25, L-26]
---
## Story
As the straddle trader, I want SENSEX orders sent to BFO through the NIFTY order path, so that SENSEX can go live after NIFTY.

## Acceptance criteria
- AC1 Given a SENSEX session, When it trades, Then legs and stops go to BFO, and the failure tests of L-06, L-07, L-08, L-12, L-13a and L-17 (refusal, timeout, partial fill, stale price, restart, non-live) pass on a BFO fake.
- AC2 Given no passed BFO one-lot test for the account, When a SENSEX session is armed, Then arming is refused.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: failure-path, live-smoke.
