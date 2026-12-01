---
key: L-25
title: "A straddle earns live: audited backtest, paper passed, broker test passed"
type: story
epic: Promotion
release: v1.0
risk: r3
size: M
requirements: [PROM-02, PROM-08]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-26, L-36, P-24]
---
## Story
As the straddle trader, I want live unlocked only after an audited backtest, paper results inside the pre-set criteria (at least 20 paper cycles), the order-safety review for the deployed version and my broker order test, so that real money comes last.

## Acceptance criteria
- AC1 Given a spec version, When I try to arm it live, Then each gate is shown with its status and arming is refused until all pass (or a reasoned override, P-24).
- AC2 Given the static IP and margin checks, When they fail, Then arming is refused naming them.
- AC3 Given OD_ENV is not live, When this action is asked for, Then it is refused with NotLiveEnvironment and the fake or transport records zero broker calls.
- AC4 Given the minimum paper cycles, When the gate is checked, Then it is read from settings.paper_min_cycles (default 20, PROM-08).

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, e2e.
