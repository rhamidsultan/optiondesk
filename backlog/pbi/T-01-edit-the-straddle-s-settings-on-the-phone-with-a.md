---
key: T-01
title: "Edit the straddle's settings on the phone, with a plain-language summary"
type: story
epic: Straddle editor
release: v0.3
risk: r1
size: M
requirements: [STR-05]
reviewers: [ui-reviewer, backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-02, B-03, B-21]
---
## Story
As the straddle trader, I want to change the straddle's settings on my phone and read back what it will do in plain words, so that I tune it without editing files.

## Acceptance criteria
- AC1 Given the editor, When it opens, Then every setting in docs/STRATEGY.md is shown in groups (day filter, entry, leg stop, re-entry, day limits, exit) with its unit and default.
- AC2 Given the default spec with day_stop ₹6,000, When the summary is built, Then it equals the golden text in tests/golden/t01_summary.txt, covering day filter, min_dte, entry, leg stop, trail to cost, re-entry, day limits, exit and manual close.
- AC3 Given an invalid change (B-03), When I try to save, Then the field is marked with the plain-language reason and nothing is saved.
- AC4 Given a save, When it succeeds, Then a new spec version is created (B-02) and the previous one is kept.
- AC5 Given a 390×844 viewport, When every group is edited and saved, Then there is no horizontal scroll and every control is reachable.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e, unit.
