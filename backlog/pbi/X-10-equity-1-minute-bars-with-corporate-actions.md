---
key: X-10
title: "Equity 1-minute bars with corporate actions"
type: story
epic: Data
release: v1.x
risk: r1
size: M
requirements: [DATA-05]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-01, F-08, F-10]
---
## Story
As a researcher, I want 1-minute bars for chosen stocks with corporate actions applied consistently, so that stock strategies can be backtested.

## Acceptance criteria
- AC1 Given a split or bonus of ratio r in the dated, sourced corporate-action table, When bars before its ex-date are read adjusted, Then prices are divided by r and volumes multiplied by r; raw bars stay unchanged.
- AC2 Given dividend adjustment on (default off, labelled), When applied, Then earlier prices are multiplied by (1 − dividend / previous close).
- AC3 Given an import, When it ends, Then F-10's check runs.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
