# Staging server (PBI S0-06, #20)

Staging runs each release candidate the way live will, on a real server that can never trade: no Kite key or
token ever goes there, `/etc/optiondesk/env` says `OD_ENV=staging`, the broker guard refuses every login and order,
and the host firewall rejects every connection to the broker, from the host and from containers.

## Set it up once (owner, Mac + AWS console)
1. Lightsail: Ubuntu 24.04, 2 GB RAM, attach a **static IP**. Open only SSH (22) to your own IP. The app listens on
   127.0.0.1:8000; reach it with `ssh -L 8000:127.0.0.1:8000 ubuntu@<static-ip>` (no public port).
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

## Not here
- Live provisioning and deploys: v1.0 live PBIs. `provision.sh` and `deploy.sh` refuse anything but staging.
- The DB password is in `/etc/optiondesk/db_password` (root, 0600) and reaches the containers as an environment
  value, visible to root through `docker inspect`. Moving it to a file-based secret comes with the first PBI that
  uses the database.
