---
key: S0-07
title: Backlog reviewer and test designer agents, with /refine
type: chore
epic: Delivery setup
release: sprint-0
risk: r0
size: S
requirements: []
reviewers: [owner]
review: fixed after round 2; owner to confirm
depends: [S0-01]
---
## Story
As the product owner, I want an independent agent to check every PBI and another to write its test cases,
so that only clear, testable, traceable PBIs reach Ready.

## Acceptance criteria
- AC1 Given `.claude/agents/backlog-reviewer.md`, When it reviews a PBI, Then it returns READY, NEEDS CHANGES (with a rewrite) or SPLIT (with the parts), and one line per failed check listed in that agent file.
- AC2 Given `.claude/agents/test-designer.md`, When it gets a PBI without code, Then it writes at least one test case per acceptance criterion, each with ID, criterion, level, setup and expected result.
- AC3 Given `/refine`, When it runs, Then every open GitHub issue labelled `status:new` or `status:refining` is reviewed and gets one comment with the verdict. The issue is the source of truth; `backlog/pbi/*.md` is only the seed.
- AC4 Given any agent, When a PBI's verdict is READY, Then the agent does not move the card to Ready (only the owner does).

## Test cases
- TC-S0-07-1 (AC1, manual) Reviewer on a PBI with "fast" in a criterion: NEEDS CHANGES naming that criterion.
- TC-S0-07-3 (AC2, manual) test-designer on F-11 gives at least 3 cases with all five fields.
- TC-S0-07-4 (AC3, manual) Two labelled issues → exactly two verdict comments.
- TC-S0-07-2 (AC4, manual) After /refine, no card changed column.
