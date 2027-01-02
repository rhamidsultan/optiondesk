#!/usr/bin/env bash
# Deploy one release candidate to STAGING by its exact digest (PBI S0-06, #20). Run as root on the staging server:
#     sudo deploy/deploy.sh 0.1.0-rc.1 [--image ghcr.io/rhamidsultan/optiondesk]
# Pulls <image>:<version>, starts the digest it resolves to, and runs the smoke check: /health 200, /version says
# staging with the image's version and commit, the broker guard refuses every login and order, no KITE_* in any
# container, the broker cannot be reached from the host or any part, and every part works (not only runs). If the smoke check fails, the
# previous version is started again (on a first deploy nothing is left running) and the script exits non-zero.
# Then it opens the web address (HTTPS, port 443), but only for a version that asks for a sign-in; if the certificate is
# not there yet it says so and exits 3: the version runs, the phone cannot reach it.
# Never deletes data: no `down -v`.
set -euo pipefail

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck disable=SC1091
. "$HERE/lib.sh"
IMAGE=ghcr.io/rhamidsultan/optiondesk
ETC=/etc/optiondesk
STATE=/var/lib/optiondesk/deployed
PORT=8000
HEALTH_SECONDS=${OD_HEALTH_SECONDS:-90}

die() { echo "deploy: $*" >&2; exit 1; }

VERSION=${1:-}
shift || true
while [ $# -gt 0 ]; do
  case "$1" in
    --image) IMAGE=${2:-}; shift 2 ;;
    *) die "unknown argument: $1" ;;
  esac
done
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+(-rc\.[1-9][0-9]*)?$ ]] || die "usage: deploy.sh X.Y.Z[-rc.N] [--image REPO]"
[[ "$IMAGE" =~ ^[a-z0-9.:-]+(/[a-z0-9._-]+)+$ ]] || die "bad --image $IMAGE"
if kite_env_present; then die "a KITE_* variable is set in this shell"; fi
[ "$(id -u)" -eq 0 ] || die "run as root (sudo)"

# The server must be staging, provisioned by provision.sh, with the broker blocked.
[ -f "$ETC/env" ] && [ ! -L "$ETC/env" ] || die "$ETC/env missing: run deploy/provision.sh --env staging first"
[ "$(stat -c '%U:%a' "$ETC/env")" = "root:644" ] || die "$ETC/env must be root:root 0644"
grep -qx 'OD_ENV=staging' "$ETC/env" || die "$ETC/env does not say OD_ENV=staging; deploy.sh only deploys staging"
if grep -q 'KITE_' "$ETC/env"; then die "$ETC/env mentions KITE_"; fi
nft list table inet optiondesk_egress >/dev/null 2>&1 || die "broker egress block missing: run provision.sh"

export OD_ENV=staging OD_PORT=$PORT
OD_DB_PASSWORD=$(cat "$ETC/db_password")
export OD_DB_PASSWORD
OD_HOST=$(server_host "$ETC") || die "no web address"
export OD_HOST OD_TLS=${OD_TLS:-acme}
compose() { docker compose -f "$HERE/compose.yaml" -f "$HERE/compose.server.yaml" -p optiondesk "$@"; }

# Resolve the tag to its exact digest once; everything below uses the digest.
docker pull -q "$IMAGE:$VERSION" >/dev/null
DIGESTS=$(docker image inspect -f '{{range .RepoDigests}}{{println .}}{{end}}' "$IMAGE:$VERSION")
REF=$(grep -m1 "^$IMAGE@sha256:" <<<"$DIGESTS" || true)
[[ "$REF" =~ @sha256:[0-9a-f]{64}$ ]] || die "cannot resolve $IMAGE:$VERSION to a digest"
label() { docker image inspect -f "{{index .Config.Labels \"org.opencontainers.image.$1\"}}" "$REF"; }
BUILT_VERSION=$(label version)
BUILT_COMMIT=$(label revision)
[[ "$BUILT_COMMIT" =~ ^[0-9a-f]{40}$ ]] || die "$REF has no commit label"
# A final tag re-labels its rc image, so the image reports the rc it was built as.
[ "$BUILT_VERSION" = "$VERSION" ] || [[ "$BUILT_VERSION" == "$VERSION"-rc.* ]] || die "$REF was built as $BUILT_VERSION"

PREVIOUS=""
[ -f "$STATE" ] && PREVIOUS=$(cat "$STATE")

