---
key: F-08
title: Columnar bar store, labelled by bar start, in exchange time
type: story
epic: Data
release: v0.1
risk: r1
size: M
requirements: [DATA-12, DATA-06, DATA-07, DATA-03]
reviewers: [data-reviewer, backtest-auditor]
review: READY (round 2)
depends: [S0-02]
---
## Story
As a researcher, I want bars stored in columnar files I can read for one instrument and date range,
so that backtests load only what they need and never use a price before it was known.

## Acceptance criteria
- AC1 Given bars for an instrument, When they are written, Then they land in Parquet partitioned by `segment/underlying/yyyy/mm/date` with columns `start` (timestamp, Asia/Kolkata), `open`, `high`, `low`, `close`, `volume`, `oi`, `source`.
- AC2 Given a bar, When it is read, Then `known_at` = `start` + bar length is available, and the reader can return only bars whose `known_at` ≤ a given time.
- AC3 Given a naive (zone-less) timestamp, When it is written, Then the write is refused; a zone-aware non-IST timestamp is converted to Asia/Kolkata.
- AC4 Given one instrument and 5 days in a store of 2 years, When they are read, Then only those 5 partitions are opened (checked through the reader's file list).
- AC5 Given two sources for the same bar, When both are written, Then both are kept, and the reader picks by `settings.source_order` (for example `[zerodha, truedata, from_1s]`), each returned bar keeping its `source`.

## Test cases
- TC-F-08-1 (AC1, unit) Round trip of 3 bars keeps values, zone and source.
- TC-F-08-2 (AC2, unit) `as_of(10:15)` excludes the 10:15 one-minute bar (known at 10:16).
- TC-F-08-3 (AC3, unit) Naive timestamp raises.
- TC-F-08-6 (AC3, unit) 03:45 UTC is stored as 09:15 IST.
- TC-F-08-4 (AC4, unit) Reader opens exactly 5 files.
- TC-F-08-5 (AC5, unit) Vendor and broker bars both stored; order `[zerodha, truedata]` returns the zerodha bar with its source.
