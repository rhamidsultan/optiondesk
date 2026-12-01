---
key: X-06
title: "Code strategies in a sandbox, for ideas beyond the straddle"
type: story
epic: Strategies
release: v1.x
risk: r1
size: M
requirements: [STR-06, STR-07, RISK-02, SEC-09]
reviewers: [security-reviewer, backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, B-05, B-12, S0-04]
---
## Story
As a researcher, I want to write a strategy in Python with a fixed context API in a sandbox, so that ideas the straddle's settings can't express can be tested safely.

## Acceptance criteria
- AC1 Given code, When it runs, Then it can use time, quotes, positions, orders, logging and state only; network, files and the broker are refused.
- AC2 Given the context, When it gives a price or open P&L, Then it is the price at the simulated moment.
- AC3 Given a code strategy, When it exceeds the CPU cap (default 10 s per simulated day) or memory cap (default 512 MB), Then it stops with "stopped: CPU cap" or "stopped: memory cap".
- AC4 Given code that changes limits or stops, or imports the broker client, When it is loaded, Then it is refused.

## Out of scope
Backtest and paper only; live code strategies need their own r3 PBI.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
