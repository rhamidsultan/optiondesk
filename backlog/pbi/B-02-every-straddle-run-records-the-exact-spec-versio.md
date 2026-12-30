---
key: B-02
title: "Every straddle run records the exact spec version, data version and engine version"
type: story
epic: Straddle spec
release: v0.2
risk: r1
size: S
requirements: [STR-02, BT-08, NFR-05]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, F-08]
---
## Story
As the straddle researcher, I want each run tied to an immutable spec version, data version and engine version, so that any straddle result can be reproduced to the paisa.

## Acceptance criteria
- AC1 Given a spec has been used by any run, When someone edits it, Then a new version is created and the old one is unchanged (hash stored).
- AC2 Given a finished run, When its record is read, Then it holds the spec version hash, the data version (store manifest hash) and the engine version (git commit).
- AC3 Given the same three versions, When the run is repeated, Then the trade list and every rupee figure are byte-identical.

## Test cases
- TC-B-02-2 (AC1, AC2, unit) A stored run holds its settings in full, the version of the prices and of the app.
- TC-B-02-3 (AC3, unit) The same settings, prices and app give the same days, byte for byte.

## Decided when built (30 Dec 2026)
- A run keeps the whole text of its settings instead of a number that points to them: nothing can change them afterwards.
- The version of the prices is a hash over what was imported and how it was checked. A run made with other prices or another version of
  the app says so on its page.
