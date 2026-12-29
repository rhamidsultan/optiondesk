---
key: F-11
title: Coverage per day (complete, thin, missing) through the API
type: story
epic: Data
release: v0.1
risk: r1
size: S
requirements: [DATA-09]
reviewers: [data-reviewer]
review: READY (round 2)
depends: [F-10]
---
## Story
As a researcher, I want each day's coverage shown as complete, thin or missing with a reason,
so that I know which days a backtest can trust before I run it.

## Acceptance criteria
- AC1 Given trading days in a range, When `GET /data/coverage?from=&to=&underlying=` is called, Then each trading day returns `complete`, `thin` or `missing` with a reason from {`no_report`, `spot_pct=<x>`, `options_pct=<x>`, `unfilled=<n>`}.
- AC2 Given thresholds in settings (complete ≥ 99%, thin ≥ 80% of session minutes, for spot and for ATM±10 strikes with ATM taken from spot at each minute), When a day is classified, Then the settings values are used.
- AC3 Given a non-trading day, When coverage is asked for, Then it is not listed.
- AC4 Given a trading day with no DQ report, When coverage is asked for, Then it is `missing` with reason `no_report`.

## Test cases
- TC-F-11-1 (AC1, e2e) Three fixture days give one of each state with reasons.
- TC-F-11-3 (AC2, unit) Lowering "complete" to 90% turns a 95% day from thin to complete.
- TC-F-11-2 (AC3, unit) A holiday is absent.
- TC-F-11-4 (AC4, unit) A day without a report is missing / no_report.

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
