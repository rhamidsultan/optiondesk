---
key: P-17
title: "Every straddle decision and order is logged, kept and free of secrets"
type: story
epic: Logs
release: v0.4
risk: r2
size: M
requirements: [MON-06, REG-06]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-03]
---
## Story
As the straddle trader, I want every decision, order intent, broker request and reply, fill and state change logged with time, session, spec version and reason, kept for the audit period, so that any straddle day can be rebuilt.

## Acceptance criteria
- AC1 Given any of those events, When it happens, Then a structured log line holds time, session, spec version, reason and payload.
- AC2 Given a payload with api_key, api_secret, access_token, request_token, enctoken, telegram_bot_token, totp or password, When it is logged, Then the value is replaced with *** , and a test asserts no configured secret value appears in any log line.
- AC3 Given logs, When they age, Then they are kept for `settings.log_retention_years` (default 5) in compressed archives, not rotated away.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: unit.
