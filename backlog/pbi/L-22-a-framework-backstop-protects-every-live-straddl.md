---
key: L-22
title: "A framework backstop protects every live straddle leg even if its spec is wrong"
type: story
epic: Risk
release: v1.0
risk: r3
size: S
requirements: [RISK-06, RISK-13]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-08, L-09, B-12]
---
## Story
As the straddle trader, I want a framework backstop stop for each leg at a set premium multiple, outside the strategy's control, so that a misconfigured spec still has a broker-side limit.

## Acceptance criteria
- AC1 Given a live leg, When its strategy stop is missing or wider than `settings.backstop_multiple` × sold price, Then the broker stop is placed at the backstop level instead.
- AC2 Given an app-held rule (the day stop in rupees), When the app is down, Then the worst case shown on the card uses the broker stops alone ("if the app is down: ₹X").

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, failure-path.
