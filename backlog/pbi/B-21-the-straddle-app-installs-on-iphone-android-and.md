---
key: B-21
title: "The straddle app installs on iPhone, Android and desktop, with Indian money and exchange time"
type: story
epic: App
release: v0.2
risk: r0
size: M
requirements: [UX-01, UX-05]
reviewers: [ui-reviewer]
review: round 1 fixes applied; round 2 with test-designer at release refinement
depends: []
---
## Story
As the straddle trader, I want one installable app on my phone and laptop that shows rupees as ₹1,25,000 and times in IST, so that I read straddle numbers at a glance.

## Acceptance criteria
- AC1 Given iPhone Safari or Android Chrome, When I add the app to the home screen, Then it opens full screen with the app icon.
- AC2 Given any amount, When it is shown, Then it uses lakh/crore grouping, a ▲/▼ sign and colour, never colour alone.
- AC3 Given any time, When it is shown, Then it is in IST by default, with a setting for device time.

## Test cases
Written by test-designer when release v0.2 is refined. Expected levels: e2e.
