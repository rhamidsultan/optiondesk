---
key: X-19
title: "Engine support for legs on more than one expiry"
type: story
epic: Engine
release: v1.x
risk: r1
size: M
requirements: [STR-01]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04, F-04]
---
## Story
As a researcher, I want the engine to hold legs on different expiries at once, so that calendar spreads can be backtested.

## Acceptance criteria
- AC1 Given legs on two expiries, When one expires, Then it settles by its own expiry rule and the other stays open.
- AC2 Given a two-expiry position, When margin is estimated, Then each leg's expiry is used.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit, golden.
