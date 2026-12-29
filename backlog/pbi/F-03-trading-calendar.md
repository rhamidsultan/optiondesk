---
key: F-03
title: Trading calendar with holidays, special sessions and session-time changes
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-03, MKT-11]
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-01]
---
## Story
As a researcher, I want one calendar per exchange that knows holidays, special sessions and dated session times,
so that no backtest or session trades on a closed day or outside the hours that applied.

## Acceptance criteria
- AC1 Given a date and exchange (NSE or BSE), When `calendar.is_trading(ex, d)` is called, Then it is false on weekends, on that year's holidays and on mock-session dates, and true on dates in the special-session table of kinds `budget`, `muhurat` and `other`.
- AC2 Given a trading day, When `calendar.session(ex, seg, d)` is called with `seg` CM or FO, Then it returns pre-open, open, close and any closing-auction window valid that day, each from a dated row.
- AC3 Given 2026-08-03 or later, When the sessions are read, Then CM shows the closing auction 15:15–15:35 with the index frozen from 15:15, and FO closes at 15:40. On 2026-07-31 neither is present. From 2026-12-07 the auction is 15:30–15:40 with the index frozen from 15:30, FO closes at 15:45, and an index contract stops at 15:30 on its expiry day.
- AC4 Given a date and segment, When `square_off("zerodha", seg, d)` is called, Then it returns the dated table value with its source, or raises `RuleMissing`.
- AC5 Given a year with no holiday list, When any lookup for that year runs, Then it raises `RuleMissing`, not "trading day".

## Notes
Seed value for AC4: Zerodha F&O square-off 15:26 and equity 15:25 (Zerodha support, "Intraday auto square-off timings", read 22 Oct 2026; cited in the TradeDesk architecture §16). The test uses a fixture row, so a later change of the real value does not break it.

## Test cases
- TC-F-03-1 (AC1, unit) NSE holidays 2026-01-15 and 2026-01-26 are not trading; a special-session fixture date is trading.
- TC-F-03-7 (AC1, unit) A mock-session fixture date is not trading.
- TC-F-03-6 (AC1, unit) A 2026 BSE holiday is not trading on BSE.
- TC-F-03-5 (AC2, unit) FO session on 2026-08-04: open 09:15, close 15:40.
- TC-F-03-2 (AC3, unit) 2026-08-03 CM has the auction window; 2026-07-31 has neither the auction nor the 15:40 FO close.
- TC-F-03-3 (AC4, unit) A fixture row gives its value and source; a date before it raises.
- TC-F-03-4 (AC5, unit) A date in a year with no holiday list raises.
