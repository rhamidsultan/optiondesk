---
key: X-07b
title: "Credit spread and butterfly templates"
type: story
epic: Strategies
release: v1.x
risk: r1
size: S
requirements: [STR-08]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-07a]
---
## Story
As a researcher, I want credit spread and butterfly templates with audited backtests, so that defined-risk setups are one tap away.

## Acceptance criteria
- AC1 Given each template, When it is opened, Then it loads with its audited backtest attached.
- AC2 Given a template without a stop and a max loss, When it is published, Then it is refused.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: golden.
