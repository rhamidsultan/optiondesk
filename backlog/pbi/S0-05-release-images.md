---
key: S0-05
title: One image per version, built once and promoted unchanged
type: chore
epic: Delivery setup
release: sprint-0
risk: r1
size: S
requirements: []
reviewers: [security-reviewer]
review: READY (round 2)
depends: [S0-02]
---
## Story
As the product owner, I want each version built once into an image that test, staging and live all run,
so that what I accept on staging is exactly what goes live.

## Acceptance criteria
- AC1 Given a tag `v0.1.0-rc.1` on `main`, When the release workflow runs, Then it pushes `ghcr.io/rhamidsultan/optiondesk:0.1.0-rc.1` and `:sha-<commit>`.
- AC2 Given an accepted candidate, When the final tag `v0.1.0` is pushed on the same commit, Then the workflow adds the tag `0.1.0` to the existing image without rebuilding (same digest).
- AC3 Given a tag on a commit that is not on `main`, When the workflow runs, Then it fails and pushes nothing.
- AC4 Given an image, When it starts, Then `/version` reports the version and commit it was built from.
- AC5 Given a tag on a `main` commit whose `ci` check is not `success`, When the release workflow runs, Then it fails and pushes nothing.

## Test cases
- TC-S0-05-3 (AC1, CI) Both tags exist in ghcr after an rc tag.
- TC-S0-05-1 (AC2, CI) The final-tag job compares digests of rc and final and fails if they differ.
- TC-S0-05-2 (AC3, CI) `git merge-base --is-ancestor <commit> origin/main` fails → exit 1, nothing pushed.
- TC-S0-05-4 (AC4, e2e) `/version` in the image equals the tag and commit.
- TC-S0-05-5 (AC5, CI) A tag on a commit with a red `ci` check exits 1.
