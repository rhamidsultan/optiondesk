---
key: L-26
title: "One-lot broker order test proves the straddle's order path on my account"
type: story
epic: Promotion
release: v1.0
risk: r3
size: M
requirements: [PROM-02]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-03, L-10, L-13b]
---
## Story
As the straddle trader, I want a guided one-lot test on a far-OTM NIFTY option that places, stops, modifies (trail to cost), converts a stop into an exit and cancels, so that every live order step is proven on my own account.

## Acceptance criteria
- AC1 Given the test, When I run it with the owner present, Then it sells 1 lot far OTM, places its stop, modifies it, turns it into an exit and confirms flat, recording each broker reply.
- AC2 Given any step fails or its answer is lost, When that happens, Then it is resolved by tag and the leg closed through L-13b (alert with Kite steps if it cannot be); the user's live gate stays closed.
- AC3 Given OD_ENV is not live, When this action is asked for, Then it is refused with NotLiveEnvironment and the fake or transport records zero broker calls.
- AC4 Given the stop-to-exit type change is refused, When the test runs, Then the cancel-then-exit path is run and recorded.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: live-smoke.
