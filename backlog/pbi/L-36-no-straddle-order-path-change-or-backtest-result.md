---
key: L-36
title: "No straddle order-path change or backtest result merges without an independent review"
type: chore
epic: Reviews
release: v1.0
risk: r3
size: S
requirements: [NFR-10, NFR-04]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-01]
---
## Story
As the owner, I want CI to require a recorded independent review for every r3 change and every published backtest, so that nobody, human or agent, grades their own work.

## Acceptance criteria
- AC1 Given a PR touching src/optiondesk/{broker,orders,risk,stops}, When CI runs, Then it treats the PR as r3 and fails unless a review record from the order-execution-reviewer names the PR's HEAD SHA with PASS.
- AC2 Given a published backtest, When it is shown, Then it shows the backtest-auditor's verdict for its spec and engine versions.
- AC3 Given the fake-broker suite, When CI runs, Then it fails if any failure path named in L-01 AC1 has no test.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit.
