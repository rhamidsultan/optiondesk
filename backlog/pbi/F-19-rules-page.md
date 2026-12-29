---
key: F-19
title: See the market rules of a day on the phone
type: story
epic: Market rules
release: v0.1
risk: r1
size: S
requirements: [MKT-01, MKT-03, MKT-04, MKT-05, MKT-11]
reviewers: [ui-reviewer, functional-reviewer, tester]
review: drafted 29 Dec 2026 after the owner agreed to a page to look the rules up; owner to confirm
depends: [F-02, F-03, F-04, F-05, B-19]
---
## Story
As the owner, I want to pick a day on my phone and see NIFTY's trading hours, expiries, lot size, order limit and charges
for it, so that I can check what the app will use before any result or order depends on it.

## Acceptance criteria
- AC1 Given a signed-in device, When "Market rules" is opened from the start page, Then it shows, for NIFTY and for today's date in India: whether NSE trades; the option and index hours, on an expiry day when the expiring contracts stop, any closing auction and Zerodha's square-off time; the next six expiries, each weekly or monthly with its lot size; the strike step; the most units in one order, also in whole lots of the nearest expiry; the charge rates; and what one lot at ₹100 costs to sell, to buy and to sell and buy back.
- AC2 Given the page, When another day is chosen, or the previous or next trading day is tapped, Then every value is the one valid on that day.
- AC3 Given a day on which NSE is closed, When it is shown, Then the page says so with the reason (weekend, or the holiday's name) and names the next trading day.
- AC4 Given an expiry that a holiday moved, When it is listed, Then the page says from which day.
- AC5 Given a value that is not in the rule tables, When the page is shown, Then it says "Not known" in that place and never shows a neighbouring value; a day outside the years covered says which years are.
- AC6 Given any value, When "Sources" is opened, Then its source is named, and a start date that is only assumed is marked as assumed.
- AC7 Given the page, Then it says on which day each group of rules (hours; holidays and expiry days; lot size and order limit; charges) was last checked; from 15 days after that day it warns, naming the group; a day after today says that NSE can still change the rules.
- AC8 Given a device that is not signed in, When the page is opened, Then the sign-in page is shown and no rule; given a date that is not a date, Then the page asks for one and does not repeat the text.

## Test cases
Written by test-designer on 29 Dec 2026 from the criteria and the tables. "Unit" is the page for a fixed today, 29 Dec 2026.
- TC-F-19-1 (AC1, unit) 29 Dec 2026 in full: hours (15:45, expiring contracts 15:30), auction, 15:26, six expiries (25 Jan moved from 26 Jan), 1,800 units = 27 lots, rates, ₹36.09, ₹26.54 and ₹62.63 (each part rounded per order, as F-05 AC1 says).
- TC-F-19-2 (AC1, unit) 18:29:59 UTC is still 29 Dec in India, 18:30:00 is 30 Dec.
- TC-F-19-3 (AC1, AC2, unit) Lot and cost on both sides of 26 Apr 2024, 26 Dec 2024 and 30 Dec 2025.
- TC-F-19-4 (AC2, unit) Order limit on 1, 5 and 30 Oct and 2 Nov 2026.
- TC-F-19-5 (AC1, AC5, unit) Hours on 31 Jul and 3 Aug 2026; 15:26 square-off from 3 Aug 2026, not known before.
- TC-F-19-6 (AC4, unit) Moved expiries of Oct and Nov 2026; none moved around 28 Aug 2025.
- TC-F-19-7 (AC3, unit) Christmas, weekends, Republic Day, Diwali 2027: reason and next trading day.
- TC-F-19-8 (AC1, AC5, unit) Muhurat 2025 and 2026 (index hours not known), the split Saturday of 2 Mar 2024.
- TC-F-19-9 (AC2, unit) Where previous and next lead, across weekends, holidays and a Sunday session.
- TC-F-19-10 (AC5, unit) Before 2023, after 2027, and the first and last days covered.
- TC-F-19-11 (AC5, unit) One row removed: only what depends on it says "Not known".
- TC-F-19-12 (AC6, unit) Every value has its source; the assumed ones are marked.
- TC-F-19-13 (AC7, unit) No warning after 14 days, a warning after 15; the note on days to come.
- TC-F-19-14 (AC8, unit) Not signed in, or signed out by time: the sign-in page and nothing else.
- TC-F-19-15 (AC8, unit) Text that is not a date: asked again, never repeated.
- TC-F-19-16 (AC1, e2e) From the start page, at 320, 390 and 1440 px, light and dark: fits, bar visible, 44 px targets.
- TC-F-19-17 (AC2, AC3, e2e) Choose a day, step to the next and previous one, a closed day, the keyboard.
- TC-F-19-18 (AC8, e2e) After signing out, and when the sign-in ends, no rules are shown.

## Out of scope
Other indices; comparing with NSE (F-13, F-15); changing a rule.
