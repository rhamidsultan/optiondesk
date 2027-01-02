# Decisions

Newest first. One line per choice the owner makes.

**Waiting for Hamid** (the backtest works with the first of each until he decides):
- The opening gap: from the opening price, or from the price at the entry time as in Algo Lab?
- A stop inside a fast minute: at its own level plus ₹0.50, as his real stops of October were filled, or worse the further the price ran?
- A thin day (a few prices missing): used when its own two options are right, or always left out?
- A day on which it starts after the entry time: nothing is sold, or an entry until the last entry time as in Algo Lab?
- **Live prices for paper trading.** Only the live environment may log in to Zerodha, so staging needs another way:
  (a) the Algo Lab server passes on the prices it records anyway: a small program there reads its files and sends each minute to staging,
  nothing in Algo Lab changes, no second login, nothing to pay (Claude's advice; built, one double-click switches it on: #88); (b) a paid data feed such as TrueData's; (c) an
  environment of its own that logs in to Zerodha only to read prices.
- Scheduled events: only RBI decisions, Budgets and general elections, or major data (inflation, US Fed) too?

- 2027-01-02 — Backups go to the Mac, which fetches them: no new account, no cost, and a server that is broken into can neither open
  nor delete the ones on the Mac; prices are left out, their originals are there (Hamid, on leaving out prices: "fine") (Claude's proposal, to confirm by Hamid). A copy in the storage bucket comes with module 9.
- 2027-01-02 — Which contract is sold on expiry day is a setting of each session, never fixed in code (Hamid). It is `min_dte`: 0 = the
  expiring one, 1 = the next one.
- 2027-01-02 — Alerts go to Telegram, and healthchecks.io watches the server from outside (Claude's proposal; Hamid: "Telegram is fine"). The
  bot's key stays in a file on the server that only the alerts program can read.
  A sale or purchase older than 10 minutes is not sent; the result of a day is, up to 12 hours late; warnings always are.
- 2027-01-02 — **The app is built module by module after the build plan of 2 Jan 2027** (Hamid: "Proceed and build the full app module
  by module based on this architecture"): live on a server of its own, where only the trader sends orders; data store, backtest and
  paper on the research server; every part a program of its own. Each page is checked by the tester and the ui-reviewer. Two
  reviewers accepted the plan. AI suggests and never acts. For now it runs on his free AWS credit (Hamid).
- 2027-01-02 — Event days go on to 31 March 2027: the RBI decides on 5 February, and 1 February counts as Budget day although the
  day is not announced yet; when it is, the line is corrected (Claude; #223). The RBI's dates from April come in late March.
- 2027-01-02 — Paper sessions are compared only over days that all of them finished and that count; a day closed by hand stays
  in, because leaving it out could hide a bad day. Below 20 days the page says it is too early to choose (Claude, after Hamid's
  "Proceed with next"; he can change it; #217).
- 2027-01-02 — Comparing values of a setting comes next, sorted out by the deepest fall rather than the result: a smaller
  drawdown comes before profit (Hamid, 1 Jan 2027). Built on his "next" and his word of 29 Dec to go on (#215).
- 2026-12-30 — The app gets the look and the ways of the trading apps people know: tabs, a start page with everything at a
  glance, cards, green and red results (Hamid: "something like Zerodha or famous apps"; to be built without asking him first).
  Its own look, not a copy: own colours, IBM Plex Sans kept on the server, no brand of anybody (Claude; #213).
- 2026-12-30 — Busy expiry days count again (Hamid: "yes" to #211): a recorded volume below zero is read as the number the
  exchange sent, and what looks wrong only after the exit time no longer costs a day in the backtest.
- 2026-12-29 — Price history (function 3, #8-#12) goes ahead, NIFTY only (Hamid: "Proceed"). He opened his stored prices on
  the Mac for reading, to build and check it; they stay there and on his own servers, never in this repo.
- 2026-12-29 — Claude goes on through the next functions without waiting for a yes on each (Hamid: "cover as much as possible
  without waiting for my permission"). Pull requests still wait for his merge.
- 2026-12-29 — A day is judged on the index and 6 strikes on each side of the money, not 10: further in the money an option is
  not traded every minute, and nearly every day would look thin (Claude, from the real prices; Hamid can change it in
  `settings.toml`).
- 2026-12-29 — One wrong price, or an India VIX with holes, makes a complete day thin. A price is wrong when it breaks a limit
  chosen from his real prices, so that ordinary days stay clean: an option ₹5 below its worth, ₹20 away from the other strikes,
  a high or low ₹20 beyond its surroundings, options and index 50 points apart; each widens on days of big moves (Claude, after
  the data and functional reviews; in `settings.toml`).
- 2026-12-29 — Where two sources have the same minute, Zerodha's bar is used first, then TrueData's, then the one made from the
  1-second recordings; a backtest can ask for one source only (Claude, from comparing the stored files; Hamid can change it).
- 2026-12-29 — A page to look up the market rules of a day goes ahead, as F-19 (Hamid: "Proceed"). It closes function 2 for
  NIFTY, except the check of the charges against contract notes (#5).
- 2026-12-27 — Market rules are filled in for NIFTY only first; Bank Nifty and Sensex (and BSE's calendar) come later (Hamid).
- 2026-12-27 — A UI reviewer checks the screens against GUI best practice before each update (Hamid): `ui-reviewer`, required
  for every pull request that changes a screen and checked again before a version is cut.
- 2026-12-27 — First functions, in this order: phone access and sign-in, market rules, price history, straddle price chart,
  straddle backtest, paper trading (Hamid). Work on #42 started on his word in chat.
- 2026-12-27 — A device is added with a one-time link made on the server, not by email; sign-in lasts 12 hours
  (Claude, told to Hamid; he can change either).
- 2026-12-27 — A reviewer for functional completeness (like a business analyst) and tester agents that write test scripts and
  check all conditions (Hamid): `functional-reviewer`, `tester`, `docs/TEST_CONDITIONS.md`, `/check-pr`.
- 2026-12-27 — optiondesk is built from scratch, without Algo Lab code, on a **new Lightsail server** of its own; Algo Lab keeps running on its server untouched. Environments first, then one function at a time (Hamid). The open sprint-0 pull requests go in as one (Claude, by his merge).
- 2026-12-02 — GUI screens accepted as drafted (design canvas, 17 screens; map in docs/SCREENS.md) (Hamid).
- 2026-12-02 — Owner told Claude to merge #23 and #161, move the sprint-0 PBIs to Ready and start building; S0-04 first
  (Hamid, in chat). Claude still never merges an r3 PR without the required reviewer PASS.

- 2026-12-01 — The product revolves around one strategy, the intraday short NIFTY straddle with re-entries
  (`docs/STRATEGY.md`, from Algo Lab's `intraday_strangle` at offset 0). Releases are its stages: price, backtest,
  tune, paper, live; everything it does not need moves to v1.x "Beyond the straddle". All functions are kept (Hamid).
- 2026-12-01 — PBIs for the whole product are written now (replaces "MUST/NN first", 30 Nov) (Hamid).
- 2026-12-01 — Rolling wave: PBIs of later releases carry story and acceptance criteria; test-designer writes their
  test cases when their release is refined, before any reaches Ready (Claude, to confirm).
- 2026-12-01 — The straddle never holds overnight, so overnight GTT protection (OMS-08, OMS-22) and wings (OMS-03)
  move to v1.x (X-03, X-04) (Claude, to confirm).

- 2026-12-01 — Branch protection needs a PR and green `checks`, enforced for admins, with 0 required approvals: PRs are
  opened under the owner's own account, and GitHub does not let an author approve their own PR. The owner's merge is
  the approval (Claude, to confirm).
- 2026-12-01 — The board's columns are the `status:` labels until the owner creates the GitHub Project (Projects can
  only be made through GitHub's GraphQL API or the website, and this session can use neither).

- 2026-11-30 — Repo name `optiondesk`, public (free CI) (Hamid).
- 2026-11-30 — Backlog in GitHub Issues + a GitHub Project, not Azure Boards (Hamid, proposal 1).
- 2026-11-30 — Sprints are one week, Sunday to Saturday, Qatar time (Hamid, proposal 3).
- 2026-11-30 — Seed PBIs for MUST and NN requirements now; SHOULD/MAY when their release comes up (Hamid, proposal 4).
- 2026-11-30 — Only the owner moves a PBI to Ready, for every risk class (Hamid, proposal 5).
- 2026-11-30 — Algo Lab keeps trading, fixes only, until optiondesk passes the v1.0 live gate (Hamid, proposal 6).
- 2026-11-30 — Bootstrap: the first commit (docs, templates, agents, CI checks, seed backlog) goes to `main` directly,
  because there is no CI to gate it yet. Everything after goes through PRs.
