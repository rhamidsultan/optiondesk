---
key: F-13
title: Daily rules check against the instrument master
type: story
epic: Market rules
release: v0.1
risk: r1
size: S
requirements: [MKT-02, MKT-01]
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-02, F-04, F-07, F-10]
---
## Story
As a researcher, I want each day's instrument master compared with the rule tables,
so that a rule change I missed shows up the same day instead of mis-sizing trades.

## Acceptance criteria
- AC1 Given a saved master whose lot size for a contract differs from `lot_size` for that contract's expiry, When the daily check runs, Then one `rules_mismatch` issue per index and expiry is written to `dq/<date>.json`.
- AC2 Given a master whose listed expiries within the next 90 days differ from `expiries(index, on=d, horizon_days=90)`, When the check runs, Then one `rules_mismatch` issue names each extra or missing expiry; master expiries more than 90 days out are ignored.
- AC3 Given a master that matches the tables, When the check runs, Then no `rules_mismatch` issue is written.

## Test cases
- TC-F-13-1 (AC1, unit) On 2026-01-16, a master with NIFTY lot 75 for the 2026-01-20 expiry → one issue.
- TC-F-13-2 (AC2, unit) A master with an extra NIFTY expiry → one issue naming it.
- TC-F-13-4 (AC2, unit) A master with a NIFTY expiry 200 days out, otherwise matching → no issue.
- TC-F-13-3 (AC3, unit) A matching master → no issue.
