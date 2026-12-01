---
key: L-30
title: "The app sends commands; only the order service talks to the broker"
type: story
epic: Security
release: v1.0
risk: r3
size: M
requirements: [SEC-02, SEC-09]
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-04]
---
## Story
As the straddle trader, I want the app to send commands that the order service checks (user, arming, limits), so that a web bug can't place an order.

## Acceptance criteria
- AC1 Given the API process, When it runs, Then it has no broker credentials and no gateway import (CI check).
- AC2 Given a command (exit, tighten, pause, kill), When it is received, Then the order service checks user, arming state and limits and acknowledges or refuses with a reason.
- AC3 Given a command older than settings.command_ttl_s, or a repeated command ID, When it arrives, Then it is refused, or run once.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: unit, e2e.
