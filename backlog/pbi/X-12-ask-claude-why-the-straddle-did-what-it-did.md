---
key: X-12
title: "Ask Claude why the straddle did what it did"
type: story
epic: Journal
release: v1.x
risk: r1
size: M
requirements: [MON-15, USR-01]
nn: true
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [P-17, B-15, B-20]
---
## Story
As the straddle trader, I want to ask why the straddle entered, stopped, re-entered or skipped a day and get an answer from the logs, so that I understand a day without reading logs.

## Acceptance criteria
- AC1 Given a question about a day or a cycle, When it is answered, Then the answer cites the log lines it used.
- AC2 Given the assistant, When it runs, Then it has no tool that can place, modify or cancel orders.
- AC3 Given the prompt, When it is built, Then it holds only the asking user's log lines, with keys, tokens and client ID removed.
- AC4 Given the logs lack the answer, When asked, Then it replies "not in the logs".

## Test cases
Written by test-designer when release v1.x is refined. Expected levels: unit.
