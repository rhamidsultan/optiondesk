# Staging server (PBI S0-06, #20)

Staging runs each release candidate the way live will, on a real server that can never trade: no Kite key or
token ever goes there, `/etc/optiondesk/env` says `OD_ENV=staging`, the broker guard refuses every login and order,
and the host firewall rejects every connection to the broker, from the host and from containers.

## Set it up once (owner, Mac + AWS console)
1. Lightsail: Ubuntu 24.04, 4 GB RAM, attach a **static IP** before the first deploy: the web address is made from it,
   and passkeys are tied to that address. Firewall: SSH (22) and HTTPS (443) only; remove HTTP (80).
2. On the server:
   ```sh
   git clone https://github.com/rhamidsultan/optiondesk.git && cd optiondesk
   sudo deploy/provision.sh --env staging
   ```
   It refuses to finish if any `KITE_*` variable is set or the env file mentions one, and it proves that
   `api.kite.trade` and `kite.zerodha.com` refuse connections. The block is loaded again at every start, before Docker.
3. **TC-S0-06-3 (AC5, manual):** open the Kite developer console → your app → whitelisted IPs, and check that the
   staging static IP is **not** listed. Record the date and result in `docs/STATUS.md`.

## Deploy a release candidate (each Friday)
The first time only: the image must be public, so the server needs no GitHub token (GitHub › your profile › Packages ›
`optiondesk` › Package settings › Change visibility).

```sh
cd optiondesk && git fetch --tags && git checkout v0.1.0-rc.1
sudo deploy/deploy.sh 0.1.0-rc.1
```
`deploy.sh` pulls the image tag, resolves it to its digest and runs that digest. It then checks `/health`,
`/version` (staging, version, commit), the broker guard (all 9 broker calls refused), no `KITE_*` in any container,
and that the broker is unreachable from the host and from the app container. If any check fails it restarts the
previous version (on a first deploy it stops everything) and exits non-zero. It never deletes data.

## Open it on a phone (B-19, #42)
`deploy.sh` prints the address, `https://<your-ip-with-dashes>.sslip.io` (kept in `/etc/optiondesk/host`). It opens port 443
only for a version that asks for a sign-in, with a certificate that renews itself. Exit code 3 means: the version runs,
but there is no certificate yet; open port 443 in Lightsail and run the same command again.

```sh
cd ~/optiondesk
sudo deploy/passkey.sh add          # one link, for one device, for 15 minutes: open it on the phone, tap Add this device
sudo deploy/passkey.sh list         # the devices that can sign in
sudo deploy/passkey.sh remove 1     # a lost device: its passkey and its sessions stop at once
```
A sign-in lasts 12 hours. After 10 failed tries in 5 minutes an address is refused for 15 minutes. Pages no longer open
through an SSH tunnel; only `/health` and `/version` answer on the server's own port 8000.

On a Mac and an iPhone with the same Apple account, add one of them: iCloud Keychain shares the passkey.

After the first deploy, and once more after about 60 days, note the certificate's dates in `docs/STATUS.md` (TC-B-19-25):
`echo | openssl s_client -connect <address>:443 -servername <address> 2>/dev/null | openssl x509 -noout -dates`

If the web address ever changes, every device needs a new link.

## Prices (F-11, #12)
The Mac holds the raw price files; staging gets copies and makes its own store from them. Nothing of it goes to GitHub.
On the Mac, after the version with this page is deployed:

```sh
git clone https://github.com/rhamidsultan/optiondesk.git ~/Trading/optiondesk   # once; later: git -C ~/Trading/optiondesk pull
bash ~/Trading/optiondesk/deploy/send-prices.command
```
It reads `~/Trading/algotrading/data` and `~/Trading/sec1-archive/days`, asks once for the server's address and key file, sends
only what is new (about 2 GB the first time) and then runs `sudo deploy/prices.sh import` on the server, which brings the files in,
compares samples with the raw files and checks every day. The result is on the **Price history** page. Stopping it at any point is
safe; run it again to go on. An app version with other market rules checks all days again at the next import.

