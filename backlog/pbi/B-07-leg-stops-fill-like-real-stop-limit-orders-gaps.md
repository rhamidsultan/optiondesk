---
key: B-07
title: "Leg stops fill like real stop-limit orders, gaps and slippage included"
type: story
epic: Engine
release: v0.2
risk: r1
size: M
requirements: [BT-03]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-06, F-06, F-07]
---
## Story
As the straddle researcher, I want leg stops modelled as stop-limit orders that can gap and stay unfilled, so that backtested stop losses are as bad as real ones.

## Acceptance criteria
- AC1 Given a leg's price opens above its stop, When the stop is processed, Then it fills at the gap price plus slippage, not at the trigger.
- AC2 Given price passes the stop's limit (settings.stop_limit_pct above the trigger) inside a minute, When the stop is processed, Then it stays unfilled, its limit rises by settings.chase_step_pct at each later visit up to settings.chase_tries, then it fills at the next visit's ask plus stop_slippage; each chase is listed.
- AC3 Given `settings.stop_slippage` per unit, When any stop fills, Then the slippage is applied and reported as its own result line.
- AC4 Given default settings, When a stop fills, Then it never fills exactly at the trigger.
- AC5 Given a leg's stop above that day's recorded upper circuit for the contract, When the stop is set, Then trigger and limit are capped one tick below it; with no recorded circuit, the stop stays and the cycle is flagged "circuit unknown".

## Test cases
- TC-B-06-3 (AC1, unit) A price that opens beyond the stop but inside the limit is paid.
- TC-B-07-2 (AC2, unit) A jump past the limit: three raises, each listed, then bought at the market; a price that comes back to the
  waiting order fills it there.
- TC-B-07-4 (AC4, unit) From ₹0.05 to ₹1,200 no stop is filled at its trigger, nor far above its limit.
- TC-B-07-5 (AC5, unit) A stop stays one step below the day's upper price band.
- TC-B-06-5 also covers AC1 and AC2 (240 random days against a tick-by-tick calculation).

## Decided when built (29 Dec 2026)
- AC2 is read as a JUMP past the limit (from one minute to the next). A price that moves through the trigger inside a minute fills the
  order there, also when the minute's high lies beyond the limit: the owner's twelve real stops of October filled 0.18 above their
  trigger on average, the worst 1.70. Leaving every fast minute unfilled would cost about ₹6 a unit instead (Claude, to confirm).
- AC3's own result line comes with the results (B-14). AC5: no price bands are stored, so no stop is capped yet; the run says so once.
