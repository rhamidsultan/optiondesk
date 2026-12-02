---
key: L-32
title: "Orders view: the broker's order book and positions, tagged by straddle session"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-26]
reviewers: [order-execution-reviewer, ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-15]
---
## Story
As the straddle trader, I want Zerodha's orders, trades and positions for my account, each tagged with the session that owns it, with orphans highlighted, so that I see exactly what the broker sees.

## Acceptance criteria
- AC1 Given the orders view, When it opens, Then it lists broker orders, trades and positions refreshed live, each with its owning session or "unknown".
- AC2 Given an orphan or unknown order, When shown, Then it is highlighted; "cancel" is offered only when two positions reads show the contract flat, otherwise only "adopt" (L-15), behind a slide.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: e2e.
