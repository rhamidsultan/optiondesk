# How optiondesk is delivered

Full plan: https://claude.ai/artifact/RcBPYSg8QBvDq99UMzYzgH (agile delivery plan, 30 Nov 2026).
Environment safety: https://claude.ai/artifact/TyLhRN6ai3nBoVrFS5CuU5.

## Roles
- **Owner (Hamid):** orders the backlog, moves PBIs to Ready, merges PRs, accepts the sprint on staging, promotes to live.
- **Claude (main session):** drafts PBIs, plans sprints, builds on branches, opens PRs, posts the daily status. Never merges, promotes, or moves its own PBI to Ready.
- **backlog-reviewer / test-designer:** fresh-context agents in `.claude/agents/`, before the build.
- **functional-reviewer** (business analyst: is the result complete?) **/ tester** (writes and runs the test scripts, tries to
  break it): fresh-context agents on the finished pull request (`/check-pr`).
- **Specialist reviewers** by risk class: order-execution-reviewer, backtest-auditor, data-reviewer, ui-reviewer, security-reviewer, risk-guard.

## Life of a PBI
New → Refining (backlog-reviewer; max 2 rounds, then owner) → test cases (test-designer) → **owner** moves to Ready
→ Sprint → In progress (branch `pbi/<n>-<slug>`) → In review (PR: CI + test environment + specialist review)
→ owner merges → On staging (release candidate) → accepted in sprint review → Live (owner promotes).

## Definition of Ready
- [ ] Story names a user, an action and a reason
- [ ] Every acceptance criterion is Given/When/Then and can fail
- [ ] Requirement IDs listed (from `docs/requirements-ids.txt`); NN marked
- [ ] Risk class set, and the reviewers it needs named
- [ ] Size S or M (at most 3 evenings); larger items split
- [ ] Dependencies done or in the same sprint
- [ ] backlog-reviewer verdict READY; test cases written
- [ ] Owner moved it to Ready

## Definition of Done
- [ ] Every acceptance criterion has a passing automated test, or a manual test case run and recorded
- [ ] CI green, including end-to-end tests in the test environment
- [ ] functional-reviewer COMPLETE and tester PASS
- [ ] ui-reviewer PASS if anything the user sees changed, in every risk class
- [ ] Reviewer verdicts for the risk class PASS; findings fixed or turned into PBIs
- [ ] `docs/STATUS.md` updated; owner choices in `docs/DECISIONS.md`
- [ ] In the release candidate on staging, with no unexplained replay difference
- [ ] Accepted by the owner in the sprint review

## Risk classes
| Class | Covers | Needs |
| --- | --- | --- |
| r0 | Text, layout | Unit or UI test |
| r1 | Research, backtests, data, market rules | Golden or unit tests; backtest-auditor or data-reviewer |
| r2 | Paper, alerts, monitoring | End-to-end test; one staging replay day |
| r3 | Orders, stops, reconciliation, risk limits, kill switch, broker login | Failure-path tests for every failure named; order-execution-reviewer PASS; one staging market day; live smoke the first time |

## Environments and gates
| Env | Where | Entered | Exit gate |
| --- | --- | --- | --- |
| dev | Mac / cloud session, PBI branch | Work starts | PR opened, test cases automated |
| test | Built on the CI runner per PR, thrown away | PR opened/updated | All green, reviewer PASS, owner merges |
| staging | Lightsail, never whitelisted, no Kite key | Release candidate tag (Friday) | No unexplained replay difference; owner accepts |
| live | Whitelisted server | Owner promotes the accepted version | 2-minute self-check passes, else roll back |

Only `OD_ENV=live` can log in to the broker or send an order (PBI S0-04). The same image runs in test, staging and live.

## Versions
Trunk-based; `main` protected. Conventional Commits naming the PBI (`fix(rules): ... (#12)`), squash merge.
Semantic versions; `0.x` until the live gate. Friday: `vX.Y.0-rc.N`; accepted: `vX.Y.0` on the same commit.

### Protecting main (owner, once; PBI S0-01 AC4)
Claude sessions cannot change repo settings, so the owner runs this on the Mac:

```sh
gh api -X PUT repos/rhamidsultan/optiondesk/branches/main/protection --input - <<'EOF'
{"required_status_checks": {"strict": true, "contexts": ["checks", "test-env", "staging-sim"]},
 "enforce_admins": true,
 "required_pull_request_reviews": {"required_approving_review_count": 0},
 "required_linear_history": true, "allow_force_pushes": false, "allow_deletions": false,
 "restrictions": null}
EOF
gh api -X PATCH repos/rhamidsultan/optiondesk -F allow_squash_merge=true -F allow_merge_commit=false \
  -F allow_rebase_merge=false -F delete_branch_on_merge=true
```

Manual checks: TC-S0-01-2 `git push origin main` from a clone is refused; TC-S0-01-5
`gh api repos/rhamidsultan/optiondesk/branches/main/protection --jq .enforce_admins.enabled` prints `true`.
Record both in the PR.

## Sprint
One week, Sunday–Saturday (Qatar time). Sunday planning · daily status · Tue/Thu refinement · Friday release
candidate · Saturday review on staging + retro (`docs/RETRO.md`) · promote Saturday/Sunday.
