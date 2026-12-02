Propose the next sprint (Sunday). PBI S0-08 (#22). GitHub REST only (`gh api`); GraphQL and Projects are not available.

1. Read the board through REST:
   - Ready: open issues labelled `status:ready` (`gh api "repos/rhamidsultan/optiondesk/issues?state=open&labels=status:ready&per_page=100"`).
   - Last sprint: the highest `sprint:N` label (`gh api repos/rhamidsultan/optiondesk/labels?per_page=100`), its issues,
     how many were closed, and any still open (carried back to the top, never half-done).
   - For each Ready issue: size (S = 1 evening, M = 3), risk class label, and "Depends on" from its body.
2. Propose:
   - a one-sentence sprint goal tied to the straddle's current release (docs/STRATEGY.md);
   - Ready issues whose sizes add up to at most 5 evenings, each dependency before its dependants, open dependencies
     outside the list excluded;
   - every r3 issue scheduled within the first 2 evenings (Sun–Mon), so its staging market day fits before Friday.
   Show it as a short table (issue, title, size, risk, evening). Change nothing yet.
3. Wait for the owner to cut, reorder or confirm. If they decline or don't answer, stop: no label, milestone, state or
   issue changes.
4. On confirmation: N = highest existing `sprint:` label + 1.
   - If any issue already carries `sprint:N`, stop and change nothing (a second run).
   - Create label `sprint:N` if missing; add it to exactly the confirmed issues.
   - Open one issue titled "Sprint N" with the goal, the table and the dates (Sun–Sat, Qatar time).
5. Post a 3-line summary: goal, issues, evenings planned.
