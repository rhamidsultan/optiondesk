Check a finished pull request before Hamid merges it. Argument: the pull request or PBI number.

Each agent runs with a fresh context: give it the PBI, its test cases and the branch, not your own opinion of the work.

1. The PBI must have test cases from `test-designer`. If not, run it first, on the PBI alone.
2. Run `functional-reviewer` and `tester` side by side, each in its own copy of the branch, with the reviewers the PBI's
   risk class needs (`docs/DELIVERY.md`). If the pull request changes anything under `src/optiondesk/web/` or a text the
   user sees, run `ui-reviewer` too, whatever the risk class.
3. Fix every **must** gap, every failure and every BLOCK; run the agent that found it again. After two rounds, stop and
   tell Hamid what is still open.
4. Post the verdicts with the commit in the pull request, and for r2 and r3 in `docs/reviews/<pr>.md`.
5. Tell Hamid in a few lines: ready to merge or not, what was found and fixed, what to try by hand on staging.

A pull request with only text needs none of this. The verdicts never replace Hamid's merge.
