---
key: S0-03
title: A test environment is built for every pull request and thrown away after
type: chore
epic: Delivery setup
release: sprint-0
risk: r1
size: M
requirements: []
reviewers: [security-reviewer]
review: READY (round 2)
depends: [S0-02, S0-04, S0-05]
---
## Story
As the product owner, I want each pull request deployed into a throwaway copy of the product,
so that end-to-end tests run against the real stack before anything is merged.

## Acceptance criteria
- AC1 Given a PR, When CI runs, Then it builds the product image from the PR, starts it with Postgres using `deploy/compose.yaml` and `OD_ENV=test`, and waits until `/health` answers 200 (at most 120 s, else the check fails).
- AC2 Given the running test environment, When the end-to-end tests in `tests/e2e/` run against its address, Then a failing e2e test fails the check.
- AC3 Given the test environment, When `/version` is called, Then it returns the 40-character commit and `"env": "test"`.
- AC4 Given the run ends (pass or fail), When CI finishes, Then the containers and volumes are removed and the app logs are kept as an artifact.
- AC5 Given any PR job, When the test environment starts, Then no `KITE_*` variable exists in the job or the container, and the job fails if one does.

## Test cases
- TC-S0-03-1 (AC1, AC3, e2e) `tests/e2e/test_health.py`: `/health` 200; `/version` env `test`, 40-character commit.
- TC-S0-03-3 (AC2, CI self-test, once) A failing e2e test on a scratch branch turns the check red.
- TC-S0-03-2 (AC4, CI) The cleanup step runs with `if: always()`; logs artifact present after a failed run.
- TC-S0-03-4 (AC5, CI) `env | grep ^KITE_` is empty in the job and in the container.
