---
key: P-01
title: "Record the NIFTY options the straddle may sell, all market day"
type: story
epic: Recording
release: v0.4
risk: r2
size: M
requirements: [DATA-04]
reviewers: [data-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-29, F-03, F-07, F-12]
---
## Story
As the straddle researcher, I want the live stream recorded every market day for NIFTY, VIX and the option strikes the straddle could sell, so that today's paper day is tomorrow's backtest data.

## Acceptance criteria
- AC1 Given a trading day in the live environment, When the recorder runs, Then it records 1-minute bars for NIFTY, India VIX and ATM±30 strikes of the two nearest expiries from F-03's session open to each contract's own close for that date (`calendar.contract_close`).
- AC2 Given the ATM moves during the day, When it crosses a strike, Then the subscription widens so ATM±30 is always covered.
- AC3 Given a gap in the recording, When the close comes, Then F-12's gap repair is triggered for it.
- AC4 Given any environment except live, When the recorder runs, Then it replays the latest recorded day from the store instead of the broker (zero gateway calls).

## Test cases
- TC-P-01-1 (AC1, unit) The recorder's files go minute by minute through sender, intake and builder, with restarts on both sides and a hole:
  the bars are those of an import of the whole day. A minute is sent once it is whole.
- TC-P-01-2 (unit) What is refused: no key or a wrong one, another minute, anything but numbers of known names, anything too large.
- TC-P-01-3 (AC3, unit) Minutes that were missed are sent afterwards, in order.
- TC-P-01-4 (AC4, unit) Today's prices beside the history; from the recorder to a paper trade over the web.
- TC-P-01-5 (unit) The Mac's script takes the key from one server to the other without showing it.
- TC-P-01-6 (unit) After the close (15:50) the day is checked: the next day's filters have its closing prices, and the paper day is compared
  with its backtest the same evening.
- TC-P-01-7 (unit, CI) After the security review: the sender never holds more than three minutes, follows no redirect, belongs to no group of
  Algo Lab and sees nothing of `/opt` but the recordings; a minute has limits on names, expiries, rows and bytes; live takes no prices from
  another machine; the key is taken back on staging first.

## Decided when built (30 Dec 2026)
- Only the live environment may log in to Zerodha, and there is none yet. Algo Lab's server records these prices anyway (30 strikes on each
  side, two expiries, every second). A small program there reads its files and hands every finished minute to staging (`/api/feed`), with
  a key that opens nothing else. Nothing in Algo Lab changes. **It is not switched on: that is Hamid's choice** (`docs/DECISIONS.md`).
- The price is known here about half a minute after its minute has ended.
- A recorder of optiondesk's own comes with the live environment (P-29); then AC1 and AC2 are to be looked at again.
- A minute whose bars cannot be made is tried for ten seconds before it is given up; until then the page says that the prices have stopped.
- Where the history has a file of the same day and source, it wins over the prices that were handed in.
