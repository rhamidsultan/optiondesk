---
key: X-09
title: "Option-chain snapshots and a scanner"
type: story
epic: Research
release: v1.x
risk: r1
size: M
requirements: [BT-21, DATA-14]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-01, F-07, F-08, T-05]
---
## Story
As a researcher, I want option-chain snapshots stored at intervals and a scanner that runs entry conditions across strikes, so that chain-based ideas can be studied.

## Acceptance criteria
- AC1 Given interval I and underlyings, When F-03's session runs, Then one snapshot per I holds every listed strike's bid, ask, OI, IV and Greeks from T-05's calculator; a missed snapshot is marked missing and never filled in.
- AC2 Given an entry condition, When a snapshot lands, Then scanner matches are listed within 5 s of it, with its time.

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
