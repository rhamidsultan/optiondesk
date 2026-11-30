---
key: F-02
title: Lot sizes (by expiry), ATM strike steps and freeze quantities for each index
type: story
epic: Market rules
release: v0.1
risk: r1
size: M
requirements: [MKT-01, MKT-02]
nn: true
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-01, F-03, F-04]
---
## Story
As a researcher, I want lot size, ATM strike step and freeze quantity filled for NIFTY, BANKNIFTY, FINNIFTY and SENSEX for 2023–2026,
so that sizing in any backtest or live order uses the exchange's value for that contract.

## Acceptance criteria
- AC1 Given each of the four indices, every trading day from 2023-01-02 to 2026-11-30 and every expiry listed in that period, When `lot_size` (basis expiry), `atm_strike_step` and `freeze_qty` are looked up, Then none raises `RuleMissing`.
- AC2 Given each row, When it is reviewed, Then its `source` names the NSE/BSE circular (number and date) or the broker notice it came from.
- AC3 Given the NIFTY expiry of 2026-01-20, When `lot_size` is looked up, Then it returns 65.
- AC4 Given a date more than 30 days after the newest `valid_from` of a rule, When CI runs, Then a warning names that rule to re-check against current circulars.

## Notes
Strike intervals widen away from the money, so only the ATM step is a rule; the strikes actually listed come from the instrument master (F-07).

## Test cases
- TC-F-02-1 (AC1, unit) Loop over every trading day × index × rule and every listed expiry: no RuleMissing.
- TC-F-02-2 (AC2, unit) Every row's source matches `^(NSE|BSE|Zerodha) .+ \d{4}-\d{2}-\d{2}$`.
- TC-F-02-3 (AC3, unit) NIFTY expiry 2026-01-20 → 65.
- TC-F-02-5 (AC4, unit) With the clock at newest `valid_from` + 31 days, the check warns naming the rule; at + 29 days it does not.
