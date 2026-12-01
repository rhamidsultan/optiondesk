---
key: X-02
title: "Straddle-to-strangle offset as a setting"
type: story
epic: Straddle variants
release: v1.x
risk: r1
size: S
requirements: [STR-01]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-10, F-02, F-07]
---
## Story
As the straddle trader, I want an offset that sells the call above ATM and the put below it, so that I can test a strangle with the same re-entry rules.

## Acceptance criteria
- AC1 Given offset 0 and B-10's golden spec, When it runs, Then every fill and the net P&L equal B-10's to the paisa.
- AC2 Given offset N strike steps (step from F-02's dated row), When strikes are picked, Then call = ATM + N steps and put = ATM − N steps, both taken from the day's instrument master.
- AC3 Given either strike not listed that day, When entry is due, Then there is no entry and "strike not listed" is recorded.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit, golden.
