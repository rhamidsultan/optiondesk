---
key: F-14
title: "Report where two sources disagree on the straddle's prices"
type: story
epic: Data
release: v0.1
risk: r1
size: S
requirements: [DATA-18]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [F-08, F-09a, F-09b]
---
## Story
As the straddle researcher, I want differences between vendor, broker and 1-second-built bars listed, so that I know which source to trust for the ATM options the straddle sells.

## Acceptance criteria
- AC1 Given bars from two sources for the same NIFTY option minute, When the cross-check runs after an import, Then every minute whose close differs by more than `settings.source_diff_tol` (default ₹0.50) is listed with both values.
- AC2 Given the ATM±2 strikes of each day, When the report is built, Then it gives per day the share of minutes that differ, so straddle-relevant strikes are visible first.
- AC3 Given the same input, When the check runs twice, Then the report is byte-identical.

## Test cases
Written by test-designer when release v0.1 is refined. Expected levels: unit.
