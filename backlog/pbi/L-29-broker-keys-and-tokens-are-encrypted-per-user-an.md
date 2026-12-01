---
key: L-29
title: "Broker keys and tokens are encrypted per user and never leave the order service"
type: story
epic: Security
release: v0.4
risk: r3
size: M
requirements: [SEC-01, SEC-10]
nn: true
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-20, S0-04]
---
## Story
As the straddle trader, I want my Kite key, secret and daily token encrypted with my own key (wrapped by a managed master key), decrypted only inside the order service, never logged or shown again, so that a leaked backup leaks nothing.

## Acceptance criteria
- AC1 Given a key, secret or token, When stored, Then it is encrypted with a per-user data key, and the data key with the master key in the key service.
- AC2 Given any process other than the order service (which also serves the login callback), When it reads the row, Then it gets ciphertext only.
- AC3 Given the app, When I view broker settings after saving, Then the secret is never shown again.
- AC4 Given the key service unavailable, When a token is needed, Then the user counts as not logged in (no orders), broker stops are untouched, and a critical alert is sent.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
