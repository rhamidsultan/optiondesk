#!/usr/bin/env bash
# The stored prices of this server (PBI F-11, #12). Run as root on the server:
#     sudo deploy/prices.sh prepare    make the folders; the Mac then sends its files (deploy/send-prices.command)
#     sudo deploy/prices.sh import     bring in what is new and check the days; safe to stop and to run again
# Raw files wait in incoming/, the app reads prices/. The import runs in the image of the running version, without any
# network, and may not use all of a small server's memory.
set -euo pipefail
ROOT=/var/lib/optiondesk
APP_UID=10001  # the user of the image
[ "$(id -u)" -eq 0 ] || { echo "prices: run as root (sudo)" >&2; exit 1; }

prepare() {
  command -v rsync >/dev/null || apt-get install -y -q rsync
  install -d -m 0755 "$ROOT"
  install -d -m 0755 -o "${SUDO_USER:-root}" "$ROOT/incoming"
  install -d -m 0755 -o "$APP_UID" -g "$APP_UID" "$ROOT/prices"
}

bring_in() {
  local app image
  app=$(docker ps -q --filter label=com.docker.compose.project=optiondesk --filter label=com.docker.compose.service=app)
  [ -n "$app" ] || { echo "prices: optiondesk is not running; deploy a version first" >&2; exit 1; }
  image=$(docker inspect -f '{{.Image}}' "$app")
  prepare
  exec 9> "$ROOT/prices.lock"
  flock -n 9 || { echo "prices: an import is running already" >&2; exit 1; }
  if [ -n "$(docker ps -q --filter name=^optiondesk-import$)" ]; then  # it goes on when the Mac's line drops
    echo "prices: an import is still running; wait until it has ended: docker logs -f optiondesk-import" >&2; exit 1
  fi
  chmod -R a+rX "$ROOT/incoming"  # the image's user reads them
  rm -rf "$ROOT"/prices/.unpack-* "$ROOT/prices/.scratch"  # left by an import that was stopped
  install -d -o "$APP_UID" -g "$APP_UID" "$ROOT/prices/.scratch"
  docker run --rm --name optiondesk-import --network none --read-only --cap-drop ALL \
    --security-opt no-new-privileges:true --memory 1200m -e TMPDIR=/prices/.scratch \
    -v "$ROOT/incoming:/incoming:ro" -v "$ROOT/prices:/prices" "$image" \
    python -m optiondesk.prices import /incoming /prices
  df -h --output=avail "$ROOT" | awk 'NR==2{print "prices: " $1 " of disk left"}'
}

case "${1:-}" in
  prepare) prepare ;;
  import) bring_in ;;
  *) echo "usage: sudo deploy/prices.sh prepare | import" >&2; exit 2 ;;
esac
