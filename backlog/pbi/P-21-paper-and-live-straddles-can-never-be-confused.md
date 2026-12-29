---
key: P-21
title: "Paper and live straddles can never be confused"
type: story
epic: Home
release: v0.4
risk: r2
size: M
requirements: [UX-02]
nn: true
reviewers: [ui-reviewer, order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [S0-04, P-03, P-12]
---
## Story
As the straddle trader, I want paper and live shown in different colours, labels and confirmations everywhere, with totals apart, so that I never act on the wrong one.

## Acceptance criteria
- AC1 Given any card, list or screen, When it shows a session, Then PAPER or LIVE is printed on it with its own colour.
- AC2 Given totals, When they are shown, Then paper and live are never summed together.
- AC3 Given any action on a live session, When it is started, Then its confirmation names LIVE and the broker client ID (masked).
- AC4 Given any alert, report or export, When it names a session, Then PAPER or LIVE is in its first line.

## Test cases
- TC-P-21-2 (AC1, unit) PAPER stands on every card and on a session's page; the day's sum counts paper sessions only.
