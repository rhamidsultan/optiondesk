---
key: X-07d
title: "Opening-range breakout and futures trend templates"
type: story
epic: Strategies
release: v1.x
risk: r1
size: M
requirements: [STR-08, RISK-13]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-07a, F-09a, L-22]
---
## Story
As a researcher, I want opening-range breakout and futures trend templates with app-held stops backed by broker stops, so that directional ideas can be tested.

## Acceptance criteria
- AC1 Given each template, When it runs, Then futures bars come from the store and app-held index stops have a broker backstop level.
- AC2 Given a template without a stop and a max loss, When it is published, Then it is refused.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: golden.
