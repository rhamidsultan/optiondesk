---
key: X-18
title: "Confirm regulatory status, write terms, scan dependencies before outside users"
type: spike
epic: Regulation
release: v1.x
risk: r1
size: S
requirements: [REG-04, REG-07, SEC-06]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-20]
---
## Story
As the operator, I want the empanelment question answered, terms written and dependency scanning on before anyone outside the family runs the straddle, so that the platform stays legal and safe.

## Acceptance criteria
- AC1 Given the spike, When it ends, Then a written answer on whether offering the straddle to others needs exchange empanelment is in DECISIONS, citing the SEBI retail-algo circular and the NSE/BSE implementation standards by number and date, and saying whether family members count as outside users.
- AC2 Given the terms, When published, Then they say the platform is a tool, not advice, and results show charges, period and paper/live status.
- AC3 Given CI, When it runs, Then dependency and vulnerability scanning blocks on high findings.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: manual, unit.
