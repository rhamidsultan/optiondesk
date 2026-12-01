---
key: X-18b
title: "Independent security review before outside users are onboarded"
type: chore
epic: Regulation
release: v1.x
risk: r1
size: M
requirements: [SEC-06]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [X-18, X-17]
---
## Story
As the owner, I want an independent security review of the whole platform before any outside user, so that holding other people's broker access is safe.

## Acceptance criteria
- AC1 Given the review, When it ends, Then its report and the fixes for every high finding are recorded; onboarding outside users stays blocked until then.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: manual.
