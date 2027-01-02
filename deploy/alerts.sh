#!/usr/bin/env bash
# The ways on which optiondesk reaches its owner (#229). Run as root on the server:
#     sudo deploy/alerts.sh telegram    connect your Telegram bot; asks for its key and shows a link to open
#     sudo deploy/alerts.sh watchdog    connect healthchecks.io; asks for the ping address of a check there
#     sudo deploy/alerts.sh show        what is connected
#     sudo deploy/alerts.sh remove telegram|watchdog
# The keys stay in /etc/optiondesk/alerts on this server; only the alerts program can read them.
set -euo pipefail
FOLDER=/etc/optiondesk/alerts
APP_UID=10001  # the user of the image
[ "$(id -u)" -eq 0 ] || { echo "alerts: run as root (sudo)" >&2; exit 1; }
install -d -o "$APP_UID" -g "$APP_UID" -m 0500 "$FOLDER"

keep() {  # keep <file>: what comes in, readable by the alerts program only
  local new
  new=$(mktemp "$FOLDER/.new.XXXXXX")
  cat > "$new"
  if [ ! -s "$new" ]; then rm -f "$new"; return 1; fi
  chown "$APP_UID:$APP_UID" "$new"; chmod 0400 "$new"; mv -f "$new" "$FOLDER/$1"
}

case "${1:-}" in
  telegram)
    box=$(docker ps -q --filter label=com.docker.compose.project=optiondesk --filter label=com.docker.compose.service=alerts)
    [ -n "$box" ] || { echo "alerts: the alerts program is not running; deploy a version first" >&2; exit 1; }
    read -rsp "The key of your bot, from @BotFather (it is not shown): " key; echo >&2
    printf '%s\n' "$key" | docker exec -i "$box" python -m optiondesk.alerts.admin telegram | keep telegram.json
    echo "Connected. In the app: More, Alerts, Send a test." ;;
  watchdog)
    read -rp "The ping address of your check (https://hc-ping.com/...): " address
    [[ "$address" =~ ^https://hc-ping\.com/[0-9a-f-]{36}$ ]] || { echo "alerts: that is not such an address" >&2; exit 1; }
    printf '{"url": "%s"}\n' "$address" | keep watchdog.json
    echo "Connected. Within two minutes the check there turns green." ;;
  show)
    for what in telegram watchdog; do
      if [ -f "$FOLDER/$what.json" ]; then echo "$what: connected"; else echo "$what: not connected"; fi
    done ;;
  remove)
    case "${2:-}" in telegram|watchdog) rm -f "$FOLDER/$2.json"; echo "$2: removed" ;;
      *) echo "use: remove telegram|watchdog" >&2; exit 2 ;; esac ;;
  *) echo "use: telegram | watchdog | show | remove telegram|watchdog" >&2; exit 2 ;;
esac
