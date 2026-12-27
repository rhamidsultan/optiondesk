---
key: B-19
title: Open staging on the phone and sign in with a passkey
type: story
epic: App
release: v0.1
risk: r2
size: M
requirements: [USR-02, SEC-03]
reviewers: [security-reviewer]
review: refined 27 Dec 2026 with backlog-reviewer; owner approved starting it first
depends: [S0-04, S0-06]
---
## Story
As the owner, I want to open optiondesk on my iPhone and sign in with Face ID (a passkey),
so that I can check every new function on my phone and nobody else can see it.

Moved from v0.2 to first place (owner, 27 Dec 2026). The one-time link to add a device is made on the server instead of
sent by email: no email service, no password for it, and only someone who already controls the server can make one.

## Acceptance criteria
- AC1 Given a registered passkey, When I sign in with Face ID or Touch ID, Then a session cookie (HttpOnly, Secure, SameSite=Strict) is set and stops working `OD_SESSION_HOURS` (default 12) after sign-in, also if the page stayed open. Given an unknown or removed passkey, a bad signature, a reused challenge or one older than 5 minutes, another site's origin, or no user verification, Then no session is made and the same message is shown for each.
- AC2 Given no passkey on a device, When `sudo deploy/passkey.sh add` runs on the server, Then it prints one link that adds one passkey. Finishing must happen within 15 minutes; a used, expired or replaced (a newer `add`) link is refused; opening it without finishing does not use it up; two uses at once add one passkey; its code never appears in a log.
- AC3 Given 10 failed sign-ins or link tries (counted together) from one address within 5 minutes, When any further try arrives from it, valid or not, Then it gets HTTP 429 until 15 minutes after the 10th failure, and that is logged once. The address is the one our web server saw; a client-sent `X-Forwarded-For` changes nothing. Another address, and sessions already open, are not affected.
- AC4 Given any request except `/health` and `/version`, When it did not come over HTTPS, its Host is not the app's address, or it is not GET or HEAD and its Origin is missing or different, Then it is refused and nothing changes.
- AC5 Given nobody is signed in, When any page or API except the sign-in and add-device pages, their files, `/health` and `/version` is opened, Then a page goes to sign-in and an API answers 401; neither shows data. If the database cannot be reached, both answer 503 and nobody counts as signed in.
- AC6 Given I am signed in, When I sign out, Then that session no longer works, also if its cookie is sent again.
- AC7 Given a lost phone, When `sudo deploy/passkey.sh list` and `remove <number>` run on the server, Then its passkey, all sessions made with it and any unused link stop working at once; other passkeys keep working; removing the last one is allowed, and `add` restores access.
- AC8 Given port 443 open and port 80 closed, When a version is deployed, Then the deploy ends with success only after `https://<address>/signin` answers with a trusted certificate; without one it says what to do and exits non-zero, with the version running. The certificate renews itself and is kept across deploys. A version without sign-in is never served on 443, also after a rollback. The app's own port stays on 127.0.0.1.
- AC9 Given a deploy, a rollback or a restart, When the server is back, Then passkeys and unexpired sessions still work.
- AC10 Given any page, also an error page, When it is shown, Then it names its environment (STAGING: not live, no real orders); live never says "not live".

## Not included
Several users (B-20), a list of signed-in devices in the app (USR-10), the installable app icon (B-21), a second check
before live-trading actions (v1.0).

## Test cases
Written by test-designer from the criteria alone, 27 Dec 2026.

