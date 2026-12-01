---
key: L-34
title: "Restore the straddle server to a standby on the secondary IP, practised monthly"
type: story
epic: Security
release: v1.0
risk: r3
size: M
requirements: [SEC-11]
reviewers: [security-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-15]
---
## Story
As the owner, I want a documented restore to a standby server on the broker-registered secondary IP, practised monthly, so that a dead server doesn't strand a live straddle.

## Acceptance criteria
- AC1 Given the runbook, When the drill runs, Then the standby is restored from backup, reconciles with the broker (no orders), and reports its time to ready.
- AC2 Given the drill, When it ends, Then the standby is stopped and the result is recorded in STATUS.
- AC3 Given the primary heartbeat is alive, When the standby starts, Then it refuses to start the order writer; during the drill all sessions are disarmed and order calls are blocked.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: manual.
