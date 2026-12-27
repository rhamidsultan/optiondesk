# optiondesk — guide for every Claude session

Index-options trading platform (NIFTY, BANKNIFTY, FINNIFTY, SENSEX): data, backtest, paper and guarded live,
built in one-week sprints. Read `docs/DELIVERY.md` and `docs/STATUS.md` before changing anything.

## House rules
1. **Only Ready PBIs are built.** A PBI is Ready when the owner (Hamid) has moved it to Ready on the board.
   Never move a card to Ready yourself.
2. **One PBI = one branch `pbi/<issue>-<slug>` = one pull request.** Never push to `main`. The PR title ends
   with `(#<issue>)`; commits follow Conventional Commits naming the PBI. Hamid merges.
3. **Tests first.** Every acceptance criterion has a test case (test-designer) before code. Automated tests carry
   `@pytest.mark.req("<ID>")` and `@pytest.mark.tc("<TC ID>")`.
4. **Risk class decides the reviewers** (`docs/DELIVERY.md`). r3 (orders, stops, reconciliation, risk limits, kill
   switch, broker login) needs order-execution-reviewer PASS before merge.
5. **Only `OD_ENV=live` may log in to the broker or send an order.** All broker calls go through
   `optiondesk.broker.gateway`; nothing else imports `kiteconnect`.
6. **No market rule in code.** Lot sizes, expiries, holidays, session times, charges and broker limits come from
   the dated reference tables (MKT-01, non-negotiable).
7. **Never commit secrets, tokens, Kite keys, account data, server addresses or market data.** Placeholders only
   (`<your-ip-with-dashes>.sslip.io`, `203-0-113-10.sslip.io` in tests). CI fails if any appear.
8. Update `docs/STATUS.md` in the PR when what runs or what is covered changes; add a dated line to
   `docs/DECISIONS.md` for each choice Hamid makes.
9. Hamid reads on an iPhone in the day and uses the Mac in the evening: short replies, exact commands.

## Layout
| Path | What |
| --- | --- |
| `backlog/pbi/` | Seed PBIs (source for GitHub issues; the issues are the live backlog) |
| `docs/` | Delivery process, status, decisions, retro, requirement IDs |
| `.claude/agents/` | backlog-reviewer, test-designer before the build; functional-reviewer, tester and, for screens, ui-reviewer after it (+ specialist reviewers as they are added) |
| `.claude/commands/` | /refine, /plan-sprint, /check-pr, /release-candidate |
| `tools/` | CI checks: secrets, PR title, traceability; backlog seeding |
| `src/optiondesk/` | Product code (from the first Ready PBIs) |
