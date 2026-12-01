---
key: X-14
title: "Guided broker connection with a status light per user"
type: story
epic: Users
release: v1.x
risk: r2
size: M
requirements: [USR-07]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-03, L-29, P-15, P-16]
---
## Story
As a new user, I want a checklist to create my Kite Connect app, register the static IP and do the daily login, with a status light, so that I can connect without help.

## Acceptance criteria
- AC1 Given the checklist, When each step is checked, Then ticks come from L-03 and P-16 checks: API key accepted, server outbound IP equals the IP the user says they registered, token valid today.
- AC2 Given the status light, When any check fails, Then it is amber or red with the step to fix.
- AC3 Given OD_ENV not live, When the checklist opens, Then broker checks show "live only" and no broker call is made.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: e2e.
