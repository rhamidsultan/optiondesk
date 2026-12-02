---
key: L-19
title: "Kill switch: cancel everything, close every straddle leg, stop every session"
type: story
epic: Control
release: v1.0
risk: r3
size: M
requirements: [OMS-16]
nn: true
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-30, L-13b]
---
## Story
As the straddle trader, I want one kill switch that cancels all open orders, closes every leg and stops all sessions, even if the runner is unhealthy, so that I can always get flat.

## Acceptance criteria
- AC1 Given the kill switch, When I slide it, Then working entries are cancelled, each resting stop is converted into an exit (L-13a, L-13b), all sessions stop, and new entries are blocked for the day.
- AC2 Given the runner does not confirm within 10 s, When the app waits, Then it says so and offers the broker's call-and-trade number.
- AC3 Given a repeated tap, When the same command ID arrives twice, Then it runs once (idempotent).
- AC4 Given the kill switch, When fresh confirmation (PROM-09) has expired, Then it still works without it.
- AC5 Given the runner has no heartbeat, When the kill switch is used, Then a separate kill process acts directly on the user's tagged broker orders and positions.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path, e2e.
