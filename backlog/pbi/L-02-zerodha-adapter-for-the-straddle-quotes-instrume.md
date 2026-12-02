---
key: L-02
title: "Zerodha adapter for the straddle: quotes, instruments, orders, positions, margins"
type: story
epic: Broker
release: v1.0
risk: r3
size: M
requirements: [LIVE-02]
reviewers: [order-execution-reviewer, security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-01, P-29, F-06, F-07]
---
## Story
As the straddle trader, I want the Zerodha Kite Connect adapter behind the broker interface, so that the order service can trade the straddle on my account.

## Acceptance criteria
- AC1 Given the adapter, When called, Then it implements every F-17 broker method and maps Kite errors to the interface's error types (refusal, timeout/unknown outcome, rate limit, token expired, input invalid, broker down).
- AC2 Given an order, When it is sent, Then it carries the intent's unique tag, its length and charset read from the broker-limits table (F-06).
- AC3 Given Kite InputException, OrderException or a circuit message, When mapped, Then it is Refusal, never UnknownOutcome; ReadTimeout and ConnectionError map to UnknownOutcome; "Couldn't find that order_id" maps to NotFound.
- AC4 Given OD_ENV is not live, When this action is asked for, Then it is refused with NotLiveEnvironment and the fake or transport records zero broker calls.
- AC5 Given the Broker protocol from P-29, When the order side is added, Then it declares place, modify, cancel, order book, trades, positions and GTT calls with typed inputs, outputs and errors.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: contract.
