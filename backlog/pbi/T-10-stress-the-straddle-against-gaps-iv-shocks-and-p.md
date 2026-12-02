---
key: T-10
title: "Stress the straddle against gaps, IV shocks and past event days"
type: story
epic: Research
release: v0.3
risk: r1
size: M
requirements: [BT-24]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [T-05, F-16, B-07]
---
## Story
As the straddle trader, I want to see the straddle's worst case for a sudden index move, an IV spike or crush, and a replay of a past event day, so that I know what a bad day costs.

## Acceptance criteria
- AC1 Given an open or planned straddle, When a ±2%, ±3% and ±5% index move is applied, Then each leg is repriced at the post-move model price (labelled as model, DATA-11); a leg whose new price is beyond its stop limit is lost at the new price, not at the limit.
- AC2 Given IV ± settings.stress_iv_points (defaults +8 / −5), When applied, Then both legs are repriced and the loss shown.
- AC3 Given a past event day from F-16, When it is replayed with the current settings, Then the day's result is shown.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
