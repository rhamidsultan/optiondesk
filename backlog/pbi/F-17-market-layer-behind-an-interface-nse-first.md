---
key: F-17
title: "Market layer behind an interface, NSE first"
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-09]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-01, F-02, F-03, F-04, F-05, F-06, F-07]
---
## Story
As the developer, I want the straddle to see only a Market interface (calendar, rules, instruments, charges), so that a second exchange never changes the strategy.

## Acceptance criteria
- AC1 Given the code under `src/optiondesk/strategy/` and `src/optiondesk/engine/`, When CI runs, Then a test fails if any module there imports an exchange- or broker-specific module.
- AC2 Given the Market protocol, When the NSE implementation is tested, Then each F-01 to F-07 lookup has a test that reaches it only through Market.

## Out of scope
The Broker protocol is defined with its first use, P-29 (read side) and L-02 (orders).

## Test cases
Written by test-designer when release v0.1 is refined. Expected levels: unit.
