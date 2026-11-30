---
key: F-07
title: Instrument master saved every trading day before the broker replaces it
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-15, MKT-02]
reviewers: [data-reviewer]
review: READY (round 2)
depends: [S0-04, F-03]
---
## Story
As a researcher, I want the broker's full instrument list saved each trading morning,
so that expired contracts keep their tokens, strikes and lot sizes after the broker drops them.

## Acceptance criteria
- AC1 Given a trading day, When the morning job runs at `settings.master_fetch_time`, Then the NFO and BFO dumps are saved to `masters/<exchange>/<date>.parquet` with the time they were fetched.
- AC2 Given a master for that date already exists and passed validation, When the job runs again, Then it keeps the first copy and logs "already saved".
- AC3 Given a fetch fails, When the job ends, Then it retries 3 times, 5 minutes apart, and then raises a warning alert naming the day.
- AC4 Given a saved master, When `listed_strikes(index, expiry, on=d)` is called, Then it returns only strikes in that day's master.
- AC5 Given the environment is not `live`, When the job runs, Then it reads `fixtures/masters/<exchange>/<date>` and makes zero gateway calls.
- AC6 Given a dump that contains an expiry before today, or fewer rows than 80% of the previous saved day's, When it is fetched, Then it is not saved and counts as a failed attempt under AC3.
- AC7 Given a non-trading day, When the job is scheduled, Then it does nothing and logs "not a trading day".

## Test cases
- TC-F-07-1 (AC1, unit) Fake gateway dump is written with the expected columns and fetch time.
- TC-F-07-2 (AC2, unit) Second run leaves the file unchanged.
- TC-F-07-3 (AC3, failure-path) Three failures give one alert naming the day.
- TC-F-07-4 (AC4, unit) A strike absent from the master is not listed.
- TC-F-07-5 (AC5, unit) In staging: fixture read, zero gateway calls.
- TC-F-07-6 (AC6, failure-path) A stale dump (yesterday's expiry) and a truncated dump (70% rows) are not saved.
- TC-F-07-7 (AC7, unit) On a holiday, nothing written, log line present.
