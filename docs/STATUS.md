# Status

Update in every PR that changes what runs, what is covered, or work in progress. Newest first.

## One profit and loss rule (2 Jan 2027)
- #232, first part of module 4: backtest, paper and the second calculation count what is still sold at the price to buy it back, with the
  charges of doing so, also for the day's loss and profit limit. An order that is not a stop fills half the measured distance between
  bid and ask away from the traded price, by premium (25,104 quotes of Hamid's recordings, 27 Oct 2026 to 1 Jan 2027; `tools/measure_spread.py`). **Backtests made
  before this give slightly other figures.** Not on staging before the first paper week is over.

## Backup (2 Jan 2027)
- #116, module 3 of the build plan: a backup of the database every night, encrypted for a key that is only on Hamid's Mac, which fetches
  it. The first set-up and `get-backup.command rehearse` restore it into a trial database and compare every table; `restore` goes back
  for real and sets the present database aside. Health says when a backup, its copy on the Mac or a rehearsal is missing, and an
  alert comes once a week while it is. The storage bucket of module 9 can hold a copy later. Not on staging yet.

## Alerts and health (2 Jan 2027)
- #229, module 2 of the build plan: a program of its own sends messages to Hamid's Telegram: what a paper session sold and bought back,
  the result of each day, whether the next day is ready (19:00 IST the evening before, 08:15 IST), and a warning when paper trading
  or the prices stop or a session fails. **More > Alerts** lists them, sends a test and switches the first three off; **More > Health**
  says of each part whether it works. An outside watchdog (healthchecks.io) warns when the server itself is gone. Both are connected
  on the server with `sudo deploy/alerts.sh telegram` and `... watchdog` (docs/STAGING.md). Critical messages come again until
  they were seen; nothing on paper is critical. Not on staging before the first paper week is over.

## Programs of their own (2 Jan 2027)
- #227, module 1 of the build plan: on a server the web pages, the backtests and paper trading are three containers of one image,
  each with its own memory and its own restart; the last two have no way out to the internet. The web pages start nothing any
  more. A developer starts all with `python -m optiondesk.together`. `tests/unit/test_parts.py` names which part may use which,
  and refuses the rest. **Not on staging before the first paper week is over.**

## Ready for the next trading day (2 Jan 2027)
- #224 (part of P-18, #105; no alerts yet): before the entry time, after the close and on days without trading, Paper trading says what
  is still missing for the next trading day and the exact command: closing prices, live prices, a session; also an event day on which
  sessions sell nothing (`web/ready.py`). `deploy/forward/forward_prices.py` now speaks to staging every minute, also at night,
  so the connection shows before the market opens: **run `deploy/forward-prices.command` once more if it was set up before rc.6.**
- #223: the list of event days goes on to 31 March 2027; 1 February (Budget) is the expected day, to be confirmed.

## Where a paper day and its backtest part (2 Jan 2027)
- #220 (part of P-09, #96; 1-minute only): a paper day whose backtest made other trades shows the first difference in a sentence and
  every sale and purchase of both side by side. It is worked out again from the stored prices when the page is opened, and says so
  when they changed since (`web/parted.py`). #219: a day in which a session was started late counts on neither page.

## Paper results (2 Jan 2027)
- #217 (part of P-10, #97; no alerts yet): `/results`, from Paper trading: the sessions side by side over the finished days that all of
  them have, with deepest fall, result, worst day, and the gap to the backtest of the same days; week by week; which days count for none
  and why; when a difference can still be luck (fewer than 20 days, or less than two standard errors). It reads what the paper
  runner keeps; a day compared as "near" now also keeps what the backtest made (`web/results_page.py`).

## Compare (2 Jan 2027)
- #215: 2 to 6 values of one setting over the same days, side by side: deepest fall, result, worst day, both halves of the days.
  The smallest fall is marked; the page says what is luck and which values lost in a half. From a finished backtest: "Try other
  values of a setting". They wait, stop and go together and count as one in the queue (`web/compare_page.py`, `series` in
  `backtest_runs`).

