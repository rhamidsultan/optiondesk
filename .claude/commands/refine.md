Refine the backlog.

1. List open issues labelled `status:new` or `status:refining` (`gh issue list --label ...`).
2. Run the `backlog-reviewer` agent on them (fresh context). For each verdict, comment on the issue:
   `Reviewer: READY` / `NEEDS CHANGES` (failures + rewrite) / `SPLIT` (parts).
3. Apply NEEDS CHANGES rewrites to the issue body, set `status:refining`, and run the reviewer again (at most 2 rounds).
   After 2 rounds without READY, label `needs-owner` and comment the open question.
4. For READY issues, run `test-designer` and add its table under "Test cases"; label `status:ready-for-owner`.
5. Never move a card to Ready. Post a 5-line summary: counts by verdict and the issues waiting for the owner.
