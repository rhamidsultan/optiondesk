---
key: B-10
title: "The straddle's rules run in the engine exactly as docs/STRATEGY.md states"
type: story
epic: Straddle spec
release: v0.2
risk: r1
size: M
requirements: [STR-01]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-01, B-05, B-06, B-07, B-08, B-09]
---
## Story
As the straddle trader, I want entry, leg stops, trail to cost, re-entries, day limits and square-off implemented once as the straddle strategy, so that every mode trades the same rules.

## Acceptance criteria
- AC1 Given a calm fixture day, When the straddle runs, Then it sells ATM CE and PE at 09:20 on the nearest expiry at least `min_dte` away and squares off at 15:15.
- AC2 Given a leg rises `leg_stop_pct` above its sold price, When the stop fills, Then with `trail_to_cost` on the other leg's stop moves to its sold price.
- AC3 Given a stopped leg's price falls back to its first sold price before `last_entry_time` and the leg has re-entries left, When that happens, Then the leg is sold again at the same strike with a new stop `leg_stop_pct` above the new price.
- AC4 Given day P&L net of charges reaches `-day_stop` or `+day_target`, When it happens, Then every leg closes (buy-backs first) and nothing re-enters that day.
- AC5 Given a leg closed manually or by the session's own stop, When its price returns to the re-entry level, Then it does not re-enter in that cycle.
- AC6 Given a run or session starting after entry_time with no saved cycle, When the first minute is stepped, Then nothing is entered that day ("started after entry time"); with a saved cycle, its legs, stops and re-entry counts are restored unchanged.
- AC7 Given a Resume before last_entry_time on a day not closed by a day limit or square-off, When the next minute is stepped, Then a fresh cycle sells new ATM legs; otherwise nothing is entered.
- AC8 Given the day limit reached at the same visit as a re-entry trigger, or while a leg's stop is being chased, When the visit is processed, Then the day limit wins, no re-entry is made, and the chased stop becomes that leg's only exit.

## Notes
Algo Lab enters on the first bar inside [entry_time, last_entry_time), so a late start does enter; docs/STRATEGY.md (AC6) says it must not. Owner to confirm before refining.

## Test cases
Days written by hand, one lot of 10 units, every order ₹1; every figure is worked out in the test's comments.
- TC-B-10-1 (AC1, unit) A calm day: both sold at 09:20, both bought at 15:15, slippage and charges.
- TC-B-10-2 (AC2, unit) One leg stops, the other's stop comes to its sold price.
- TC-B-10-3 (AC3, unit) Sold again at the first price with a new stop; not from `last_entry_time` on.
- TC-B-10-4 (AC4, unit) Day stop and day target: reached exactly, one paisa short; everything is bought at the next price.
- TC-B-10-6 (AC6, unit) A start after the entry time; no price at the entry time.
- TC-B-10-8 (AC8, unit) The day stop wins over a re-entry at the same price. Its second half, a stop being chased, comes with orders (B-07).

## Decided when built (29 Dec 2026)
- A day limit is looked at when a minute is over, on the last prices of both legs, and closes at the next minute's first price: the
  highs of the call and of the put belong to different moments, and adding them would stop days that never lost that much.
- When one of the two options has no price at the entry time, the pair waits up to 5 minutes (`fills.entry_wait_minutes`).
- AC5 to AC7 are about a person or a restart. The engine has what they need (`Leg.close`, "started after the entry time");
  their test cases come with paper trading, where a session can be closed by hand and restored.
