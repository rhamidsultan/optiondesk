---
key: S0-08
title: /plan-sprint proposes a sprint the owner confirms
type: chore
epic: Delivery setup
release: sprint-0
risk: r0
size: S
requirements: []
reviewers: [owner]
review: new (not yet reviewed)
depends: [S0-07]
---
## Story
As the product owner, I want Sunday's sprint proposed from the board for me,
so that planning takes me 20 minutes of choosing, not building the list.

## Acceptance criteria
- AC1 Given Ready issues on the project board, When `/plan-sprint` runs, Then it proposes a one-sentence goal and Ready issues whose sizes add up to at most 5 evenings (S = 1, M = 3), dependencies before dependants.
- AC2 Given an r3 issue in the proposal, When the order is set, Then it is placed in the first half of the week.
- AC3 Given the owner has not confirmed, When the command ends, Then no issue's iteration field has changed.
- AC4 Given the owner confirms, When the command applies it, Then exactly the confirmed issues get the new sprint in the iteration field, and a "Sprint N" status issue is opened.

## Test cases
- TC-S0-08-1 (AC1, manual) Board with 4 S and 2 M Ready issues: the proposal totals at most 5 evenings and lists dependencies first.
- TC-S0-08-2 (AC2, manual) One r3 M issue appears first or second.
- TC-S0-08-3 (AC3, manual) Before confirming, the iteration field is unchanged on every issue.
- TC-S0-08-4 (AC4, manual) After confirming, only those issues carry the sprint; one status issue exists.
