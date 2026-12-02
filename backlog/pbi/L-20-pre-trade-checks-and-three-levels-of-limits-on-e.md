---
key: L-20
title: "Pre-trade checks and three levels of limits on every straddle order"
type: story
epic: Risk
release: v1.0
risk: r3
size: M
requirements: [RISK-01, RISK-03, RISK-05]
nn: true
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-05, B-12, L-35, T-05]
---
## Story
As the straddle trader, I want every opening order checked against session, account and platform limits, margin, price band, listing, market hours, data freshness, arming and login, so that only orders I'd allow reach the broker.

## Acceptance criteria
- AC1 Given an opening order, When it is checked, Then it is refused if any of: lots above max per order or position, orders today above max, margin (broker basket margin) short, price outside band, contract not listed, market closed, data stale, session not armed, user not logged in.
- AC2 Given limits at session, account and platform level, When they differ, Then the strictest is applied.
- AC3 Given a closing or protective order, When it is checked, Then only the rate limit applies, but a closing quantity above the broker-held quantity is refused.
- AC4 Given a check that cannot be evaluated (margin call timeout, no quote), When an opening order is checked, Then it is refused.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, failure-path.
