---
key: F-11
title: Coverage per day (complete, thin, missing) through the API
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-09]
reviewers: [data-reviewer]
review: refined 10 Dec 2026, issue #12's text (copied here 29 Dec)
depends: [F-10]
---
## Story
As a researcher, I want each day's coverage shown as complete, thin or missing with a reason, so that I know which days a backtest can trust before I run it.

## Acceptance criteria
- AC1 Given `from`, `to` and `underlying`, When `GET /data/coverage?from=&to=&underlying=` is called, Then it returns `{"underlying": ..., "days": [{"date", "state", "reasons"}]}`, with one entry per trading day in [from, to] in date order. `state` is `complete`, `thin` or `missing`. `reasons` is `[]` for complete and `["no_report"]` when there is no report; otherwise it holds `spot_pct=<x>` and/or `options_pct=<x>` (spot first) for each measure below `settings.coverage_complete_pct`, where x is the exact percentage floored to one decimal.
- AC2 Given `settings.coverage_complete_pct` (default 99) and `settings.coverage_thin_pct` (default 80), When a day with a report is classified, Then it is `complete` if spot_pct and options_pct are both ≥ complete, `thin` if both are ≥ thin and it isn't complete, and `missing` otherwise. Comparisons use the exact ratio, not the shown value.
- AC3 Given a trading day, When the percentages are computed, Then expected minutes are the CM session minutes for spot and the FO session minutes for options from `calendar.session(ex, seg, d)` (F-03), less minutes F-10 labelled `market_event`. An option instrument counts from its first trade that day; an instrument in the set with no bar all day counts every expected minute as missing.
- AC4 Given a session minute m, When the option set for m is chosen, Then:
  - ATM(m) is the spot close at m (or the last earlier spot close that day), rounded to the nearest multiple of `rules.get("atm_strike_step", underlying, on=d)` (F-02a), with ties going up;
  - the set is the CE and PE at ATM(m) plus `settings.dq_strikes` listed strikes on each side, from that day's instrument master (F-07), for the expiry `expiries(underlying, on=d)[0]` (F-04);
  - minutes before the day's first spot bar are left out of options_pct.
- AC5 Given a range, When days are listed, Then a day is listed if and only if `calendar.is_trading(ex, d)` (F-03) is true for the exchange the underlying's options trade on (from F-07).
- AC6 Given a trading day with no `dq/<date>.json`, When coverage is asked for, Then it is `missing` with `["no_report"]`.
- AC7 Given a lookup in AC3–AC5 raises `RuleMissing`, When the API answers, Then it returns HTTP 422 `{"error": "rule_missing", "rule", "key", "date"}` and no days. Given a parameter is missing or `from` is after `to`, Then it returns HTTP 400 naming the parameter.
- AC8 Given stored reports for 250 trading days of one underlying, When the API is called for that range 20 times in a row in the test environment, Then every response arrives within 1.0 s.

## Notes
- `unfilled=<n>` is added by F-12 (AC2, TC-F-12-4); this PBI does not produce it.
- Per-expiry coverage, which T-15 AC2 needs, is out of scope here.
- F-10 AC1 should use the same option set as AC4.
- Size re-estimated from S to M. The 99, 80 and dq_strikes defaults live in the settings file, not under `src/`.

## Test cases
All calendar, session, expiry, strike-step and instrument-master values are fixture rows; no test depends on real exchange values. Every test carries `@pytest.mark.req("DATA-09")` and its `@pytest.mark.tc`.

