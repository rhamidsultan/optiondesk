---
key: L-27
title: "Arming a live straddle shows everything at stake and needs a fresh passkey"
type: story
epic: Promotion
release: v1.0
risk: r3
size: M
requirements: [PROM-09, UX-17, RISK-14]
reviewers: [order-execution-reviewer, ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-35, B-19, T-05]
---
## Story
As the straddle trader, I want the arming sheet to show my masked broker client ID, lots, margin, worst case at the stop limit and the day limit, and to need a typed LIVE, a slide and a passkey within 12 hours, so that I arm with my eyes open.

## Acceptance criteria
- AC1 Given the arming sheet, When it opens, Then it shows the masked client ID, lots, margin, worst case at the stop limit and the day limit, and arming needs a typed LIVE and a slide.
- AC2 Given no passkey confirmation in the last 12 hours, When I arm or resume, Then a passkey is asked for.
- AC3 Given the kill switch, When used, Then no passkey is asked.
- AC4 Given one lot's worst case (T-05) above the user's risk per trade (L-35), When I arm, Then I must accept the exact rupee amount, stored with the spec version.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: e2e.
