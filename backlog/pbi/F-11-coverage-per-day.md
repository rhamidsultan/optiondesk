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
