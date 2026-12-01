---
key: S0-04
title: Only the live environment can log in to the broker or send an order
type: story
epic: Delivery setup
release: sprint-0
risk: r3
size: M
requirements: [SEC-09]
reviewers: [order-execution-reviewer, security-reviewer]
review: fixed after round 2; owner to confirm
depends: [S0-01]
---
## Story
As the product owner, I want the code itself to refuse broker logins and orders outside the live environment,
so that dev, test or staging can never place a real order or sign the live server out of Zerodha.

## Acceptance criteria
- AC1 Given the environment is anything but `live`, When any code asks the broker gateway to place, modify or cancel an order or a GTT, Then it raises `NotLiveEnvironment` and the transport records zero calls.
- AC2 Given the environment is not `live`, When any code asks for a broker login or token exchange, Then it raises `NotLiveEnvironment` and the transport records zero calls.
- AC3 Given no environment file and no `OD_ENV`, or an unknown value, When the app starts, Then it runs as `dev` and logs "environment not set: running as dev".
- AC4 Given `/etc/optiondesk/env` says `OD_ENV=live`, When the file is not owned by root or is group- or world-writable, Then startup fails with "env file must be owned by root".
- AC5 Given the process `OD_ENV` is set and differs from `/etc/optiondesk/env`, or the process says `live` and the file is missing, When the app starts, Then it refuses to start with "environment mismatch". `live` comes only from the root-owned file.
- AC6 Given `src/`, When CI runs, Then a test fails if any module other than `optiondesk.broker.gateway` imports `kiteconnect` (statically, via `importlib` or `__import__`) or contains `api.kite.trade` or `kite.zerodha.com`.
- AC7 Given any environment, When `/version` or any page using the base template is served, Then it shows the environment name, and non-live pages carry a coloured "not live" bar.

## Out of scope
The broker adapter itself (v1.0). This PBI provides the single gateway and its guard.

## Test cases
- TC-S0-04-1 (AC1, failure-path) For dev, test, staging and an unknown value, each order and GTT method raises; fake transport has zero calls.
- TC-S0-04-2 (AC2, failure-path) Login and token exchange raise outside live; zero calls.
- TC-S0-04-3 (AC3, unit) Unset and `"prod"` (a typo) both give `dev` with the log line.
- TC-S0-04-4 (AC4, unit) Env file owned by the test user, or mode 0666, with `live` → startup fails.
- TC-S0-04-7 (AC5, unit) Process env `live`, no file → refuses to start; file `staging` + process env `live` → refuses.
- TC-S0-04-10 (AC5, failure-path) File `live` + process `staging` → refuses; file `live` + process unset → live.
- TC-S0-04-5 (AC6, unit) Import scan finds `kiteconnect` only in `broker/gateway.py`.
- TC-S0-04-8 (AC6, unit) A sample module using `importlib.import_module("kiteconnect")` or the string `api.kite.trade` is flagged.
- TC-S0-04-6 (AC7, e2e) `/version` shows `test`.
- TC-S0-04-9 (AC7, e2e) HTML at `/` in test has the "not live" bar.
