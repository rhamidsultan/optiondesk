---
key: X-03
title: "Hedged straddle (iron fly) live, wings bought first and sold last"
type: story
epic: Straddle variants
release: v1.x
risk: r3
size: M
requirements: [OMS-03, OMS-04, OMS-06, MKT-06]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-02, X-20, L-01, L-05, L-06, L-07, L-08, L-13a, L-15]
---
## Story
As the straddle trader, I want optional wings bought before the shorts and sold after them in live trading, so that a gap day's loss is capped.

## Acceptance criteria
- AC1 Given wings on, When the straddle enters, Then both wings fill before any short is sent; a wing refusal stops the entry before shorts.
- AC2 Given an exit or a stopped short, When wings are closed, Then a wing is sold only when no short it protects is open or pending.
- AC3 Given a wing order that times out or partly fills, When the entry window ends, Then it is looked up by tag, any filled wing is sold back, no short is sent, and a critical alert fires.
- AC4 Given both wings filled and a short refused, When it happens, Then L-07's one-sided rule applies, and wings are sold only once no short is open or pending.
- AC5 Given a restart after the wings fill, When it resumes, Then L-15 reconciles before any short is sent.
- AC6 Given a quote older than the stale limit, or OD_ENV not live, When entry is due, Then no order is sent.

## Out of scope
Backtesting wings is X-20.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: failure-path.
