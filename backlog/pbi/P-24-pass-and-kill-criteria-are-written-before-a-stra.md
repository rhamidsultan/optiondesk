---
key: P-24
title: "Pass and kill criteria are written before a straddle paper session starts"
type: story
epic: Promotion
release: v0.4
risk: r2
size: S
requirements: [PROM-01, PROM-03]
nn: true
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03]
---
## Story
As the straddle trader, I want the pass criteria (cycles, weeks, net result, stop slippage) and kill criteria (loss, slippage) fixed before paper starts, and any override reasoned, so that a lucky week can't talk me into live.

## Acceptance criteria
- AC1 Given a new paper session, When it is started, Then pass and kill criteria are required and shown on the session card.
- AC2 Given an override of the paper gate, When it is saved, Then a written reason is required and stored in the session and the audit log, for L-25's gate (the override control ships with L-25).
- AC3 Given criteria already set, When the session is running, Then they cannot be edited, only the session stopped and a new one started.
- AC4 Given a running session, When a kill criterion is breached at the close, Then the session is stopped and a warning alert names the criterion.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
