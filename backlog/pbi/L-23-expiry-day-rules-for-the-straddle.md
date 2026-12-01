---
key: L-23
title: "Expiry-day rules for the straddle"
type: story
epic: Risk
release: v1.0
risk: r3
size: S
requirements: [RISK-08]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-14, F-04]
---
## Story
As the straddle trader, I want expiry-day behaviour set explicitly (trade, skip or exit earlier), so that the straddle is never caught by settlement or the closing auction.

## Acceptance criteria
- AC1 Given an expiry day, When `expiry_day` is "skip", Then no entry is made; when "exit_at", legs are exited at that time.
- AC2 Given the index-frozen time from F-03's dated session table, When exit_time is later on an expiry day, Then the spec is refused for live on expiry days.
- AC3 Given test data 2026-11-09 and 2026-11-23, When F-04 is asked, Then both are NIFTY expiry days (verify against the NSE 2026 holiday circular).

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit.
