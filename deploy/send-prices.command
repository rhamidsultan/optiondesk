#!/bin/bash
# Mac: send the stored price files to the staging server and bring them in (PBI F-11, #12). Open it in Finder, or run
#     bash deploy/send-prices.command
# It only reads the files here. Only what is new is sent, so it can be stopped and run again. The first run asks which
# server; the answer stays on this Mac in ~/.optiondesk/staging.env, never in the code.
set -euo pipefail
CONF="${OD_STAGING_CONF:-$HOME/.optiondesk/staging.env}"
DATA="${OD_RAW_DATA:-$HOME/Trading/algotrading/data}"
RECORDED="${OD_RAW_RECORDED:-$HOME/Trading/sec1-archive/days}"
IN="${OD_INCOMING:-/var/lib/optiondesk/incoming}"

# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
if [ -z "${OD_HOST:-}" ]; then
  [ -t 0 ] || { echo "No server set. Run this once in Terminal to enter it."; exit 1; }
  echo "Which staging server? (asked once; saved in $CONF)"
  read -r -p "  Address (Lightsail > the optiondesk instance > Static IP): " address
  read -r -p "  SSH key file (drag the .pem file here): " key
  key="${key/#\~/$HOME}"; key="${key%"${key##*[![:space:]]}"}"; key="${key//\\/}"
  [ -n "$address" ] && [ -f "$key" ] || { echo "An address and an existing key file are needed."; exit 1; }
  case "$address" in *@*) OD_HOST="$address" ;; *) OD_HOST="ubuntu@$address" ;; esac
  OD_KEY="$key"
  mkdir -p "$(dirname "$CONF")" && chmod 700 "$(dirname "$CONF")"
  (umask 077; printf 'OD_HOST="%s"\nOD_KEY="%s"\n' "$OD_HOST" "$OD_KEY" > "$CONF")
fi
[ -d "$DATA" ] || { echo "There is no folder $DATA."; exit 1; }
chmod 600 "$OD_KEY"
SSH="ssh -i '$OD_KEY' -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30"
remote() { eval "$SSH" '"$OD_HOST"' '"$@"'; }

send() {  # send <what> <folder on the server> <file or folder>...
  local what="$1" where="$2"; shift 2
  local there=() f
  for f in "$@"; do [ -e "$f" ] && there+=("$f"); done
  [ "${#there[@]}" -gt 0 ] || { echo "- $what: nothing on this Mac"; return 0; }
  echo "- $what ($(du -shcL "${there[@]}" | tail -1 | cut -f1 | tr -d ' ') here; only what is new is sent)"
  remote "mkdir -p '$IN/$where'"
  rsync -rLtz --partial --exclude '.*' -e "$SSH" "${there[@]}" "$OD_HOST:$IN/$where/"
}

echo "Sending prices to the staging server. The first time takes long; you can stop it and run it again."
remote "sudo ~/optiondesk/deploy/prices.sh prepare"
send "TrueData index, VIX and future" truedata/underlying "$DATA/truedata/underlying/NIFTY_50_1min.csv.gz" \
  "$DATA/truedata/underlying/INDIA_VIX_1min.csv.gz" "$DATA/truedata/underlying/NIFTY-I_1min.csv.gz"
send "TrueData options" truedata/options "$DATA/truedata/options/NIFTY"
send "Zerodha minutes" options_1min "$DATA/options_1min/NIFTY"
send "Zerodha index" spot "$DATA/spot/NIFTY_minute.csv"
send "1-second recordings" sec1 "$RECORDED"/*.tar.gz
echo "Bringing them in on the server:"
remote "sudo ~/optiondesk/deploy/prices.sh import"
