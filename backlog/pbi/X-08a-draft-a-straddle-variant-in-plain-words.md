---
key: X-08a
title: "Draft a straddle variant in plain words"
type: story
epic: Strategies
release: v1.x
risk: r1
size: M
requirements: [STR-11]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-03, T-01]
---
## Story
As a researcher, I want to describe a setup and get a proposed spec shown as editable settings, so that ideas reach a backtest faster.

## Acceptance criteria
- AC1 Given a description, When Claude proposes a spec, Then it is shown as editable settings and never saved without my review.
- AC2 Given the proposed spec, When it is shown, Then it passes STR-04 validation or lists each error.
- AC3 Given the request sent to Claude, When it is built, Then it holds no keys, tokens, client ID or P&L.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
