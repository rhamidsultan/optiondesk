---
key: T-03
title: "Show what changed between two straddle versions in plain words"
type: story
epic: Straddle editor
release: v0.3
risk: r1
size: S
requirements: [STR-14]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-02]
---
## Story
As the straddle trader, I want the difference between two spec versions in plain words before a version goes to paper or live, so that I know exactly what I'm switching on.

## Acceptance criteria
- AC1 Given two versions, When the diff is shown, Then each changed setting reads "Leg stop: 30% → 25%", added and removed settings are listed, and unchanged ones are not shown.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit, e2e.
