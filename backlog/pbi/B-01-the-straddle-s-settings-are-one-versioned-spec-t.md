---
key: B-01
title: "The straddle's settings are one versioned spec that drives every mode"
type: story
epic: Straddle spec
release: v0.2
risk: r1
size: M
requirements: [STR-01, STR-12]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: []
---
## Story
As the straddle trader, I want every rule in docs/STRATEGY.md expressed as one spec (JSON Schema), so that the same file drives backtest, replay, paper and live unchanged.

## Acceptance criteria
- AC1 Given the spec schema, When a straddle spec is validated, Then it accepts exactly the settings in docs/STRATEGY.md (day filters, entry time, min DTE, lots, leg stop %, trail to cost, re-entries, last-entry time, day stop, day target, exit time, underlying) with their units.
- AC2 Given a spec file, When any module reads it, Then it goes through optiondesk.spec.load(), and a CI test fails if another module parses spec files.
- AC3 Given each stop and target in the spec, When it is parsed, Then it carries its owner and unit: leg stop = "broker, option premium"; day stop and day target = "app, net rupees".
- AC4 Given a spec field that is not in the schema, When it is validated, Then it is refused with the field's name.

## Test cases
- TC-B-01-1 (AC1, unit) The spec has exactly the settings named in docs/STRATEGY.md, each with a unit.
- TC-B-01-2 (AC1, unit) A full spec and an empty one, which has the defaults.
- TC-B-01-3 (unit) Equal specs are equal text; nothing is lost on the way.
- TC-B-01-4 (AC3, unit) Leg stop: the broker, on the option premium. Day stop and target: the app, in net rupees.
- TC-B-01-5 (AC1, AC4, unit) Unknown, missing, impossible and contradictory settings are refused by name.
- TC-B-01-6 (AC2, unit) No other module reads spec files.

## Added when built (29 Dec 2026)
- `stop_from_low`, `stop_order_step` and `reentry_drop_pct`: Hamid's rules of 28 Dec 2026 for his live straddle (Algo Lab's
  docs/DECISIONS.md). Off by default, so a spec without them is the strategy as it was.
