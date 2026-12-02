---
key: B-19
title: "Sign in with a passkey to see straddle results"
type: story
epic: App
release: v0.2
risk: r2
size: M
requirements: [USR-02, SEC-03]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: []
---
## Story
As the straddle trader, I want to sign in with Face ID or Touch ID (passkey), so that my straddle results and settings are mine alone.

## Acceptance criteria
- AC1 Given a registered passkey, When I sign in, Then a session cookie (HttpOnly, Secure, SameSite=Strict) is set and expires after `settings.session_hours`.
- AC2 Given a new device, When I enrol it, Then I need a one-time email link that expires in 15 minutes.
- AC3 Given 10 failed sign-ins from one address in 5 minutes, When another arrives, Then it is refused for 15 minutes and logged.
- AC4 Given any request, When it is not HTTPS or its Origin is not the app's, Then it is refused.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, e2e.
