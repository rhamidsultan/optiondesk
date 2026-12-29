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
- TC-B-18-1 (AC1, unit) The queue: places, progress, stopping, deleting, and a failed run that says why.
- TC-B-18-2 (AC2, unit) A run that broke off goes on after its last finished day and gives the same bytes as one without a break.
- TC-B-18-3 (AC3, unit) The worker is a process of its own, at low priority, with a limit on its memory; it is started again when it ends.
- TC-B-18-5 (AC1, e2e) At 320, 390 and 1440 px, light and dark: ask with changed settings, a refused setting, the result, a day of it, delete.

## Decided when built (30 Dec 2026)
- The runs are in Postgres, one row a day; the page is `/runs`. One run at a time, at most five wait.
- If prices come in or the app changes during a run, it starts again from its first day: one run never mixes two of either.
- A run that ends the worker three times in the same place has failed, so it does not hold the others up.
- AC4: about 0.35 s a day on made-up prices with the full range of strikes, on a busy two-core machine: some 3 minutes for two years.
  **Still to measure on staging with the real prices.**
