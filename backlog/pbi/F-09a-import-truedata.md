---
key: F-09a
title: Import TrueData minute history (spot/VIX/futures from 2023, options as far back as TrueData has them, to Oct 2026)
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-01, DATA-03]
reviewers: [data-reviewer]
review: fixed after round 2; owner to confirm
depends: [F-08, F-04, F-10]
---
## Story
As a researcher, I want our TrueData history in the bar store with its source,
so that v0.2's backtests start with 2023–2026 real option prices.

## Acceptance criteria
- AC1 Given the TrueData minute files on the Mac, When the importer runs, Then NIFTY and BANKNIFTY spot, India VIX and near-month futures from 2023-01-02, and option bars from the earliest date in the TrueData option files (recorded in the import log), to 2026-10-22 are in the store with `source=truedata`.
- AC2 Given a file already imported, When the import runs again, Then nothing changes (idempotent by file hash).
- AC3 Given 20 (instrument, minute) samples per file type chosen with seed 42, When compared with the raw files, Then all match exactly.
- AC4 Given the import ends, When F-10's check runs on the imported days, Then its report is saved with the import log.

## Out of scope
Buying more vendor history (open question in the requirements).

## Test cases
- TC-F-09a-1 (AC1, integration on the Mac data) Coverage shows spot, VIX and futures from 2023-01-02 and NIFTY options from the logged earliest date, all to 2026-10-22.
- TC-F-09a-2 (AC2, unit) Second import of a fixture writes nothing.
- TC-F-09a-3 (AC3, unit) Seeded sample comparison on fixtures.
- TC-F-09a-4 (AC4, unit) Import log references the saved DQ report.

## Changed when built (29 Dec 2026)
- The option files begin on 15 Oct 2024 and end on 21 Oct 2026; the futures, NIFTY and India VIX begin where their files begin.
- Bank Nifty is left out: NIFTY only until it is live (Hamid, 28 Dec).
