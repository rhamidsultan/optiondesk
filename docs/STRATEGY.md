# The strategy: intraday short straddle with re-entries

optiondesk is built around one strategy. Every release delivers a stage of its life — define it, backtest it,
tune it, paper-trade it, trade it live, watch it — and a PBI belongs in a release only if that stage of this
strategy needs it. Functions the straddle does not need are kept in the last release, "Beyond the straddle".

Source: Algo Lab's `intraday_strangle` with `offset = 0` (live-ready, run in paper as `intraday_strangle-*` and
`intraday_straddle-*` since Oct 2026). Defaults below are Algo Lab's; every one is a setting.

## Rules

| Stage | Rule | Setting (default) |
| --- | --- | --- |
| Day filter | Trade today only if India VIX is inside a band, VIX has not jumped, NIFTY opened near yesterday's exchange close, and no scheduled event is listed for today. A skipped day says why. | `vix_min` 10 · `vix_max` 25 · `vix_jump_pct` 10% · `max_gap_pct` 0.6% · `skip_events` on |
| Entry | At the entry time, sell the ATM call and the ATM put of the nearest expiry at least `min_dte` days away, both legs together. | `entry_time` 09:20 · `min_dte` 0 · `lots` 1 |
| Leg stop | Each leg is bought back if its price rises `leg_stop_pct` above its sold price. A stop is a stop-limit order at the broker in live. With `stop_from_low` the stop is that % above the lowest price since the leg was sold: it moves down with each new low and never up, and the broker's order is changed only when the stop has moved by `stop_order_step` rupees. | `leg_stop_pct` 30% · `stop_from_low` off · `stop_order_step` ₹5 |
| Trail to cost | After one leg stops out, the other leg's stop moves to its own sold price, so the day can then lose only the first stop, unless a leg is sold again. | `trail_to_cost` on |
| Re-entry | A stopped leg is sold again, same strike, when its price falls back to the price it was first sold at, before the last-entry time, up to `reentries` times per leg per day. With `reentry_drop_pct` above 0 it is sold again, instead, when its price is that % below the highest price it reached since the stop. Its new stop is `leg_stop_pct` above the new sold price. | `reentries` 1 · `reentry_drop_pct` 0 = at the first sold price · `last_entry_time` 14:00 |
| Day limits | Close everything for the day at a net loss of `day_stop` or a net profit of `day_target` (rupees, after charges). | `day_stop` 0 = off · `day_target` 0 = off |
| Exit | Square off whatever is open at the exit time. Nothing is held overnight. | `exit_time` 15:15 |
| Manual close | A leg closed by the trader or the session's own stop does not re-enter in that cycle. A Resume starts a fresh cycle before the last-entry time. | — |

Names are those of the spec (`optiondesk.spec`), the one form these settings have in every mode. `stop_from_low` and
`reentry_drop_pct` are Hamid's changes of 28 Dec 2026 to his live straddle in Algo Lab; both are off by default.

Underlying (`underlying`): NIFTY first. BANKNIFTY and SENSEX follow once NIFTY is live ("Beyond the straddle").

## Where optiondesk differs from Algo Lab

Seen by the functional reviewer on 30 Dec 2026, comparing `intraday_strangle` with the backtest. A result here is not a result of the live
session there.

| Rule | Algo Lab | optiondesk |
| --- | --- | --- |
| Opening gap | NIFTY at the entry time against the close before | NIFTY's opening price against it |
| VIX or the close before is not known | that check is skipped, and it trades | it does not trade |
| The last index price is more than 5 minutes older than the entry time | the strike is taken from it | nothing is sold that day |
| Started after the entry time | enters until the last entry time | nothing is sold that day |
| The other stop to cost | at once | from the next minute on |
| Day loss and profit limit | at every price; since 1 Jan 2027 at the price to close, after exit charges | the same price to close and charges (#232), when a minute is over, closed at the next price; a jump can go past the limit |
| Slippage of entry and exit | 0.5% of the premium | half the measured distance between bid and ask: ₹0.05 a unit for a premium up to ₹50, ₹0.10 to 100, ₹0.20 to 150, ₹0.25 to 200, ₹0.40 to 300, ₹0.60 to 400, ₹0.80 above (`settings.toml`, #232) |
| Resume after closing by hand | sells a fresh pair before the last entry time | not built yet (P-03, AC5): closed stays closed that day |
| Usual settings | those of the session (28 Dec: stop counted from the low, re-entry below the high) | the defaults above |

## What each release proves for the straddle

| Release | The straddle can… | Gate |
| --- | --- | --- |
| v0.1 Foundations | be priced: NIFTY options minutes, lots by expiry, expiries, holidays, charges | 2 years of data checked; no rule in code |
| v0.2 Backtest | be backtested honestly: entries, leg stops, trail to cost, re-entries, day limits, square-off, net of charges | Audit: no lookahead; trades re-derived by hand |
| v0.3 Tune | be tuned without fooling ourselves: sweeps, walk-forward, luck warning, settings edited on the phone | Chosen settings hold out of sample |
| v0.4 Paper | run on live prices, side by side in several settings, matching a backtest of the same days | Weeks of paper inside tolerance |
| v1.0 Live | trade real money safely: every leg stopped at the broker, re-entries and trail-to-cost as order modifications, reconciliation, kill switch | Failure tests; order review; 1-lot round trip |
| v1.x Beyond the straddle | run for more people, more indices and other strategies | Security review; isolation tested |

## Edge cases the backlog must cover
- Both legs stop in the same minute; a stop and a re-entry in the same minute.
- Re-entry price touched inside a minute but not at a close (1-minute vs 1-second data).
- A leg's stop above the upper circuit limit (Algo Lab, 19 Nov 2026: 3 × 157.10 above the circuit).
- Session started after 09:20, or restarted mid-day: no instant entry; the cycle's state is restored.
- Holiday-shifted expiry (Mon 9 Nov and Mon 23 Nov 2026); expiry-day settlement.
- Day limit hit while a re-entry order is working.
- Index frozen in the closing auction while F&O trades on: 3 Aug to 4 Dec 2026 from 15:15 (F&O to 15:40), since 7 Dec 2026
  from 15:30 (F&O to 15:45).
- Since 7 Dec 2026 an index option stops at 15:30 on its own expiry day, and settles on the index worked out from its
  stocks' average prices between 15:00 and 15:30.
