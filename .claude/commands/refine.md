Refine the backlog. PBI S0-07 (#21). GitHub REST only (`gh api`); GraphQL, `gh issue` and Projects are not available.
Arguments (optional): issue numbers, e.g. `/refine 30 31`. With none, every issue in step 1.

1. List the open issues to refine. The issue is the source of truth; `backlog/pbi/*.md` is only the seed.
   - With arguments: exactly those issues (`gh api repos/rhamidsultan/optiondesk/issues/<n>`); skip any that is closed
     or carries neither `status:new` nor `status:refining`, and say so.
   - Without: every open issue labelled `status:new` or `status:refining`, all pages
     (`gh api --paginate "repos/rhamidsultan/optiondesk/issues?state=open&labels=status:refining&per_page=100"`,
     then the same for `status:new`; drop pull requests, de-duplicate).
2. For each issue, run the `backlog-reviewer` agent in a fresh context on the issue's current title and body.
   - NEEDS CHANGES: apply the rewrite to the issue body (`gh api -X PATCH .../issues/<n> -F body=@file`), then run
     the reviewer once more on the new body. At most 2 rounds.
   - SPLIT: do not split on your own; the final verdict stays SPLIT with the parts, for the owner.
3. Post exactly **one** comment per issue for this run (`gh api .../issues/<n>/comments -F body=@file`), with the
   final verdict on its first line: `Reviewer: READY`, `Reviewer: NEEDS CHANGES` or `Reviewer: SPLIT`, then the failure
   lines, what was rewritten in round 1, and the parts (SPLIT). Never a second comment for the same run.
4. Labels, via `.../issues/<n>/labels`:
   - READY: run `test-designer` on the final body, put its table under "## Test cases" in the body, then replace
     `status:new`/`status:refining` with `status:ready-for-owner`.
   - NEEDS CHANGES after 2 rounds, or SPLIT: keep `status:refining`, add `needs-owner`.
5. Only the owner moves a PBI to Ready. Never add or remove `status:ready` or a `sprint:N` label, never close, reopen
   or retitle an issue, never change a milestone.
6. Post a 5-line summary: issues reviewed, counts by verdict, issues now `status:ready-for-owner`, issues marked
   `needs-owner`, and anything skipped.
