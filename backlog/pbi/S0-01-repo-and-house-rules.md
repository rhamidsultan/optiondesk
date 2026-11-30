---
key: S0-01
title: Repo skeleton, house rules and delivery docs
type: chore
epic: Delivery setup
release: sprint-0
risk: r0
size: S
requirements: []
reviewers: [owner]
review: READY (round 2)
depends: []
---
## Story
As the product owner, I want the repo to state its rules and the delivery process in one place,
so that every Claude session and every pull request follows the same flow.

## Acceptance criteria
- AC1 Given a new Claude session, When it opens the repo, Then `CLAUDE.md` tells it to work on a `pbi/<issue>-<slug>` branch, open one PR per PBI, and never push to `main`.
- AC2 Given the repo, When a reader opens `docs/DELIVERY.md`, Then it has the headings Life of a PBI, Definition of Ready, Definition of Done, Risk classes, Environments and gates.
- AC3 Given the six decisions of 30 Nov 2026 listed in Notes, When a reader opens `docs/DECISIONS.md`, Then each appears with the date 2026-11-30.
- AC4 Given `main` is protected (PR required, check `ci / checks` required, owner approval required, enforce for admins on), When anyone including the owner pushes to it directly, Then GitHub refuses.

## Notes
Decisions: backlog in GitHub Issues + Project; repo `optiondesk`, public; one-week sprints Sun–Sat; seed MUST/NN first; only the owner moves to Ready; Algo Lab fixes-only until the v1.0 live gate.

## Test cases
- TC-S0-01-1 (AC1, unit) CLAUDE.md contains the branch, PR and no-push rules.
- TC-S0-01-3 (AC2, unit) DELIVERY.md has the five headings.
- TC-S0-01-4 (AC3, unit) DECISIONS.md has the six entries dated 2026-11-30.
- TC-S0-01-2 (AC4, manual, owner) `git push origin main` from a clone is refused.
- TC-S0-01-5 (AC4, manual) `gh api repos/rhamidsultan/optiondesk/branches/main/protection` shows `enforce_admins.enabled=true`.
