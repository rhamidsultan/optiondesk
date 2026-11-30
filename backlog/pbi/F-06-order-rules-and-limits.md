---
key: F-06
title: Order-type rules and broker limits as reference data
type: story
epic: Market rules
release: v0.1
risk: r1
size: S
requirements: [MKT-07, MKT-12]
reviewers: [data-reviewer, order-execution-reviewer]
review: READY (round 2)
depends: [F-01]
---
## Story
As the order service (built in v1.0) and the data jobs, I want order-type rules and broker limits read from dated tables,
so that stops are always a type the broker accepts and no job exceeds a broker limit.

## Acceptance criteria
- AC1 Given index options on NFO or BFO, When `order_rules(ex, "OPT", on=d)` is called, Then SL-M is not allowed and SL (stop-limit) is.
- AC2 Given a date, When broker limits are asked for, Then they return modifications per order, maximum open GTTs, orders per second and history requests per second (`history_rps`), each with its source.
- AC3 Given a rule or limit is missing for the date, When it is asked for, Then `RuleMissing` is raised.

## Out of scope
The circuit-limit cap on stop triggers (second half of MKT-07) moves to the v1.0 order service.

## Test cases
- TC-F-06-1 (AC1, unit) NFO and BFO options: SL-M refused, SL allowed.
- TC-F-06-2 (AC2, unit) Each limit, including `history_rps`, has a value and a non-empty source.
- TC-F-06-3 (AC3, unit) A date before the first row raises.
