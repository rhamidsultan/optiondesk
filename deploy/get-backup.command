#!/bin/bash
# Mac: fetch the server's backups (P-27, #116). Open it in Finder, or run
#     bash deploy/get-backup.command              fetch what is new; the first time it also sets everything up
#     bash deploy/get-backup.command rehearse     restore the newest one into a trial database on the server, and compare
#     bash deploy/get-backup.command restore FILE   for real: the server goes back to that backup
# Backups are kept in ~/Trading/optiondesk-backups. Only the key ~/.optiondesk/backup.key opens them.
set -euo pipefail
umask 077
CONF="${OD_STAGING_CONF:-$HOME/.optiondesk/staging.env}"
KEY="${OD_BACKUP_KEY:-$HOME/.optiondesk/backup.key}"
TO="${OD_BACKUPS:-$HOME/Trading/optiondesk-backups}"
LEDGER="$(dirname "$KEY")/backups.sha256"  # what each was when it came; kept apart from them
AGENT="$HOME/Library/LaunchAgents/com.optiondesk.backup.plist"
HERE="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
SCRIPT="sudo ~/optiondesk/deploy/backup.sh"

# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
[ -n "${OD_HOST:-}" ] || { echo "No server set. Run deploy/send-prices.command first; it asks which one."; exit 1; }
COMING="$TO/.coming.$$"
trap 'rm -f "$COMING"' EXIT
remote() { ssh -i "$OD_KEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 "$OD_HOST" "$@"; }
sum() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }
opened() { openssl smime -decrypt -binary -inform DER -inkey "$KEY" -in "$1"; }
newest() { find "$TO" -name 'optiondesk-*.backup' | sort | tail -1; }

setup() {
  mkdir -p "$(dirname "$KEY")" "$TO"
  if [ ! -s "$KEY" ]; then
    openssl req -x509 -newkey rsa:4096 -sha256 -nodes -days 36500 -subj "/CN=optiondesk backup" -keyout "$KEY" -out "$KEY.crt" 2>/dev/null
    echo "Made the key $KEY."
    echo "WITHOUT THIS KEY NO BACKUP CAN BE OPENED. Keep a second copy outside this Mac, for example in your password manager."
  fi
  [ -s "$KEY.crt" ] || openssl req -x509 -key "$KEY" -sha256 -days 36500 -subj "/CN=optiondesk backup" -out "$KEY.crt"
  remote "$SCRIPT setup" < "$KEY.crt"
  if [ "$(uname)" = Darwin ]; then  # every evening and when you log in; if the Mac sleeps then, when it wakes up
    mkdir -p "$(dirname "$AGENT")"
    cat > "$AGENT" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.optiondesk.backup</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$HERE</string></array>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>21</integer><key>Minute</key><integer>0</integer></dict>
<key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>$TO/last.log</string><key>StandardErrorPath</key><string>$TO/last.log</string>
</dict></plist>
PLIST
    launchctl unload "$AGENT" 2>/dev/null || true; launchctl load "$AGENT"
    echo "This Mac fetches the newest backup every evening at 21:00, or when it wakes up after that."
  fi
}
is_set_up() {  # on this server, for this key: a new server needs it again
  [ -s "$KEY.crt" ] || return 1
  there=$(remote "sudo cat /etc/optiondesk/backup.crt 2>/dev/null || true" < /dev/null) || { echo "The server did not answer."; exit 1; }
  [ "$there" = "$(cat "$KEY.crt")" ]
}

# What the server says is not trusted: it may have been broken into. It can add files with plain names, nothing else.
fetch() {
  local list name want got=0 latest
  latest=$(date -u -v+1d +%Y%m%d 2>/dev/null || date -u -d tomorrow +%Y%m%d)
  list=$(remote "$SCRIPT waiting" < /dev/null) || { echo "The server did not answer. Nothing was fetched."; exit 1; }
  [ "$(wc -l <<< "$list")" -le 14 ] || { echo "The server names too many backups. Nothing was fetched; tell Claude."; exit 1; }
  while read -r name want; do
    [ -n "$name" ] || continue
    [[ "$name" =~ ^optiondesk-([0-9]{8})T[0-9]{6}Z\.backup$ ]] && [ "${BASH_REMATCH[1]}" -le "$latest" ] && [[ "$want" =~ ^[0-9a-f]{64}$ ]] \
      || { echo "The server names a backup in an odd way. Nothing was fetched; tell Claude."; exit 1; }
    if [ ! -e "$TO/$name" ]; then
      remote "$SCRIPT read $name" < /dev/null | head -c 1000000000 > "$COMING"
      [ "$(sum "$COMING")" = "$want" ] || { echo "$name did not arrive whole; run this again."; exit 1; }
      case "$(opened "$COMING" | tar -tf - 2>/dev/null)" in
        *sums*) ;;
        *) echo "$name cannot be opened with the key of this Mac. Tell Claude."; exit 1 ;;
      esac
      mv -n "$COMING" "$TO/$name"; echo "$want  $name" >> "$LEDGER"; got=$((got + 1))
    elif [ "$(sum "$TO/$name")" != "$want" ]; then
      echo "$name is already here and is not the same. It was left alone; tell Claude."; exit 1
    elif ! grep -q "  $name\$" "$LEDGER" 2>/dev/null; then echo "$want  $name" >> "$LEDGER"  # cut off the last time
    fi
    remote "$SCRIPT sent $name" < /dev/null
  done <<< "$list"
  echo "$got new. The newest is $(basename "$(newest)"), in $TO ($(du -sh "$TO" | cut -f1 | tr -d ' ') in all; nothing is deleted there)."
}
known() {  # as it was when it came
  grep -qx "$(sum "$1")  $(basename "$1")" "$LEDGER" 2>/dev/null && return 0
  echo "This Mac does not know $(basename "$1"), or it was changed since it came."
  [ -t 0 ] || [ -n "${OD_ASK:-}" ] || return 1
  read -r -p "Type unknown to use it all the same: " yes; [ "$yes" = unknown ]
}

case "${1:-}" in
  "")
    first=0
    if ! is_set_up; then setup; first=1; remote "$SCRIPT now" < /dev/null; fi
    fetch
    [ "$first" = 0 ] || { echo "Now a rehearsal, to see that it can be restored:"; exec bash "$HERE" rehearse; } ;;
  rehearse)
    file=$(newest); [ -n "$file" ] || { echo "No backup here yet."; exit 1; }
    known "$file" || exit 1
    opened "$file" | remote "$SCRIPT rehearse $(basename "$file")" ;;
  restore)
    file="${2:-}"; [ -f "$file" ] || { echo "Which one? Say restore and one of these:"; find "$TO" -name 'optiondesk-*.backup' | sort | tail -5; exit 1; }
    known "$file" || exit 1
    echo "The server goes back to $(basename "$file"). Everything since then is set aside, not deleted."
    read -r -p "Type restore to go on: " yes; [ "$yes" = restore ] || { echo "Nothing was changed."; exit 1; }
    opened "$file" | remote "$SCRIPT restore"
    echo "Sign in again in the app. Run deploy/forward-prices.command again, so that live prices come in."
    echo "These devices can sign in. Is one of them lost? Then run on the server: sudo ~/optiondesk/deploy/passkey.sh remove NUMBER"
    for _ in $(seq 20); do remote "sudo ~/optiondesk/deploy/passkey.sh list" < /dev/null 2>/dev/null && break; sleep 3; done ;;
  *) echo "usage: bash deploy/get-backup.command [rehearse | restore FILE]"; exit 2 ;;
esac
