---
key: F-20
title: See what a straddle was worth through a day
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [UX-07, BT-01]
reviewers: [ui-reviewer, functional-reviewer, tester]
review: drafted 29 Dec 2026 for the owner's function 4, "straddle price chart"; owner to confirm
depends: [F-08, F-11, F-02, F-04, F-05, B-19]
---
## Story
As the owner, I want to pick a day and a time on my phone and see what the call and the put at the money were worth from then
on, so that I get a feeling for the straddle's days and can check the prices behind a backtest.

## Acceptance criteria
- AC1 Given a signed-in device, When "Straddle chart" is opened, Then it shows the last stored day, sold at `settings.straddle.entry_time` (09:20) and bought back at `exit_time` (15:15), at the money of the nearest expiry: call, put and both together through the whole session, and NIFTY below it on the same time axis with the strike marked.
- AC2 Given a time, When the strike is chosen, Then it is the index's last close known at that time, rounded to the strike step (a tie goes up); the price sold at is the first price of the minute that begins then, and bought back at likewise. Nothing later is used.
- AC3 Given the page, When another day, time, strike or one of the two nearest expiries is chosen, Then everything follows.
- AC4 Given the chart, When I touch it or use the arrow keys, Then the time and the four prices there are shown in text; every 15 minutes is also in a table.
- AC5 Given both prices, Then the page says what one lot made or lost without stops, before and after Zerodha's charges, and the highest and lowest value of the pair in between with their times.
- AC6 Given a minute without a price of either option, Then the lines have a gap there and nothing is filled in; a thin or missing day says so with what is missing; if there is no price at the chosen time, no result is shown.
- AC7 Given a day without trading, a time outside the options' hours, a strike or expiry without prices, or text that is none of these, Then the page says which, and offers what does work.
- AC8 Given two sources of a minute, Then the first in `settings.prices.source_order` is drawn, and the page names the sources with the number of minutes from each.

## Test cases
Prices are made up so that each figure can be worked out by hand; days, hours, expiries, lots and charges come from the tables.
- TC-F-20-1 (AC1, unit) The pair at 09:20: strike, expiry, lot, both trades, result, lowest and highest.
- TC-F-20-2 (AC2, unit) The strike before and after the index passes half way; what comes later changes neither strike nor sale.
- TC-F-20-3 (AC5, unit) The charges of four orders, worked out a second time from the rates.
- TC-F-20-4 (AC3, unit) Another time, strike and expiry; a time after the usual exit.
- TC-F-20-5 (AC6, unit) A missing minute and one without a trade are gaps; no price at the chosen time means no result.
- TC-F-20-6 (AC7, unit) A closed day, a time outside the hours, no index price yet, an expiry too far, a Muhurat day.
- TC-F-20-7 (AC1, AC5, AC8, unit) The page in words, its links and the source.
- TC-F-20-8 (AC6, unit) A thin day and a day with prices that look wrong.
- TC-F-20-9 (AC7, unit) Text that is not a day, a time or a strike is not repeated.
- TC-F-20-10 (AC4, e2e) The line follows the finger and the arrow keys at 320, 390 and 1440 px, light and dark.
- TC-F-20-11 (AC3, e2e) Another time, strike, expiry and day, and back.

## Changed after the reviews (29 Dec 2026)
- It says that nothing was traded ("If sold at", "would have made", "No order was placed"), and what of the strategy it leaves out.
- The age of the index price behind the strike is shown when it is not from the last minute, minutes without a price are counted, and a
  sale in the last minute has no result.
- Another time on the same day keeps the strike and the expiry that were chosen; another day starts at the money again.
- The put is a dashed line, so the lines differ without colour; every choice leads to the answer, not to the top of the page.

## Out of scope
Stops, re-entries and results over many days (the backtest, v0.2); marks of real trades (T-12); prices of today while the market is open.
