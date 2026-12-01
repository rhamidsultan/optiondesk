---
key: S0-06
title: Staging server runs the release candidate and can never trade
type: chore
epic: Delivery setup
release: sprint-0
risk: r3
size: M
requirements: [SEC-08]
reviewers: [order-execution-reviewer, security-reviewer]
review: READY (round 2)
depends: [S0-04, S0-05]
---
## Story
As the product owner, I want a staging server that runs each release candidate the way live will,
so that I review the sprint on a real server with no way of touching my broker account.

## Acceptance criteria
- AC1 Given a fresh Ubuntu 24.04 Lightsail server, When `deploy/provision.sh --env staging` runs, Then it installs Docker, writes a root-owned `/etc/optiondesk/env` with `OD_ENV=staging`, and refuses to finish if any `KITE_*` value is set in the shell environment or in `/etc/optiondesk/env`.
- AC2 Given a release candidate image, When `deploy/deploy.sh 0.1.0-rc.1` runs on staging, Then it pulls that exact image digest, starts it, and runs the smoke check (`/health` 200, `/version` shows `staging` and the version).
- AC3 Given the smoke check fails, When `deploy.sh` finishes, Then the previous version is running again (on the first deploy, no container is left running) and the script exits non-zero.
- AC4 Given staging, When an order or a broker login is attempted, Then it is refused by S0-04's guard (an e2e test run against staging).
- AC5 Given staging's static IP, When the owner checks the Kite developer profile, Then that IP is not whitelisted (manual check, recorded in `docs/STATUS.md`).
- AC6 Given staging, When any process opens a connection to `api.kite.trade` or `kite.zerodha.com`, Then the host firewall rejects it, checked by the smoke check.

## Test cases
- TC-S0-06-1 (AC1, CI) `provision.sh --env staging --dry-run` with `KITE_API_KEY=x` in the shell, or in the env file, exits 1.
- TC-S0-06-4 (AC2, CI) Deploy against a local registry pulls the exact digest.
- TC-S0-06-2 (AC3, CI) A fake image whose health fails restores the previous one; on a first deploy nothing is left running.
- TC-S0-06-5 (AC4, e2e on staging) Order and login calls give `NotLiveEnvironment`.
- TC-S0-06-3 (AC5, manual, owner) IP not in the whitelist.
- TC-S0-06-6 (AC6, smoke) `curl --max-time 5 https://api.kite.trade` fails on staging.
