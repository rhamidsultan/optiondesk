---
key: L-01
title: "A scriptable fake Zerodha that every straddle order test runs against"
type: story
epic: Broker
release: v1.0
risk: r3
size: M
requirements: [LIVE-02, NFR-04]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-17, P-29, S0-04]
---
## Story
As the developer, I want a fake broker with the same interface as Zerodha that can be scripted to refuse, time out, partly fill, rate-limit, disconnect and gap, so that every straddle failure path is tested before real money.

## Acceptance criteria
- AC1 Given the fake, When a test scripts any of: refusal, circuit refusal, timeout with the order placed, timeout with it not placed, partial fill, HTTP 429, disconnect, token expiry, "order not found", an order book lagging N s, an empty positions answer, the per-order modification limit, Then the order service receives exactly that error or state.
- AC2 Given stop-limit orders, When the scripted price crosses the trigger, Then the fake triggers them and fills only within the limit.
- AC3 Given the contract suite, When CI runs, Then it passes against the fake; the real adapter is exercised only by L-26.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: contract, failure-path.
