---
key: X-07c
title: "Calendar spread template"
type: story
epic: Strategies
release: v1.x
risk: r1
size: M
requirements: [STR-08]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-07a, X-19]
---
## Story
As a researcher, I want a calendar spread template with an audited backtest, so that two-expiry setups can be studied.

## Acceptance criteria
- AC1 Given the template, When it runs, Then legs on two expiries are priced and settled by their own expiry rules.
- AC2 Given a template without a stop and a max loss, When it is published, Then it is refused.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: golden.
