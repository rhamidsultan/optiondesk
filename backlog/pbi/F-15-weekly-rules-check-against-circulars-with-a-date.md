---
key: F-15
title: "Weekly rules check against circulars, with a dated change log"
type: chore
epic: Market rules
release: v0.1
risk: r1
size: S
requirements: [MKT-10]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-01, F-02, F-03, F-04, F-05, F-06]
---
## Story
As the owner, I want a weekly reminder and checklist to confirm the rules the straddle depends on (lot size, expiry day, holidays, charges, session times) still match exchange and broker circulars, so that a rule change never silently mis-sizes or mis-times the straddle.

## Acceptance criteria
- AC1 Given Saturday, When the weekly job runs, Then it opens a GitHub issue "Rules check <date>" listing lot size, strike step, freeze quantity, expiry weekday, holidays, session and auction times, charges, broker auto square-off time and order limits, each with its value, source and valid_from.
- AC2 Given a PR that changes a file under reference/, When CI runs, Then it fails unless reference/CHANGELOG.md gains a dated line naming the rule, old value, new value and source.
- AC3 Given a rules check issue is still open after 7 days, When the next check runs, Then the new issue links the old one and is labelled `overdue`.

## Test cases
Written by test-designer when release v0.1 is refined. Expected levels: unit, manual.