## The look (31 Dec 2026)
- #213: tabs (Home, Paper, Chart, Backtests, More), a start page with NIFTY and India VIX, today's paper result, the running sessions
  and the last backtest; an option it has sold shows where its price stands between nothing and its stop; a backtest shows its
  figures as tiles and its months in colour; settings in groups, a backtest's span with one tap. Light and dark, 320 to 1440 px.
  Pieces the pages share are in `optiondesk.web.parts`, every colour is a name at the top of `static/app.css`, and a test measures
  the contrast of each pair.

## Paper trading (30 Dec 2026)
- P-03 (#90), with parts of P-05, P-06 and P-21: the **Paper trading** page (`/paper`): start a session with any settings (it needs a day loss
  limit), see what it has sold, its stops and its result after charges minute by minute, close an option or stop the session by hand.
  Each day is worked out from the stored minutes with the backtest's engine, so a restart changes nothing, and after the day the
  backtest is compared with it. No order is placed anywhere.
- P-01 (#88): the way for live prices is built and **not switched on** (Hamid's choice, `docs/DECISIONS.md`): `deploy/forward-prices.command`
  on the Mac lets the Algo Lab server hand each finished minute of its recordings to staging, with a key of its own (`deploy/feed.sh`).
  Bars are made with the importer's code and kept apart from the price history; after the close the day is checked, because the next
  day's filters need its closing prices. Until it is switched on, sessions wait.

## Straddle backtest (30 Dec 2026)
- B-01 (#24): `optiondesk.spec` is the one form of the straddle's settings, for backtest, paper and live: every setting of
  `docs/STRATEGY.md` with its unit and limits, anything else refused by name. It has the two rules Hamid gave his live straddle on
  28 Dec, off by default: the stop counted from the leg's lowest price, and the re-entry a set % below the high since the stop.
- B-03 (#26): a spec without a day loss limit, or with more than 5 lots a leg, is for research only; paper and live will refuse it.
- B-06 (#29): `optiondesk.backtest.leg` and `.cycle` are the straddle's rules inside a minute: open, nearer extreme, other extreme,
  close; a stop at its level plus slippage, or at the price it jumped to; stops before re-entries; the other leg's stop to cost
  from the next minute on. What is a guess is counted. The slippages in `settings.toml` are provisional.
- B-07 (#30): a stop is a stop-limit order, at most 3% above its trigger; a price that jumps over it costs the price it jumped to.
- B-10 (#33): `optiondesk.backtest.session` is a whole day of the strategy: entry, stops, re-entries, day limits, square-off, with
  charges and slippage in whole paise. Closing by hand, resuming and restoring a session come with paper trading.
- B-04 (#27): `python -m optiondesk.backtest <store> --from 2026-01-01 --to 2026-12-29` runs the straddle on stored prices, minute by
  minute, with the lots, expiries, hours and charges of each day. A tester (30 Dec) worked
  through odd days, cheap options, large orders and wrong files (`tests/unit/test_backtest_*_more.py`): random settings on thousands of
  random days, options down to 10 paise, give the same trades here and in the second calculation. All faults found are repaired.
- B-16 (#39): a second calculation of a day, written apart from the engine and walking one price step at a time, finds the same trades
  on wild made-up days under ten settings.
- **Run on the real prices, 30 Dec 2026** (default settings, 1 lot, 1 Oct 2024 to 30 Dec 2026, 32 seconds): 421 of 557 days
  traded, net Rs 59,773 after charges and slippage; 2024 +6,621, 2025 +51,473, 2026 +1,679; deepest fall Rs 64,936. The second
  calculation agrees on 20 of 20 days. Beside Algo Lab's 1-minute backtest with equal settings, 1 Sep to 7 Dec 2026, 37 of the 41
  days both traded are within Rs 500; on the other 4 a stop was just touched in one and just missed in the other. The fall is
  larger than the profit and nearly all of it is of 2025, so **no figure should decide anything with real money yet**.
- #211: past 2,147,483,647 the recorder writes a day's volume below zero. It is read as the exchange sent it, on import and in the
  live feed, and a fault first seen after the exit no longer costs the day. Prices that drift
  apart are noticed late, so for those 10 minutes after the close count too. 11 days came back, 7 of them expiry days, together
  +6,933 (410 days and +52,840 before; the deepest fall was 65,481): 17 Nov +1,151, 8 Dec +2,181, 15 Dec +1,961, 22 Dec +1,472 and
  29 Dec 2026 -2,565 for the volume; 30 Apr +1,066 and 8 May 2025 -202, 12 Aug -661, 10 Sep +1,206, 21 Oct +4,051 and 2 Dec 2026
  -2,726 for a fault after 15:25.
  **After deploying it, bring the prices in again** (on the Mac: `bash ~/Trading/optiondesk/deploy/send-prices.command`): the
  recorded days are then read again, 44 on 30 Dec. Until then those days stay left out; stored runs have to be asked for again.
- B-14 (#37): `optiondesk.backtest.results` works out a run's figures: net after charges, wins, losses, the deepest fall, Sortino, Calmar,
  by year, month, weekday, days to expiry, re-entries and event days. Margins are still missing (B-13).
- B-18 (#41), B-02 (#25): the **Backtests** page (`/runs`): ask for many days with any settings, watch the progress, stop it, and read
  the result with its chart, groups and days. A process of its own works them off one at a time, at low priority, and goes on where
  it was after a restart. Each run keeps its settings, the version of the prices and of the app.
- B-15 (#38): the **Backtest of a day** page (`/backtest`): what the straddle did that day, trade by trade with the reason, its result
  after charges, the chart with every sale and purchase, what in it is a guess, and a file of the trades. From a run it uses that run's settings.
- B-11 (#34): the day filters: India VIX's band and jump, the opening gap, scheduled events. Each day left alone says why; a number that
  is not there keeps the strategy out.
- B-09 (#32): only days whose prices were checked are traded; not those with a wrong price of its own options or of the index up to the exit, nor those
  with more than 5 minutes in which a stop could not be seen. Every day left alone is listed with its reason.
- B-05 (#28): tests that change every price from some minute on and expect every earlier trade, stop and strike to stay the same.

## Price history (29 Dec 2026)
- F-08 (#8): `optiondesk.prices.store` keeps 1-minute bars in Parquet files, one per day, source and (for options) expiry,
  read with DuckDB. A bar is known only at its end (`as_of`), every bar keeps its source, and a reader can ask for one source
  only. Which source wins when two have the same minute is in `src/optiondesk/settings.toml`, the file for our own choices
  (not market rules).
- F-09a (#9): `python -m optiondesk.prices import <incoming> <store>` brings the owner's TrueData files in: the index, India VIX,
  the near future and NIFTY options. Run on the real files on 29 Dec: 57.9 million option bars, 500 trading days, 15 Oct 2024 to
  21 Oct 2026, no bar twice, 80 samples equal to their raw files. TrueData has no minutes before 15 Oct 2024, and its last day
  is 21 Oct, not 22 Oct as #9 says. Bank Nifty's index is left for later (NIFTY only).

- F-09b (#10): Zerodha's minutes and the 1-second recordings come in too, the recordings made into minutes. Run on the real files:
  4 expiries of Zerodha candles and 45 recorded days, 27 Oct to 29 Dec 2026; the samples equal a second calculation.
- F-10 (#11): `optiondesk.prices.quality` checks every day after an import and keeps a report per day (`dq/NIFTY/<day>.json`). On
  the owner's prices, 547 days from 15 Oct 2024 to 29 Dec 2026: 509 complete, 34 thin, 3 missing (22, 23 and 26 Oct 2026, between
  TrueData's end and the first recording), 1 whose hours are not known (Muhurat, 8 Nov 2026). 30 of the thin days only lack prices
  after 15:30, where the recorder stops and Zerodha's candles were not on the Mac; the others are short outages of TrueData.
  **To repeat:** this run was made before the last checks were added (spikes, prices that do not fit the other strikes, a hole at
  the money), so a few of the 509 may turn out thin.
- The tester's cases (`tests/unit/test_price_*_more.py`, 29 Dec) count 14 real calendar days a second time in plain Python, draw random
  recordings, stop imports half way and feed damaged files. Mended because of them: an index price of 0 stopped every later check, a
  second recorded twice stopped the import, a second folder of an expiry replaced the first, and running the import again could
  take the files away from one that was still going.
- F-11 (#12): the **Price history** page (`/data`) shows each day as complete, thin or missing, a month at a time, and one day in
  words; `/api/data/coverage` gives the same as JSON. The Mac sends the raw files with `deploy/send-prices.command`, the server brings
  them in with `deploy/prices.sh import` (in the image of the running version, without network); the app can only read them. Not
  on staging yet.
- F-20 (#193): the **Straddle chart** page (`/straddle`): pick a day and a time, and see the call, the put and both together from
  then on, with NIFTY below, what one lot made without stops, and its charges. The strike is the one at the money by the last index
  price known at that time; a minute nobody traded in is a gap. CI's test environment now brings in made-up prices
  (`tests/raw_prices.py`) with the app's own import, and the browser tests run on them. Not on staging yet.
- The same run compared the market rules with real prices: every one of the 547 days the calendar calls open has prices and no
  other day has any; the 111 expiries worked out by F-04 are exactly the 111 expiries of the TrueData files; no contract traded
  after its expiry; options stop at 15:30, from 3 Aug at 15:40 and on 7 Dec at 15:45.
- Known limits: TrueData's minute highs and lows are narrower than Zerodha's in two of three minutes where both exist, so a stop
  touched inside a minute can be missed in the two years that only TrueData covers. The strikes a day should have come from the
  strike step, not from a list of the contracts that existed (F-07, #7).

## Market rules (27 Dec 2026)
- F-16 (#48): `optiondesk.events` knows the days of RBI policy decisions and Union Budgets, 1 Oct 2024 to 31 Jan 2027, each with its
  source. Outside that time it raises. **To add:** the 2027 Budget once its day is announced, and the RBI's dates from April 2027.
- 29 Dec: `0.1.0-rc.3` runs on staging, with the Market rules page; the owner checked it on his iPhone.
- 29 Dec: the hours of F-03 agree with the owner's own recordings. The index stood still from 15:15 on 27 Nov, 30 Nov, 3 and
  4 Dec and moved until 15:30 on 7, 8, 9, 28 and 29 Dec; Zerodha's option candles end at 15:39 up to 4 Dec, also for the contract
  that expired on 1 Dec, and at 15:44 on 7 Dec. Not seen yet: an expiring contract stopping at 15:30 (the recorder itself
  stops at 15:30 and the Mac has no Zerodha candles after 7 Dec).
- F-01a (#1): `optiondesk.rules` reads rules by trade date, or by contract and trade date, from CSV tables with a source on
  every row; a missing rule raises, nothing is guessed. The tables live in the package (`src/optiondesk/reference_data/rules/`,
  not `reference/rules/`), so the image carries exactly the version it was tested with.
- F-03 (#3): `optiondesk.calendar`, NSE only: trading days 2023-2027, special sessions and session times. A year without a
  holiday list raises (2028 is not in yet). Muhurat on 29 Oct 2027 has no times yet: that day is a plain holiday until NSE gives them. Not confirmed, so they raise: cash-market times on 18 May 2024 and 8 Nov 2026.
  Rows still resting on a news or broker page, not an NSE circular: 22 Jan 2024, most special-session times and the closing
  auction. Normal hours before 2026 cite a 2026 circular. Zerodha's F&O square-off (15:26) starts on 3 Aug 2026 and the
  one for shares (15:25) on 7 Dec 2026: from August to then it closed shares in the auction earlier. BSE is not in yet (needed for Sensex), so #3 stays open for it. The days
  are still to be compared with stored prices (price history, #8-#12).
- 29 Dec 2026, F-03 corrected: NSE's times changed on **7 Dec 2026** and the first table missed it. F&O now trades to
  15:45, index contracts to 15:30 on their expiry day; the closing auction is 15:30-15:40 (was 15:15-15:35). Nothing had
  used the wrong rows yet. Anything that prices, fills or records a contract asks `calendar.contract_close`. When a rule is looked up, look for changes *after* the newest one found as well.
- F-04 (#4): `optiondesk.expiries` works out NIFTY's weekly and monthly expiry dates, 2023 to 2027, moved for holidays. The
  dates are worked out, not read from the exchange; comparing them with real option files comes with price history. From
  3 Oct 2027 the usual 90-day look ahead raises until NSE's 2028 list is added (it comes in December): ask for fewer days.
  Bank Nifty and Sensex have no rows yet, so they raise; #4 stays open for them.
- F-02a (#2): `optiondesk.contracts` gives NIFTY's lot size (by contract and trade date), strike step (50, weekly and
  monthly contracts) and freeze quantity (units in one order) from 2023. Every row cites an NSE circular; the golden file
  holds the circulars' values. The 30 Jan 2025 monthly kept lot 25 to its expiry (NSE/FAOP/64625); issue #2 first said it
  changed. The strike step before 23 June 2023 rests on that day's circular. Not compared with NSE's daily contract files, which this workspace cannot reach.
- F-05 (#5): `optiondesk.charges` works out what a NIFTY option order, or a position held to expiry, costs at Zerodha from
  2023, in paise per order. Not checked against a contract note yet (AC4: the owner's notes are needed), so #5 stays open.
  A note rounds STT and stamp duty to whole rupees; when and per what is to be learnt from the notes. Assumed for all of
  2023-2026 because the page gives no start date: brokerage of Rs 20 per order and per expired, exercised or assigned
  contract, GST, SEBI fee and stamp duty at today's rates. Sensex (BFO) has no rates yet and raises.
- F-19 (#185): **Market rules** page (`/rules`, behind the sign-in): pick a day and see hours, the next six expiries, lot,
  order limit, charges and the source of each. It says when each group of rules was last checked
  (`reference_data/checked.csv`: move a date only after checking that group, also for changes announced for later) and
  warns from 15 days after it, so all four need a check before 13 Jan 2027. The environment bar now stays on screen while a page
  scrolls.

## Phone access and sign-in (27 Dec 2026)
- 27 Dec: `0.1.0-rc.2` runs on staging. The owner added his iPhone and signed in (TC-B-19-31, first part).
- B-19 (#42), the first product function: `src/optiondesk/auth` (passkeys, sessions, links, limits, in Postgres) and the
  sign-in, add-device and first pages. Everything is closed unless listed in `OPEN` (`web/app.py`).
- Server: a Caddy container is the only public door (443). `deploy/passkey.sh` adds, lists and removes devices.
- Tests: `tests/unit/test_sign_in.py` (on Postgres), `tests/e2e/test_sign_in_browser.py` (Chrome with a virtual passkey),
  `tests/server/client.py` (through the deployed web server in `staging-sim`). Not automated: a real Let's Encrypt
  certificate and its renewal (TC-B-19-25), Face ID on an iPhone (31), the real firewall (32).
- Next in the owner's order: market rules (#1-#5), price history (#8-#12), straddle price chart, backtest, paper.

## Sprint 0 progress (2 Dec 2026)
- PRs #23 and #161 merged. Sprint-0 PBIs #15–#21 in Ready; #22 (/plan-sprint) being fixed after review.
- S0-04 (#18) in review: `optiondesk.env` (dev/test/staging/live; live only from a root-owned /etc/optiondesk/env),
  `optiondesk.broker.gateway` (every login, token, order and GTT call refused outside live), CI scan that only the
  gateway may touch `kiteconnect` or broker hosts, and a minimal web app with /health, /version and the not-live bar.
- Known limit: the CI scan is static and cannot see strings built at runtime (join, format, config). The backstop is
  the runtime SDK block and keeping `kiteconnect` and Kite credentials off non-live hosts (broker adapter PBI, v1.0).

## Staging (10 Dec 2026)
- S0-06 (#20): `deploy/provision.sh` (staging only; root-owned env file; refuses any KITE_*; broker egress block on
  the host and for containers, refreshed every 10 min) and `deploy/deploy.sh` (deploy by digest; smoke: health,
  version, broker guard, no KITE_*, broker unreachable; rollback, or nothing left on a first deploy). CI job
  `staging-sim` provisions the runner as staging and proves deploy, rollback and first-deploy cleanup.
- 27 Dec: PRs #162-#164, #166-#168, #170 and #171 combined in one pull request. The owner chose a new server for staging.
- 27 Dec: the staging server exists (Lightsail, its own instance) and runs `0.1.0-rc.1`, the first release; the smoke check
  passed. The owner checked the broker block after a restart. AC5 (static IP not whitelisted at Kite)
  is a manual check, to be recorded here.

## Release images and test environment (10 Dec 2026)
- S0-05 (#19): `Dockerfile` (non-root, no broker SDK), `.github/workflows/release.yml` and `tools/release.py`.
  An rc tag on a green `main` commit builds once, checks `/version`, pushes `:X.Y.Z-rc.N` and `:sha-<commit>`; the
  final tag re-labels that image (same digest). Every PR now builds the image and checks `/version` (CI job `test-env`).
- First real run: `v0.1.0-rc.1` on 27 Dec 2026.
- S0-03 (#17): every PR now runs a throwaway test environment (`deploy/compose.yaml`: the PR's image + Postgres,
  `OD_ENV=test`), waits at most 120 s for `/health`, runs `tests/e2e`, keeps the logs as an artifact and removes the
  containers and volumes. A `KITE_*` variable in the job or the container fails the check.

## Backlog (1 Dec 2026)
- The product now revolves around the intraday short NIFTY straddle with re-entries (`docs/STRATEGY.md`).
- 157 PBIs cover all 208 requirement IDs of v1.1: sprint 0 (8), v0.1 price the straddle (19), v0.2 backtest it (22),
  v0.3 tune it (15), v0.4 paper-trade it (29), v1.0 trade it live (37), v1.x beyond the straddle (27).
- The 135 new PBIs (drafts in `backlog/drafts/`, split by `tools/split_drafts.py`) had one backlog-reviewer round per
  release; every fix was applied. Their second round and test cases come at release refinement (rolling wave).

## Sprint 0 — delivery setup (started 30 Nov 2026)
- Repo bootstrapped: delivery docs, issue and PR templates, backlog-reviewer and test-designer agents, CI checks
  (secrets, PR title, lint, tests, traceability), 22 seed PBIs (8 sprint 0, 14 for v0.1 Foundations), refined over two backlog-reviewer rounds.
- Bootstrapped ahead of its PBI: the CI checks of S0-02 (file-name secret scan, PR title, lint, types, tests,
  traceability). 10 Dec, S0-02 (#16): content scan from `tools/secret_patterns.txt` (broker secrets and tokens, PEM
  headers, GitHub and AWS keys) and real server addresses, each named by file and line without the value; `--strict`
  traceability also refuses malformed test case IDs.
- 1 Dec: bootstrap pushed (c5d726f, CI green); 157 PBIs filed as issues (#1–#22 on 1 Dec morning, the rest in PR for #21; `backlog/issue-map.json`); the seeding
  script now uses GitHub's REST API.
- Nothing runs on any server yet. No staging server yet (PBI S0-06). No product code yet.
- Next: owner moves sprint-0 PBIs to Ready; S0-04 (environment guard) first.
- 10 Dec: S0-01 (#15) tests the house rules (CLAUDE.md, DELIVERY.md headings, the six 30 Nov decisions). `main`
  is not protected yet: the owner runs the commands in DELIVERY.md "Protecting main".
- 10 Dec: S0-07 (#21): `/refine` moved to GitHub REST, takes issue numbers, posts exactly one verdict comment per
  issue and never touches `status:ready`; structural tests for the two agents and the command.
