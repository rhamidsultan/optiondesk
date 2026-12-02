---
key: X-11
title: "Analyser and option chain for planning a straddle by hand"
type: story
epic: Tools
release: v1.x
risk: r1
size: M
requirements: [UX-15, UX-16]
reviewers: [ui-reviewer, backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [T-05, P-07, X-09]
---
## Story
As the straddle trader, I want an analyser (payoff, Greeks, what-if on spot, IV and days, broker margin) and an option chain where tapping a strike adds a planned leg, so that I can study a straddle before it's a spec.

## Acceptance criteria
- AC1 Given planned or open legs, When the analyser opens, Then payoff at expiry and today, breakevens and stop levels come from T-05, and margin from the P-07 basket call with its time.
- AC2 Given the chain, When I tap a strike, Then it is added as a planned leg.
- AC3 Given planned legs, When shown, Then there is no order action anywhere on the screen.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: e2e.
