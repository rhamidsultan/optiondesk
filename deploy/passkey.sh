#!/usr/bin/env bash
# Passkeys of this server (PBI B-19, #42). Run as root on the server:
#     sudo deploy/passkey.sh add            one link that adds one device, for 15 minutes; cancels an earlier link
#     sudo deploy/passkey.sh list           the devices that can sign in
#     sudo deploy/passkey.sh remove <n>     a lost device: its passkey and its sessions stop at once
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "passkey: run as root (sudo)" >&2; exit 1; }
app=$(docker ps -q --filter label=com.docker.compose.project=optiondesk --filter label=com.docker.compose.service=app)
[ -n "$app" ] || { echo "passkey: optiondesk is not running; deploy a version first" >&2; exit 1; }
exec docker exec "$app" python -m optiondesk.auth.admin "$@"
