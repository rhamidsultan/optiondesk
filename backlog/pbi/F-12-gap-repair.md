---
key: F-12
title: Gap repair after every close
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-17]
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-10, F-11, F-07, F-06, S0-04]
---
## Story
As a researcher, I want missing minutes back-filled from the broker after each close,
so that tomorrow's backtests use complete data, and a gap that can't be filled stays visible.

## Acceptance criteria
- AC1 Given today's check lists missing minutes, When the job runs at the F-03 session close plus `settings.backfill_delay_min`, Then it requests those minutes from the broker's history for each affected instrument and writes them with `source=zerodha_backfill`.
- AC2 Given minutes the broker also lacks, When the job ends, Then they stay listed as `unfilled` in the day's report and on the coverage API.
- AC3 Given the `history_rps` limit from F-06, When the job runs, Then no 1-second window holds more requests than that limit.
- AC4 Given the environment is not `live`, When the job runs, Then it uses recorded fixtures and makes zero gateway calls.
- AC5 Given a refusal, a timeout (over `settings.broker_timeout_s`) or a token error, When a request fails, Then it is retried twice; after a third failure those minutes stay `unfilled` with reason `broker_error` and a warning names the day.
- AC6 Given the job did not run on an expiry day, When it runs on a later day, Then that day's expired contracts are marked `unfilled` with reason `expired`, with no requests.

## Test cases
- TC-F-12-1 (AC1, unit) Fake gateway fills 4 of 5 gaps.
- TC-F-12-4 (AC2, unit) The unfilled minute appears on `/data/coverage` as `unfilled=1`.
- TC-F-12-2 (AC3, unit) 30 requests on a fake clock: at most 3 in any 1-second window; total at least 9 s.
- TC-F-12-3 (AC4, unit) Staging run: zero gateway calls.
- TC-F-12-5 (AC5, failure-path) Timeout → 3 attempts, then `broker_error` and one warning.
- TC-F-12-6 (AC6, unit) Expiry-day contracts, run one day late → `expired`, zero requests.
