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
AGENT="$HOME/Library/LaunchAgents/com.optiondesk.backup.plist"
HERE="$(cd "$(dirname "$0")" && pwd)/$(basename "$0")"
SCRIPT="sudo ~/optiondesk/deploy/backup.sh"

# shellcheck disable=SC1090
[ -f "$CONF" ] && . "$CONF"
[ -n "${OD_HOST:-}" ] || { echo "No server set. Run deploy/send-prices.command first; it asks which one."; exit 1; }
remote() { ssh -i "$OD_KEY" -o StrictHostKeyChecking=accept-new -o ServerAliveInterval=30 "$OD_HOST" "$@"; }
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
  if [ "$(uname)" = Darwin ]; then  # every evening; if the Mac sleeps then, when it wakes up
    mkdir -p "$(dirname "$AGENT")"
    cat > "$AGENT" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>com.optiondesk.backup</string>
<key>ProgramArguments</key><array><string>/bin/bash</string><string>$HERE</string></array>
<key>StartCalendarInterval</key><dict><key>Hour</key><integer>21</integer><key>Minute</key><integer>0</integer></dict>
<key>StandardOutPath</key><string>$TO/last.log</string><key>StandardErrorPath</key><string>$TO/last.log</string>
</dict></plist>
PLIST
    launchctl unload "$AGENT" 2>/dev/null || true; launchctl load "$AGENT"
    echo "This Mac fetches the newest backup every evening at 21:00, or when it wakes up after that."
  fi
  touch "$TO/.ready"
}

fetch() {
  local name want got=0
  while read -r name want; do
    [ -n "$name" ] || continue
    remote "$SCRIPT read $name" < /dev/null > "$TO/.coming"
    [ "$(sum "$TO/.coming")" = "$want" ] || { echo "$name did not arrive whole; run this again."; exit 1; }
    mv "$TO/.coming" "$TO/$name"
    remote "$SCRIPT sent $name" < /dev/null; got=$((got + 1))
  done <<< "$(remote "$SCRIPT waiting" < /dev/null)"
  find "$TO" -name 'optiondesk-*.backup' | sort -r | tail -n +91 | while read -r old; do rm -f "$old"; done
  echo "$got new. The newest is $(basename "$(newest)"), in $TO."
}

case "${1:-}" in
  "")
    first=0
    if [ ! -e "$TO/.ready" ]; then setup; first=1; remote "$SCRIPT now" < /dev/null; fi
    fetch
    [ "$first" = 0 ] || { echo "Now a rehearsal, to see that it can be restored:"; exec bash "$HERE" rehearse; } ;;
  rehearse)
    file=$(newest); [ -n "$file" ] || { echo "No backup here yet."; exit 1; }
    opened "$file" | remote "$SCRIPT rehearse $(basename "$file")" ;;
  restore)
    file="${2:-}"; [ -f "$file" ] || { echo "Which one? They are in $TO."; exit 1; }
    echo "The server goes back to $(basename "$file"). Everything since then is set aside, not deleted."
    read -r -p "Type restore to go on: " yes; [ "$yes" = restore ] || { echo "Nothing was changed."; exit 1; }
    opened "$file" | remote "$SCRIPT restore"
    echo "Sign in again in the app. Run deploy/forward-prices.command again, so that live prices come in." ;;
  *) echo "usage: bash deploy/get-backup.command [rehearse | restore FILE]"; exit 2 ;;
esac