**New days** come only this way: nothing is sent by itself. Run the same command after the market closes, once a week at the
latest, after Algo Lab's own sync has brought the day to the Mac. The page counts the trading days that are not here yet. Without
Zerodha's candles of a day there are no prices after 15:30, where the recorder stops, and the day is thin.

## Messages to your phone (#229)
Once, after the version with alerts is deployed. In Telegram open **@BotFather**, send `/newbot`, give it a name, and copy the key it
answers with. Never send that key to anybody. Then on the server:

```sh
cd ~/optiondesk && sudo deploy/alerts.sh telegram
```
Paste the key (it is not shown), open the link it prints on your phone and tap **Start**. Then in the app: More > Alerts > Send a test.

Somebody must also notice when the whole server is gone: make a free account at healthchecks.io, add a check with a period of 1
minute and a grace time of 2 minutes, connect it to your e-mail or Telegram there, copy its ping address, and run
`sudo deploy/alerts.sh watchdog`. `sudo deploy/alerts.sh show` says what is connected, `remove telegram` or `remove watchdog` ends it.

## Backups (#116)
Every night at 20:15 Qatar time the server makes one file of its database, encrypted for a key that only your Mac has. The Mac fetches it
at 21:00, when it wakes up after that, or when you log in, into `~/Trading/optiondesk-backups`. Nothing is ever deleted there. Set it up once,
on the Mac, after the version with backups is deployed and after `send-prices.command` has run at least once (it asks for the server):

```sh
git -C ~/Trading/optiondesk pull
bash ~/Trading/optiondesk/deploy/get-backup.command
```
It makes the key `~/.optiondesk/backup.key`. **Keep a second copy of that file outside the Mac: without it no backup can be opened.**
It then makes the first backup, fetches it, and restores it into a trial database on the server to compare every table.

**Once a month:** `bash ~/Trading/optiondesk/deploy/get-backup.command rehearse`. The page Health and a message say when it is time.

**A new version is bad.** First go back to the version before; your data stays: in `~/optiondesk` on the server, without checking out another
tag, `sudo deploy/deploy.sh <version before>`. Only if the data itself is damaged, go back to a backup, on the Mac:
`bash ~/Trading/optiondesk/deploy/get-backup.command restore ~/Trading/optiondesk-backups/<file>`. Without a file it names the newest ones.
What was there is set aside: `sudo deploy/backup.sh undo` on the server brings it back (then run
`forward-prices.command` again), `sudo deploy/backup.sh drop-old` deletes it for good.
A device that you removed after that backup can sign in again: look at the list that is shown and remove it again.

**The server is lost.** In this order, because paper days are worked out from the prices:
1. Make a new server and deploy, as above ("Set it up once", "Deploy a release candidate").
2. On the Mac: `rm ~/.optiondesk/staging.env`, then `bash ~/Trading/optiondesk/deploy/send-prices.command`. It asks for the new address.
   Let Algo Lab's own sync finish first, and go on only when Price history shows the last trading day: a paper day without prices is left
   out for good. If the address is the old one, ssh refuses the new server until you run `ssh-keygen -R <address>`.
3. `bash ~/Trading/optiondesk/deploy/get-backup.command restore ~/Trading/optiondesk-backups/<file>`
4. `bash ~/Trading/optiondesk/deploy/get-backup.command`, so that the new server makes backups too.
5. On the server: `sudo deploy/passkey.sh add` (the address is new), `sudo deploy/alerts.sh telegram`, `sudo deploy/alerts.sh watchdog`.
6. On the Mac: `bash ~/Trading/optiondesk/deploy/forward-prices.command`

Not in a backup: prices (their originals are on the Mac), sign-ins, device links, the key for live prices, the Telegram key and the address
of the watchdog.

## Not here
- Live provisioning and deploys: v1.0 live PBIs. `provision.sh` and `deploy.sh` refuse anything but staging.
- The DB password is in `/etc/optiondesk/db_password` (root, 0600) and reaches the containers as an environment
  value, visible to root through `docker inspect`. Moving it to a file-based secret is due before live (follow-up
  of #42).
