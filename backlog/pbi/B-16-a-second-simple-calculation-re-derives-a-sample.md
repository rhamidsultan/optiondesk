---
key: B-16
title: "A second, simple calculation re-derives a sample of straddle cycles"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-09, NFR-10]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10, B-15]
---
## Story
As the straddle researcher, I want an independent re-computation of a sample of cycles from raw prices, so that an engine bug shows up as a listed difference.

## Acceptance criteria
- AC1 Given a run, When the check runs, Then it re-derives 20 cycles chosen with a fixed seed using a separate, plain implementation of docs/STRATEGY.md.
- AC2 Given a difference above ₹1 in any leg's P&L, When the check ends, Then it lists the cycle, the leg and both values.
- AC3 Given a published result, When it is shown, Then it states the check's outcome ("20 of 20 re-derived").

## Test cases
Prices are drawn at random on the price step: jumps, still minutes, holes, minutes without a trade.
- TC-B-16-1 (AC1, unit) 60 wild days under ten different settings: both calculations make the same trades; the sample is the same
  every time.
- TC-B-16-2 (AC2, unit) A wrong price of ₹1 and a wrong strike are found, with the day, the leg and both results.

## Decided when built (29 Dec 2026)
- `optiondesk.backtest.recheck` walks one price step at a time. It finds the expiry among the stored files and the strike from the
  index, and compares expiry, strike, units, each leg and the net result. Lot, price step, hours and charges come from the same tables.
- AC3, showing the outcome beside a result, comes with the results page (B-14, B-15).
