---
key: B-18
title: "Long straddle backtests run as background jobs that never slow trading"
type: story
epic: Research
release: v0.2
risk: r1
size: M
requirements: [BT-18, NFR-03, NFR-07]
reviewers: [backtest-auditor]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-10]
---
## Story
As the straddle researcher, I want long backtests queued as resumable jobs with progress, cancel and the reason they stopped, so that research runs in the evening without touching live work.

## Acceptance criteria
- AC1 Given queued jobs, When one runs, Then it shows its queue place and progress by day, can be cancelled or deleted, and on failure says why it stopped.
- AC2 Given a job interrupted by a restart, When the worker comes back, Then it resumes from the last finished day.
- AC3 Given a job running, When paper or live processes run, Then the job runs at lower CPU priority in a separate process with a memory cap.
- AC4 Given two years of 1-minute NIFTY options, When one straddle backtest runs on the server, Then it finishes in under 10 minutes (measured and reported).

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: unit, e2e.
