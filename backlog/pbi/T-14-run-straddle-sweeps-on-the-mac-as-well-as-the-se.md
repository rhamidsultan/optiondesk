---
key: T-14
title: "Run straddle sweeps on the Mac as well as the server"
type: story
epic: Research
release: v0.3
risk: r1
size: M
requirements: [BT-20]
reviewers: [security-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [B-02, B-18]
---
## Story
As the straddle researcher, I want a helper on my Mac that pulls backtest jobs and sends results back, so that big sweeps use the Mac's cores.

## Acceptance criteria
- AC1 Given the helper signed in with a device key, When jobs are queued as "Mac", Then it pulls them, runs them and uploads results tied to the same spec, data and engine versions.
- AC2 Given a Mac run, When its result is shown, Then the data fingerprint and engine commit are shown, and a mismatch with the server's is flagged.
- AC3 Given the helper, When it runs, Then it uses a clean checkout pinned to the deployed commit, never the working tree.
- AC4 Given the helper, When it starts with OD_ENV other than dev, or its device key asks for anything but job pull and upload, Then it refuses.
- AC5 Given a pulled job whose Mac stops for settings.job_lease_min, When the lease expires, Then the job is requeued once and no result is double-counted.

## Test cases
Written by test-designer when release v0.3 is refined. Expected levels: e2e.
