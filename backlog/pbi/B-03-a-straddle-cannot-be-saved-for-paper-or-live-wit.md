---
key: B-03
title: "A straddle cannot be saved for paper or live without a leg stop and a day loss limit"
type: story
epic: Straddle spec
release: v0.2
risk: r1
size: S
requirements: [STR-03, STR-04]
nn: true
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-12]
---
## Story
As the straddle trader, I want saving for paper or live refused without a leg stop and a maximum day loss, and every mistake explained in plain words, so that no unprotected straddle ever runs.

## Acceptance criteria
- AC1 Given a spec with `leg_stop_pct` 0 or `day_stop` 0, When it is saved for paper or live, Then it is refused with "A leg stop and a day loss limit are required for paper and live".
- AC2 Given a spec with last-entry time before entry time, or exit time before last-entry time, When it is validated, Then it is refused naming both times.
- AC3 Given lots above the run's limits.max_lots_per_order (B-12; replaced by the risk profile in L-35), When it is validated, Then it is refused naming the limit.
- AC4 Given a research-only save, When it has no stop, Then it is allowed and labelled "research only".

## Test cases
- TC-B-03-1 (AC1, AC4, unit) Without a day loss limit a spec is good for research and refused for paper and live, in the words of AC1.
- TC-B-01-3 (AC2, unit) Times in the wrong order are refused; the message names both settings and both times.
- TC-B-03-3 (AC3, unit) More lots than the limit are refused, naming it.

## Decided when built (30 Dec 2026)
- `spec.check_for_trading`; the start of a paper session asks it (P-03, #90). A spec's leg stop can never be 0 (at least 1%).
- The limit is 5 lots a leg (`[trading] most_lots` in `settings.toml`, Claude's choice, on the low side) until the risk layer (B-12, L-35).
- The label "research only" comes with the start button on a backtest's page (P-03).
