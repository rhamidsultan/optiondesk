---
key: T-05
title: "One risk calculator prices the straddle's worst case at the stop limit everywhere"
type: story
epic: Risk
release: v0.3
risk: r1
size: M
requirements: [RISK-12, RISK-14]
reviewers: [backtest-auditor, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, F-02, F-05, B-13]
---
## Story
As the straddle trader, I want one calculator to price the straddle's worst case (both legs stopped at their stop limit, plus charges) for the editor, the checks and every screen, so that the numbers I accept are the numbers that are enforced.

## Acceptance criteria
- AC1 Given lots, sold prices and stop settings, When the worst case per cycle is computed, Then it is every stop the spec allows (the first entry plus the re-entries per leg) lost at its stop limit, lots × F-02 lot size for that expiry, plus F-05 charges, labelled "more if it doesn't fill".
- AC2 Given the editor and the session card, When they show a worst case, Then both call risk.worst_case() (one test asserts identical results); L-20 and L-27 call it too.

## Out of scope
Risk acceptance against the user's risk per trade moves to L-27, where the v1.0 risk profile (L-35) exists.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
