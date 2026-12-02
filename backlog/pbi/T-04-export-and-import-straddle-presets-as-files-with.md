---
key: T-04
title: "Export and import straddle presets as files, without results or account data"
type: story
epic: Straddle editor
release: v0.3
risk: r1
size: S
requirements: [STR-10, USR-09]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-03]
---
## Story
As the straddle trader, I want to export a set of straddle settings as a file and import it back, so that I can keep presets or share them without sharing my account.

## Acceptance criteria
- AC1 Given a spec version, When I export it, Then the file holds only the spec and a schema version; no results, user ID or broker data.
- AC2 Given an exported file, When I import it, Then a new private spec is created after validation (B-03).
- AC3 Given a file from a newer schema, When I import it, Then it is refused naming the schema versions.
- AC4 Given a file with a missing, unknown or misspelled key, When it is imported, Then it is refused naming the key; no setting is ever filled from defaults.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: unit.