install -d -o 10001 -g 10001 -m 0500 /etc/optiondesk/alerts  # the keys of deploy/alerts.sh; empty until he connects

parts_of() {  # the containers of a version; one without the label does everything in `app`
  local parts
  parts=$(docker image inspect -f '{{index .Config.Labels "optiondesk.parts"}}' "$1")
  [[ "$parts" =~ ^app( [a-z]+)*$ ]] || parts=app
  echo "$parts"
}

[ ! -e /usr/local/sbin/optiondesk-backup ] \
  || install -o root -g root -m 0755 "$HERE/backup.sh" /usr/local/sbin/optiondesk-backup  # the nightly one is this one too

start() {  # the public door is shut first, and opened again only by publish
  export OD_IMAGE="$1" OD_APP_MEMORY=1000m  # every later compose call needs it
  read -ra PARTS <<<"$(parts_of "$1")"
  [ "${#PARTS[@]}" -gt 1 ] || OD_APP_MEMORY=2500m  # it also has the backtests and paper trading inside
  # the newest web server, fetched while the old one still runs; without it the copy that is here is used
  compose pull -q proxy || echo "deploy: could not fetch a newer web server image; using the one on this server" >&2
  compose rm -sf proxy >/dev/null 2>&1 || return 1
  local part
  for part in $(compose config --services); do  # those that only another version has
    [[ " db proxy ${PARTS[*]} " == *" $part "* ]] || compose rm -sf "$part" >/dev/null 2>&1 || return 1
  done
  compose up -d --remove-orphans db "${PARTS[@]}"
}

