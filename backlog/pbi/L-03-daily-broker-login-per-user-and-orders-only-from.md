---
key: L-03
title: "Daily broker login per user, and orders only from the registered static IP"
type: story
epic: Broker
release: v1.0
risk: r3
size: M
requirements: [LIVE-01, LIVE-03, REG-01, REG-02]
nn: true
reviewers: [order-execution-reviewer, security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-02, L-29, P-16]
---
## Story
As the straddle trader, I want to log in to Zerodha once each trading day on its own page, and the server to trade only from its registered static IP, so that my straddle orders follow the broker's and the regulator's rules.

## Acceptance criteria
- AC1 Given the "Log in with Kite" button, When I complete Zerodha's own login, Then the token is stored encrypted (L-29) and valid until the broker's expiry; no long-lived refresh is used.
- AC2 Given no valid token, When the straddle's entry time comes, Then the session shows "not logged in", makes no order, and a warning alert is sent.
- AC3 Given P-16 reports the outbound IP differs from the registered one, When live would arm or send, Then live is blocked for the day with a critical alert.
- AC4 Given OD_ENV is not live, When this action is asked for, Then it is refused with NotLiveEnvironment and the fake or transport records zero broker calls.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, e2e.
