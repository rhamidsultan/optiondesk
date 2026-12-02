---
key: L-05
title: "One order writer per account, rate-limited, protective orders first, sliced at freeze quantity"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-19, OMS-05, REG-03]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-04, F-02, F-06]
---
## Story
As the straddle trader, I want every order for my account (including manual taps) to pass one queue with one rate limiter, protective orders first, sliced above the freeze quantity, so that the straddle never breaks the order-rate rule or loses a stop in a queue.

## Acceptance criteria
- AC1 Given orders, When they are sent, Then no second holds more than `broker_limits.orders_per_s` minus headroom (default 8 of 10) for that account.
- AC2 Given a stop or a closing order queued behind an entry, When the queue drains, Then the stop or closing order goes first.
- AC3 Given a 429, When it arrives, Then protective and closing orders are retried with backoff until sent; an entry older than settings.entry_max_age_s is dropped and re-decided.
- AC4 Given a leg above the freeze quantity, When it is sent, Then it is sliced into orders at or below the freeze quantity for that expiry.
- AC5 Given each order, When it is sent, Then it carries the algo identifier the broker requires (if any) from the dated table.
- AC6 Given one session chasing an order, When another session's stop or exit is due, Then it is sent within 1 s.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, failure-path.
