---
key: L-35
title: "Set my risk profile before any live straddle"
type: story
epic: Settings
release: v1.0
risk: r3
size: S
requirements: [USR-11]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-20]
---
## Story
As the straddle trader, I want to set capital, risk per trade, maximum day loss, maximum lots per order, maximum orders per day and my broker's emergency number, shown in rupees, so that the limits fit my account.

## Acceptance criteria
- AC1 Given capital ₹2,00,000, risk per trade 2% and day loss 4%, When I set them, Then the form shows ₹4,000 and ₹8,000.
- AC2 Given no risk profile, When I try to arm live, Then it is refused.
- AC3 Given a limit raised mid-day, When it is saved, Then it takes effect at the next trading day's open.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, e2e.
