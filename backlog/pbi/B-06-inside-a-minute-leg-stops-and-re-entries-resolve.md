---
key: B-06
title: "Inside a minute, leg stops and re-entries resolve in a conservative order"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-02]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-04]
---
## Story
As the straddle researcher, I want each minute visited open, then high or low in the likelier order, then close, so that a stop and a re-entry in the same minute are not resolved in my favour.

## Acceptance criteria
- AC1 Given a 1-minute option bar, When the engine walks it, Then it visits open, the extreme closer to the open first, the other extreme, then close.
- AC2 Given a leg's stop and its re-entry price both touched in one minute, When the minute is walked, Then the stop is taken first and the re-entry only after a later visit to the re-entry price.
- AC3 Given both legs' stops touched in one minute, When the minute is walked, Then both stop out, and trail-to-cost does not save the second leg.
- AC4 Given the walk order between the two legs is a guess, When a result is shown, Then it counts the minutes where both legs crossed a level.
- AC5 Given a minute whose low reaches a stopped leg's first sold price but whose close is above it, When the minute is walked, Then the leg re-enters at that price less settings.reentry_slippage (never at the low), and the result counts intrabar-only re-entries.

## Test cases
Prices are written by hand; every expected figure is worked out in the test's comments.
- TC-B-06-1 (AC1, unit) The order inside a bar: nearer extreme first, the high when both are equally near; impossible bars are refused.
- TC-B-06-2 (AC2, unit) A stop reached inside the minute is bought at its level plus the slippage.
- TC-B-06-3 (AC2, unit) A price that opens beyond the stop is paid (B-07 AC1).
- TC-B-06-4 (AC2, AC5, unit) Stop and re-entry in one minute, stop first, sold again at the level and not at the low.
- TC-B-06-5 (AC1, AC2, AC5, unit) 240 random days against a second calculation that walks one tick at a time.
- TC-B-06-7 (AC3, AC4, unit) Both legs stop in one minute: both are paid, and the minute is counted.
- TC-B-06-8 (AC5, unit) Re-entries that only the low shows are counted.

## Decided when built (29 Dec 2026)
- The other leg's stop moves to cost from the next minute on, so it never saves a leg in the minute of the first stop.
- A leg that was stopped below its first sold price (`stop_from_low`, or at cost) is sold again only after it rose above that price.
- The price step of an option (₹0.05) is a dated rule, `price_step`.