| ID | Proves | Level | Setup | Steps | Expected |
| --- | --- | --- | --- | --- | --- |
| TC-B-19-1 | AC1 | e2e | Passkey registered, signed out | Sign in; open a protected page | Page answers 200. Exactly one session cookie is set, with `HttpOnly`, `Secure` and `SameSite=Strict` |
| TC-B-19-2 | AC1 | unit | `OD_SESSION_HOURS` unset; sign in at T | Protected API at T+11:59:59 and T+12:00:00 | 200, then 401 |
| TC-B-19-3 | AC1 | unit | `OD_SESSION_HOURS=1`; sign in at T | Protected API every 5 minutes to T+0:59:59, then at T+1:00:00 | 200 every time, then 401: activity does not extend the session |
| TC-B-19-4 | AC1 | e2e | Page open and left open, session 1 hour | Move the clock to T+1:00:00; the open page makes its next request, then reload | The request gets 401 and no data; the reload lands on `/signin` |
| TC-B-19-5 | AC1 | failure-path | Passkey A registered | Send in turn: signature by an unregistered key; an altered signature; a correct answer to an already used challenge; a correct answer made for another origin | Each refused; no session cookie set; no session created |
| TC-B-19-6 | AC2 | e2e | No passkeys; run `passkey.sh add` as root | Read the output; open the link; register; sign in with the new passkey | Output has exactly one link, on the app address over https; `list` goes from 0 to 1 passkey; sign-in succeeds |
| TC-B-19-7 | AC2 | unit | Two links, each made at its own T | Complete registration on one at T+14:59, on the other at T+15:00 | First adds 1 passkey; second refused, count unchanged |
| TC-B-19-8 | AC2 | failure-path | One link, already used successfully | Open and register with it again at T+1 minute | Refused; count stays 1 |
| TC-B-19-9 | AC2 | failure-path | One unused link | Open it, cancel registration; at T+5 minutes register properly | The failed try does not use up the link; the later one adds exactly 1 passkey |
| TC-B-19-10 | AC2 | failure-path | One unused link opened on two devices | Both finish registration at the same moment (repeat 20 times with fresh links) | Every time exactly 1 passkey is added and the other is refused |
| TC-B-19-11 | AC2 | failure-path | One valid link | Change one character of its token; also try an empty token; run `passkey.sh add` without root | Both tries refused, no passkey added; the script exits non-zero and prints no link |
| TC-B-19-12 | AC3 | failure-path | Address A; 9 failed sign-ins within 5 minutes | A 10th failure, then an 11th try with a correct passkey | Tries 1 to 10 are not 429; the 11th is 429 with no session cookie; one log entry has address A and the time |
| TC-B-19-13 | AC3 | failure-path | Address A blocked as in case 12 | Address B signs in correctly while A is blocked | B gets a session; A still gets 429 |
| TC-B-19-14 | AC3 | unit | Address A blocked at T | Correct sign-in from A at T+14:59 and T+15:00 | 429, then signed in |
| TC-B-19-15 | AC3 | unit | Address A: first failure at T, 8 more by T+4:00 | 10th failure at T+5:01, then a correct sign-in | Signed in, not 429: only 9 failures lie in any 5 minutes |
| TC-B-19-16 | AC3 | failure-path | Address A: 5 failed sign-ins and 5 failed link tries within 5 minutes | One more sign-in and one more link try | Both 429: the two kinds count together |
| TC-B-19-17 | AC3 | failure-path | Requests come through the deployed HTTPS front end | 11 failures from A, each with a different forged `X-Forwarded-For`; then a correct sign-in from B | A's 11th is 429; B signs in, so the real client address is what counts |
| TC-B-19-18 | AC4 | failure-path | Signed in | Protected page over plain HTTP; over HTTPS with Host `evil.example`; over HTTPS with the bare IP as Host. Then `/health` and `/version` over plain HTTP on the app's own port | First three refused with no data; `/health` and `/version` answer 200 |
| TC-B-19-19 | AC4 | failure-path | Signed in, valid cookie; for every route that changes something | Send with Origin `https://evil.example`, Origin `null`, the app's host with `http://`, no Origin, then the app's Origin | First four refused and nothing changed; the last accepted |
| TC-B-19-20 | AC5 | contract | Signed out; route list taken from the running app | Call every protected page and API: no cookie, then a made-up cookie | Every page redirects to `/signin`; every API answers 401; no body holds seeded marker data. A route added later is included without editing the test |
| TC-B-19-21 | AC5 | contract | Signed out, no passkeys, no data | Open `/signin`, each file it loads, `/health`, `/version` | All 200; none holds marker data, passkey names or the number of passkeys |
| TC-B-19-22 | AC6 | e2e | Two devices signed in; device 1's cookie copied | Sign out on device 1; send the copied cookie to a page and an API; press sign out again; use device 2 | Page goes to `/signin`, API 401; the second sign-out gives no 5xx; device 2 still gets 200 |
| TC-B-19-23 | AC7 | e2e | Passkeys 1 and 2; two sessions from 1, one from 2 | `passkey.sh list`; `remove 1`; next request on all three sessions; sign in with 1; sign in with 2 | `list` shows 2 numbered passkeys. Both sessions of 1 get 401 on their next request without a restart; sign-in with 1 refused; session and sign-in of 2 work |
| TC-B-19-24 | AC7 | failure-path | Passkeys 1 and 2 | `remove 9`, `remove abc`, `remove` with no number, `remove 1` without root | Each exits non-zero with a message; `list` still shows both; sessions still work |
| TC-B-19-25 | AC8 | live-smoke, **manual** (owner, dates noted in `docs/STATUS.md` after the first deploy and about 60 days later; was e2e) | Deployed stack with a local ACME test authority; 443 open, port 80 closed | Deploy; get `/signin`; move to the renewal time; get it again | 200 with a chain that verifies against the test authority and names the host; after renewal a different serial and later expiry, with no command run and port 80 still closed |
| TC-B-19-26 | AC8 | contract | Deployed stack | List listening sockets; connect to the app's own port from the server and from another host | From the server `/health` answers 200; from the other host the connection fails; only 443 of the app's ports is on a public interface |
| TC-B-19-27 | AC9 | failure-path | Sign in at T; one passkey; one signed-out session | Restart the service; deploy the next version; reboot the stack; use the session after each; at T+12:00:00 use it again; sign in | Session gives 200 after each; 401 at T+12:00:00; the signed-out session stays 401; sign-in with the old passkey works |
| TC-B-19-28 | AC9 | failure-path | Passkey and session made on the new version | Deploy the previous version, then the new one again | Passkey and unexpired session work on the new version; stored passkeys unchanged |
| TC-B-19-29 | AC10 | e2e | `OD_ENV=staging`; widths 390 px and 1440 px; light and dark | Open every page, incl. sign-in, add-device link, refused link and error pages | Each shows the text "STAGING: not live, no real orders", visible without scrolling; no sideways scroll at 390 px |
| TC-B-19-30 | AC10 | unit | Render every page with `OD_ENV` dev, test, staging and live | Read the environment label | Each names its own environment; "STAGING" appears only for staging; live never shows "not live" or "no real orders" |
| TC-B-19-31 | AC1, AC2, AC10 | live-smoke, **manual** (owner, on his iPhone) | Staging deployed; link from `passkey.sh add` | Open the link in Safari, add the passkey with Face ID, sign in, sign out, sign in again | Face ID prompt appears each time; no certificate warning; the staging text is readable in light and dark. Manual because Face ID and iOS Safari cannot run in CI |
| TC-B-19-32 | AC8 | live-smoke, **manual** (owner, on the Mac, off the server's network) | Staging deployed, real address and firewall | `curl -sS -o /dev/null -w '%{http_code} %{ssl_verify_result}\n' https://<your-ip-with-dashes>.sslip.io/signin`; `nc -vz -w 5 <address> 80`; `nc -vz -w 5 <address> <app port>` | `200 0`; both `nc` connections fail. Manual because CI must not hold the server address (house rule 7) |