publish() {  # open port 443 for a version that asks for a sign-in; 0 = reachable, 3 = running but no certificate yet
  local code tls=() deadline
  for _ in 1 2 3 4 5; do
    code=$(curl -s --max-time 5 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/" || true)
    [[ "$code" =~ ^(000|5..)$ ]] || break
    sleep 2
  done
  if [[ "$code" =~ ^(000|5..)$ ]]; then
    echo "deploy: the app stopped answering ($code), so it stays closed to the outside" >&2; return 4
  fi
  if [ "$code" != 421 ]; then
    echo "deploy: this version has no sign-in, so it stays closed to the outside"; return 0
  fi
  code=1
  for _ in 1 2 3 4 5; do  # port 443 can be busy for a moment (seen in CI, 27 Dec 2026)
    compose up -d --no-deps proxy && { code=0; break; }
    sleep 5
  done
  if [ "$code" -ne 0 ]; then
    echo "deploy: the web server did not start; run this again. Using port 443 now:" >&2
    ss -Htanp '( sport = :443 )' >&2 || true
    return 4
  fi
  [ "$OD_TLS" = internal ] && tls=(-k)
  deadline=$((SECONDS + ${OD_CERT_SECONDS:-120}))
  until [ "$(curl -s "${tls[@]}" --max-time 5 --resolve "$OD_HOST:443:127.0.0.1" -o /dev/null -w '%{http_code}' \
             "https://$OD_HOST/signin" || true)" = 200 ]; do
    [ "$SECONDS" -lt "$deadline" ] || return 3
    sleep 3
  done
  echo "deploy: open https://$OD_HOST"
}

has() { [[ " ${PARTS[*]} " == *" $1 "* ]]; }
ask() { compose exec -T db psql -U optiondesk -d optiondesk -Atc "$1"; }
restarts() {
  local ids
  mapfile -t ids < <(compose ps -aq "$@")
  docker inspect -f '{{.Id}} {{.State.Status}} {{.RestartCount}} {{.State.StartedAt}}' "${ids[@]}"
}

works() {  # every part has run for 15 seconds without a new start, and does its work
  local before seen started
  before=$(restarts db "${PARTS[@]}")
  if has paper; then seen=$(ask "SELECT seen_at FROM paper_feed" 2>/dev/null) || seen=""; fi
  sleep 15
  [ "$(grep -c ' running ' <<<"$before")" -eq $((${#PARTS[@]} + 1)) ] || return 1
  [ "$(restarts db "${PARTS[@]}")" = "$before" ] || return 1
  if has paper; then
    [ -n "$seen" ] && [ "$(ask "SELECT seen_at FROM paper_feed")" != "$seen" ] || return 1
  fi
  if has alerts; then
    started=$(docker inspect -f '{{.State.StartedAt}}' "$(compose ps -q alerts)")  # not the one of the version before
    [ -n "$(ask "SELECT 1 FROM beats WHERE part = 'alerts' AND at > '$started'")" ] || return 1
  fi
  if has backtest; then
    [ "$(ask "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND objid = 4118 AND granted")" = 1 ] || return 1
  fi
}

smoke() {  # smoke <ref> <version> <commit>
  local deadline=$((SECONDS + HEALTH_SECONDS)) code body app envs id part
  until [ "$(curl -s --max-time 2 -o /dev/null -w '%{http_code}' "http://127.0.0.1:$PORT/health" || true)" = 200 ]; do
    [ "$SECONDS" -lt "$deadline" ] || { echo "smoke: /health not 200 within ${HEALTH_SECONDS}s"; return 1; }
    sleep 1
  done
  body=$(curl -s --max-time 5 "http://127.0.0.1:$PORT/version")
  code=$(python3 -c 'import json,sys; b=json.loads(sys.argv[1]); print(b["env"], b["version"], b["commit"])' "$body") || return 1
  [ "$code" = "staging $2 $3" ] || { echo "smoke: /version says '$code', want 'staging $2 $3'"; return 1; }
  app=$(compose ps -q app)
  [ "$(docker inspect -f '{{.Image}}' "$app")" = "$(docker image inspect -f '{{.Id}}' "$1")" ] \
    || { echo "smoke: the app is not running $1"; return 1; }
  until works; do
    [ "$SECONDS" -lt "$deadline" ] || { echo "smoke: not every part works (${PARTS[*]}):"; compose ps -a; return 1; }
  done
  for id in $(compose ps -q db "${PARTS[@]}"); do
    envs=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$id")
    [ -n "$envs" ] || { echo "smoke: cannot read the environment of $id"; return 1; }
    if grep -q '^KITE_' <<<"$envs"; then echo "smoke: KITE_* in container $id"; return 1; fi
  done
  for part in "${PARTS[@]}"; do
    compose exec -T "$part" python -m optiondesk.broker.guard_check \
      || { echo "smoke: broker guard check failed in $part"; return 1; }
    if [[ "$part" =~ ^(backtest|paper)$ ]] && ! compose exec -T "$part" python -c "$NO_WAY_OUT"; then
      echo "smoke: $part has a way out to the internet"; return 1
    fi
  done
  host_blocked || { echo "smoke: the broker block is not proven on the host"; return 1; }
  for part in app alerts; do  # those with a way out
    has "$part" || continue
    compose exec -T "$part" python -c "$CONTAINER_PROBE" "${BROKER_HOSTS[@]}" \
      || { echo "smoke: the broker block is not proven in the container $part"; return 1; }
  done
  echo "smoke: ok ($2, ${3:0:12}, staging, broker unreachable, 9 broker calls refused)"
}

echo "deploy: $REF ($BUILT_VERSION, ${BUILT_COMMIT:0:12})"
if start "$REF" && smoke "$REF" "$BUILT_VERSION" "$BUILT_COMMIT"; then
  install -d -m 0755 "$(dirname "$STATE")"
  printf '%s\n' "$REF" > "$STATE.tmp" && mv -f "$STATE.tmp" "$STATE"
  echo "deploy: staging now runs $VERSION"
  rc=0
  publish || rc=$?
  [ "$rc" -eq 3 ] || exit "$rc"
  echo "deploy: there is no certificate yet, so the phone cannot open it." >&2
  echo "deploy: in Lightsail > Networking > IPv4 Firewall add HTTPS (443), wait 5 minutes, then run this again." >&2
  exit 3
fi

compose logs --no-color --tail 200 "${PARTS[@]}" >&2 || true
if [ -n "$PREVIOUS" ]; then
  echo "deploy: smoke check failed; restoring $PREVIOUS" >&2
  start "$PREVIOUS" || echo "deploy: WARNING the previous version did not start cleanly" >&2
  prev_version=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.version"}}' "$PREVIOUS")
  prev_commit=$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$PREVIOUS")
  if smoke "$PREVIOUS" "$prev_version" "$prev_commit" >&2; then
    publish >&2 || echo "deploy: WARNING the previous version has no certificate" >&2
  else
    echo "deploy: WARNING the previous version also fails its smoke check" >&2
  fi
else
  echo "deploy: smoke check failed on a first deploy; stopping everything (data kept)" >&2
  compose down --remove-orphans
fi
exit 1
