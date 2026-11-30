---
key: S0-02
title: CI checks every pull request (secrets, lint, types, tests, traceability)
type: chore
epic: Delivery setup
release: sprint-0
risk: r1
size: M
requirements: []
reviewers: [security-reviewer]
review: READY (round 2)
depends: [S0-01]
---
## Story
As the product owner, I want every pull request checked automatically,
so that nothing reaches `main` that leaks a secret, breaks a test or loses track of a requirement.

## Acceptance criteria
- AC1 Given a PR that adds a file named `secrets.yaml`, `.env`, `token.json`, `*.pem` or `*.db`, or any line matching `tools/secret_patterns.txt` (at least `api_secret` / `access_token` followed by a 32-character alphanumeric value, and a PEM header), or a real `<ip>.sslip.io` address, When CI runs, Then the job fails and names the file and line without printing the value.
- AC2 Given a PR, When CI runs, Then `ruff`, `mypy` and `pytest` run, and any failure fails the check.
- AC3 Given tests marked `@pytest.mark.req("MKT-01")` and `@pytest.mark.tc("TC-F-01-1")` (pattern `^TC-[A-Z0-9]+-\d{2}[a-z]?-\d+$`), When CI runs, Then it publishes `traceability.md` (requirement → test cases → result) as an artifact.
- AC4 Given a test marked with a requirement ID not in `docs/requirements-ids.txt`, When CI runs, Then the job fails and names the ID.
- AC5 Given a PR title that does not end with `(#<n>)`, where n is the GitHub issue number of the PBI, When CI runs, Then the job fails with "PR title must name its PBI".

## Test cases
- TC-S0-02-1 (AC1, unit) `secrets.yaml`, `.env`, `token.json`, `*.pem`, `*.db` are refused.
- TC-S0-02-6 (AC1, unit) `access_token = "<32 chars>"` in `x.py` is flagged with file and line; the value is not printed.
- TC-S0-02-5 (AC2, CI self-test, once) A scratch PR with a ruff error, a mypy error and a failing test each turns the check red.
- TC-S0-02-2 (AC3, unit) Sample junit + markers give the expected table.
- TC-S0-02-3 (AC4, unit) An unknown ID makes `traceability.py --strict` exit 1.
- TC-S0-02-4 (AC5, unit) `"Add calendar"` exits 1; `"Add calendar (#12)"` exits 0.
