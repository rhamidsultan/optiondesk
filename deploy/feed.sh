#!/usr/bin/env bash
# The key with which another server hands in today's prices (PBI P-01, #88). Run as root on the server:
#     sudo deploy/feed.sh new       a new key; the one before stops working. deploy/forward-prices.command does this
#     sudo deploy/feed.sh show      when it was made and last used
#     sudo deploy/feed.sh remove    nobody can send prices any more
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "feed: run as root (sudo)" >&2; exit 1; }
app=$(docker ps -q --filter label=com.docker.compose.project=optiondesk --filter label=com.docker.compose.service=app)
[ -n "$app" ] || { echo "feed: optiondesk is not running; deploy a version first" >&2; exit 1; }
exec docker exec "$app" python -m optiondesk.paper.admin "$@"
