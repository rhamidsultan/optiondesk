#!/bin/bash
# Mac: let the Algo Lab server pass today's prices on to staging, for paper trading (PBI P-01, #88). Open it in Finder, or
#     bash deploy/forward-prices.command          set it up, or renew its key
#     bash deploy/forward-prices.command remove   take it away again
# On the Algo Lab server it adds one small program of its own user, which may only READ the recordings Algo Lab writes
# anyway (/opt/algolab/data/sec1). Nothing of Algo Lab is changed or restarted. The key goes from staging to that
# server without being shown or kept here.
set -euo pipefail
cd "$(dirname "$0")"
STAGING="${OD_STAGING_CONF:-$HOME/.optiondesk/staging.env}"   # written by send-prices.command
ALGO="${ALGO_SERVER_CONF:-$HOME/.algo-trading/server.env}"    # written by Algo Lab's own launchers
FOLDER="${OD_SEC1:-/opt/algolab/data/sec1}"
for f in "$STAGING" "$ALGO"; do
  [ -f "$f" ] || { echo "There is no $f yet. Open send-prices.command (staging) or an Algo Lab launcher once first."; exit 1; }
done
# shellcheck disable=SC1090
. "$STAGING"
# shellcheck disable=SC1090
. "$ALGO"
staging() { ssh -i "$OD_KEY" -o StrictHostKeyChecking=accept-new "$OD_HOST" "$@"; }
algolab() { ssh ${ALGO_KEY:+-i "$ALGO_KEY"} -o StrictHostKeyChecking=accept-new "$ALGO_HOST" "$@"; }

if [ "${1:-}" = remove ]; then
  staging "sudo ~/optiondesk/deploy/feed.sh remove"  # first: without its key the program can do nothing
  algolab "sudo bash -s remove" < forward/install.sh
  exit 0
fi
host=$(staging "sudo cat /etc/optiondesk/host")
[[ "$host" =~ ^[a-z0-9.-]+$ ]] || { echo "Staging does not say its web address."; exit 1; }
echo "Making a key on staging."
key=$(staging "sudo ~/optiondesk/deploy/feed.sh new" | tr -d '\r\n')
[[ "$key" =~ ^[A-Za-z0-9_-]{40,}$ ]] || { echo "Staging gave no key. Is the newest version deployed there?"; exit 1; }
echo "Setting up the small program on the Algo Lab server."
base64 < forward/forward_prices.py | algolab "umask 077; mkdir -p .od-forward; base64 -d > .od-forward/forward_prices.py"
printf '{"url": "https://%s", "key": "%s", "folder": "%s"}\n' "$host" "$key" "$FOLDER" \
  | algolab "umask 077; cat > .od-forward/config.json"
algolab "sudo bash -s install" < forward/install.sh
echo "Done. During market hours the page Paper trading shows how far the prices are."
