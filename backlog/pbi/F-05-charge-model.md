---
key: F-05
title: Charges by date and segment, results always net
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-05]
reviewers: [backtest-auditor]
review: fixed after round 2; owner to confirm
depends: [F-01]
---
## Story
As a researcher, I want every fill charged with the brokerage, STT, exchange, SEBI, stamp duty and GST rates valid that day,
so that every result I see is net of what the trade would really have cost.

## Acceptance criteria
- AC1 Given an options fill (segment NFO or BFO, side, premium, quantity, date), When `charges(fill)` is called, Then it returns each component in integer paise, each rounded half-up per order, and their total.
- AC2 Given the STT change on 2026-04-01, When sells on 2026-03-30 and 2026-04-01 are charged, Then they use 0.1% and 0.15% of premium.
- AC3 Given a long option exercised in the money at expiry, When its charges are computed, Then STT on exercise (on intrinsic value, 0.125% before and 0.15% from 2026-04-01) is used, not the sell-side premium STT.
- AC4 Given 3 Zerodha contract notes the owner supplies (anonymised), When the same fills are charged, Then each component matches the note within 1 paisa per order.
- AC5 Given no rate row for the date or segment, When a fill is charged, Then `RuleMissing` is raised.

## Dependencies
AC4 needs the owner to supply 3 contract notes (one NFO, one BFO, one with an exercise).

## Test cases
- TC-F-05-1 (AC1, unit) One NFO and one BFO sell: hand-worked paise per component and total.
- TC-F-05-2 (AC2, unit) Same sell on 2026-03-30 and 2026-04-01: 0.1% vs 0.15%.
- TC-F-05-3 (AC3, unit) Exercised ITM option uses exercise STT on intrinsic value.
- TC-F-05-4 (AC4, unit) Contract-note fixtures match within 1 paisa.
- TC-F-05-5 (AC5, unit) A date before the first BFO row raises.
