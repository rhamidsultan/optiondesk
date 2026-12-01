---
key: P-29
title: "Read-only Kite login and live stream so the straddle can be recorded and paper-traded"
type: story
epic: Broker
release: v0.4
risk: r3
size: M
requirements: [LIVE-02, LIVE-03, REG-02]
reviewers: [order-execution-reviewer, security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-17, S0-04, L-29]
---
## Story
As the straddle trader, I want a daily read-only Kite login and live stream for quotes, the instrument master and basket margin, so that recording and paper run on real prices while no order can be sent.

## Acceptance criteria
- AC1 Given OD_ENV=live, When I complete Kite login, Then the token is stored by L-29 and the stream is subscribed; the order methods stay unimplemented and raise NotImplemented.
- AC2 Given any other environment, When login or stream is requested, Then NotLiveEnvironment is raised and the transport records zero calls.
- AC3 Given a token error, a refusal or a timeout over settings.broker_timeout_s, When it happens, Then it is retried per settings, then a warning alert fires and the recorder marks the gap.
- AC4 Given a restart, When the stream returns, Then the subscriptions are restored before recording resumes.
- AC5 Given the Broker protocol, When its read side is defined, Then quotes, instrument master, history and basket margin have typed inputs, outputs and errors (refusal, timeout, rate limit, token expired, unknown outcome); order methods are declared but unimplemented.

## Test cases
Written by test-designer when release v0.4 is refined. Expected levels: contract, failure-path.