| ID | Proves | Level | Expected |
| --- | --- | --- | --- |
| TC-F-11-1 | AC1 | e2e | NIFTY, 2026-01-27 to 2026-01-29. Day 1 has all bars. Day 2 has spot complete and every 10th expected option instrument-minute removed (1,575 of 15,750). Day 3 has no report. Response is exactly `[{"date":"2026-01-27","state":"complete","reasons":[]},{"date":"2026-01-28","state":"thin","reasons":["options_pct=90.0"]},{"date":"2026-01-29","state":"missing","reasons":["no_report"]}]` |
| TC-F-11-2 | AC2 | unit | Spot 100%, options 95.0%. Complete threshold 99 → `thin`, `["options_pct=95.0"]`; threshold 90 → `complete`, `[]` |
| TC-F-11-3 | AC2 | unit | 100-minute fixture spot session, minutes missing at the end, options complete. 99 present → complete `[]`; 98 → thin `["spot_pct=98.0"]`; 80 → thin `["spot_pct=80.0"]`; 79 → missing `["spot_pct=79.0"]` |
| TC-F-11-4 | AC1 | unit | 385-minute fixture spot session, 381 present → `thin`, `["spot_pct=98.9"]` (not 99.0) |
| TC-F-11-5 | AC3 | unit | Fixture FO session 09:15–15:30 through 2026-07-31 and 09:15–15:40 from 2026-08-03; option bars 09:15–15:29 on both days. 2026-07-31 → complete; 2026-08-03 → thin, `["options_pct=97.4"]` |
| TC-F-11-6 | AC3 | unit | Fixture NSE halt 11:00–11:29 with no bars in that window → complete. Same day without the halt row → thin, `["spot_pct=92.0","options_pct=92.0"]` |
| TC-F-11-7 | AC3 | unit | An option first traded at 11:00 adds no expected minutes before 11:00; the day stays complete |
| TC-F-11-8 | AC3, AC4 | unit | ATM CE/PE fully present; the ±1 strikes have no bar all day. `dq_strikes=0` → complete; `dq_strikes=1` → missing, `["options_pct=33.3"]` |
| TC-F-11-9 | AC4 | unit | Step 50 (fixture). Spot 23,524.95 → ATM 23,500; spot 23,525.00 → 23,550. With 23,650 unlisted, spot 23,575.10 and `dq_strikes=2`, the set is {23,500, 23,550, 23,600, 23,700, 23,750} CE+PE of expiry 2026-01-27, not 2026-02-03 |
| TC-F-11-10 | AC5 | unit | Fixture NSE holiday 2026-01-26. NIFTY 2026-01-23 to 2026-01-27 → dates exactly [2026-01-23, 2026-01-27] |
| TC-F-11-11 | AC5 | unit | Fixture where 2026-01-27 is a BSE holiday but not an NSE one. SENSEX → [2026-01-23]; NIFTY → [2026-01-23, 2026-01-27]. A fixture 60-minute special session on Sat 2026-01-24 with all bars → listed, complete |
| TC-F-11-12 | AC6 | unit | Trading day with no `dq/<date>.json` → `missing`, `["no_report"]` |
| TC-F-11-13 | AC7 | unit | 2027-01-04 to 2027-01-08 with no 2027 holiday rows → 422 naming the rule, key and date, with no days. An underlying with no `atm_strike_step` row → 422. `from` after `to` → 400 naming `from`. No `underlying` → 400 naming `underlying` |
| TC-F-11-14 | AC8 | e2e | 250 fixture days with reports, 20 consecutive calls (the first included) → each ≤ 1.0 s |

## Changed when built (29 Dec 2026)
- The address is `/api/data/coverage` (answers under `/api/` say 401 without a sign-in instead of showing the sign-in page).
- `dq_strikes` is 6, see F-10. The strikes come from the strike step (F-02a), because F-07's list of listed contracts is not built
  and there is none for past days.
- Minutes before the day's first trade of any contract are expected (F-10): a recording that began late is thin.
- Two more shares decide: `money_pct`, the strike at the money and one on each side, where the straddle is sold (a hole there is
  small among all options), and `vix_pct`, which can only make a complete day thin. Prices found wrong (F-10) make a complete
  day thin too, with `faults=<n>` (functional-reviewer and data-reviewer, 29 Dec).
- A day whose hours are not in the tables (Muhurat, 8 Nov 2026) is `missing` with `["not_known"]`; one such day does not make the
  API refuse a whole range. A range in which the trading days themselves are not known is still refused with 422.
- The page `/data` and the scripts that bring the prices to a server are part of this PBI.
- A day whose prices an import changed and the check has not seen since counts as `no_report`.
- TC-F-11-11 waits for BSE's calendar (Sensex); NIFTY's special sessions are tested on the real tables.
