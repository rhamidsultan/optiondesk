---
key: P-28
title: "Research never slows the straddle's sessions"
type: story
epic: Platform
release: v0.4
risk: r2
size: S
requirements: [NFR-03]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-18, P-03]
---
## Story
As the straddle trader, I want backtests and sweeps unable to delay paper or live work, so that a sweep never makes a stop late.

## Acceptance criteria
- AC1 Given a sweep using every worker slot, When a paper session processes a bar, Then its decision latency stays within NFR-01's 1 s (measured in a load test).

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: e2e.
