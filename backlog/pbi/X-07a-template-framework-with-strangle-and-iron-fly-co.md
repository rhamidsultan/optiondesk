---
key: X-07a
title: "Template framework, with strangle and iron fly/condor templates"
type: story
epic: Strategies
release: v1.x
risk: r1
size: M
requirements: [STR-08, STR-05, STR-03]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-02, X-03, B-16]
---
## Story
As a researcher, I want templates as starting points, each with an audited backtest, starting with the straddle's neighbours (strangle, iron fly, iron condor), so that the platform grows past the straddle.

## Acceptance criteria
- AC1 Given a template, When it is opened, Then it loads into the editor with its audited backtest result attached.
- AC2 Given a template, When published, Then the backtest-auditor's verdict is recorded with it.
- AC3 Given a template without a stop and a max loss, When it is published, Then it is refused (STR-03).

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: golden.
