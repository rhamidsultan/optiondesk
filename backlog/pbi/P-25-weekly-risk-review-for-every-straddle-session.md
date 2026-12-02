---
key: P-25
title: "Weekly risk review for every straddle session"
type: story
epic: Promotion
release: v0.4
risk: r1
size: M
requirements: [PROM-05]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-10, P-24, F-16]
---
## Story
As the straddle trader, I want a weekly review of paper and live vs backtest, limits hit, slippage, exposure and next week's events, with a recommendation, so that I keep, cut, pause or promote on evidence.

## Acceptance criteria
- AC1 Given running sessions, When Saturday's P-10 report is built, Then a section gives each session cut (a kill criterion breached), pause (P-10 verdict "outside tolerance"), promote (all P-24 pass criteria met) or keep, each with its reasons.
- AC2 Given next week's events in F-16, When the review is built, Then they are listed against the sessions that would trade on them.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
