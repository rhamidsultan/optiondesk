---
key: P-08
title: "Shadow mode prices the straddle's live orders without sending them"
type: story
epic: Paper
release: v1.0
risk: r2
size: M
requirements: [PAP-09]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03, L-04, L-06, L-08, L-10]
---
## Story
As the straddle trader, I want a paper session to also work out the orders it would send live (limit prices, chase steps, stop orders, trail modifications), so that the order logic is tested before real money.

## Acceptance criteria
- AC1 Given shadow mode, When the straddle enters, stops, trails, re-enters or closes, Then the order intents are logged with prices and steps exactly as the live order service would build them.
- AC2 Given shadow mode with OD_ENV=live, When it runs a full fixture day, Then the session holds no order-capable client (SEC-09 import test) and a fake transport records zero order calls.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, replay.
