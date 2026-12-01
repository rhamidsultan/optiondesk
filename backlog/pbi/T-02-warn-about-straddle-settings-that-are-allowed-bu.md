---
key: T-02
title: "Warn about straddle settings that are allowed but risky"
type: story
epic: Straddle editor
release: v0.3
risk: r1
size: S
requirements: [STR-13]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [T-05, B-03, F-03]
---
## Story
As the straddle trader, I want warnings for settings that are legal but dangerous, so that I don't run a straddle I'd regret.

## Acceptance criteria
- AC1 Given the worst case from T-05's function exceeds day_stop, When I save, Then a warning names both numbers.
- AC2 Given last_entry_time later than exit_time minus settings.lint_last_entry_gap_min, or reentries above settings.lint_max_reentries, When I save, Then a warning says why.
- AC3 Given day target set without a day stop, When I save, Then a warning says the day can lose without limit except by leg stops.
- AC4 Given exit_time after F-03's index-freeze time for that date, When I save, Then a warning says the index is frozen after that time.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
