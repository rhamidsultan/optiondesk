---
key: L-06
title: "Straddle entries and re-entries go as limit orders that chase for a limited time"
type: story
epic: Orders
release: v1.0
risk: r3
size: M
requirements: [OMS-02, REG-05]
reviewers: [order-execution-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: [L-05]
---
## Story
As the straddle trader, I want each leg sold with a limit order at the bid, re-priced in small steps for a limited time, so that I get filled without selling at any price.

## Acceptance criteria
- AC1 Given an entry or re-entry, When it is sent, Then it is a LIMIT at the bid, re-priced every settings.chase_step_s for at most settings.chase_s, up to max(settings.chase_pct, 3 ticks) from the first price.
- AC2 Given the chase ends unfilled, When the leg is not filled, Then the order is cancelled, the cancel confirmed, and the leg handled per L-07.
- AC3 Given any order, When it is built, Then it is never MARKET and never SL-M.
- AC4 Given no bid, or a quote older than settings.stale_s, When an entry is due, Then no order is sent and the reason is logged.
- AC5 Given a working entry or re-entry, When the day limit, exit time, kill switch or last_entry_time arrives, Then it is cancelled (confirmed); any fill is protected (L-08) and exited (L-13b).
- AC6 Given a restart mid-chase, When the service starts, Then the working order is resolved by tag (L-04) before any new price is sent.

## Test cases
Written by test-designer when release v1.0 is refined. Expected levels: failure-path.
