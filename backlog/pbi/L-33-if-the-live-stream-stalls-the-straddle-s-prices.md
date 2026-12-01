---
key: L-33
title: "If the live stream stalls, the straddle's prices come from REST polling"
type: story
epic: Data
release: v1.0
risk: r3
size: M
requirements: [DATA-19]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-02]
---
## Story
As the straddle trader, I want quotes polled over REST for my held legs when the stream stalls, so that day-limit checks, trail-to-cost and square-off keep working.

## Acceptance criteria
- AC1 Given no tick on any held leg (or on NIFTY before F-03's index-frozen time) for settings.stall_s in market hours, When detected, Then new entries pause, a banner shows, and held legs are polled at 1 request a second (many per call).
- AC2 Given 30 s stalled, When it continues, Then a warning alert escalates; broker stops remain the cap.
- AC3 Given the stream returns, When ticks resume, Then polling stops and entries resume.
- AC4 Given REST also fails, When polling errors, Then entries stay paused and a critical alert says broker stops are the only cap.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
