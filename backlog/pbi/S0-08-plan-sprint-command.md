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
review: round 1 fixes applied (6); Ready on owner instruction 2 Dec
depends: [S0-07]
---
## Story
As the product owner, I want Sunday's sprint proposed from the board for me,
so that planning takes me 20 minutes of choosing, not building the list.

## Acceptance criteria
- AC1 Given open issues labelled `status:ready`, When `/plan-sprint` runs, Then it proposes a one-sentence goal and a list (issue, title, size, risk) whose sizes add up to at most 5 evenings (S = 1, M = 3), each dependency listed before its dependants.
- AC2 Given an r3 issue in the proposal, When the order is set, Then it is scheduled within the first 2 evenings (Sun–Mon).
- AC3 Given the owner has not confirmed, When the command ends, Then no issue's labels, milestone or state have changed and no issue has been opened.
- AC4 Given the owner confirms, When the command applies it, Then exactly the confirmed issues get label `sprint:N` (N = highest existing `sprint:` label + 1, label created if missing) and one issue titled "Sprint N" is opened.
- AC5 Given `sprint:N` already exists on any issue, When the owner confirms, Then the command stops and changes nothing.

## Notes
GitHub Projects and its iteration field need GraphQL, which Claude sessions cannot use; the board is the `status:` labels, milestones and `sprint:N` labels, all through REST.

## Test cases
- TC-S0-08-1 (AC1, manual) 4 S + 2 M `status:ready` issues, one M depending on one S: total ≤ 5 and the S is listed before the M.
- TC-S0-08-2 (AC2, manual) One r3 M issue: scheduled Sun or Mon.
- TC-S0-08-3 (AC3, manual) Decline: labels, milestones and issue count unchanged.
- TC-S0-08-4 (AC4, manual) Confirm 3 issues: exactly those 3 carry `sprint:N`; one "Sprint N" issue exists.
- TC-S0-08-5 (AC5, manual) Run again after confirming: stops, no change.
