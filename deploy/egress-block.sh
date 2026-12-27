#!/usr/bin/env bash
# Reject every outbound connection to the broker from this host and its containers (PBI S0-06 AC6).
# Installed by provision.sh as /usr/local/sbin/optiondesk-egress-block and re-run every 10 minutes, because the
# broker's addresses change. Addresses seen once stay blocked. Fails if no address is known at all.
# Names are not sinkholed in /etc/hosts: that would stop the refresh from learning new addresses, and
# containers do not read the host's /etc/hosts anyway.
set -euo pipefail

HOSTS=(api.kite.trade kite.zerodha.com ws.kite.trade kite.trade zerodha.com)
STATE=${OD_EGRESS_STATE:-/var/lib/optiondesk/broker-addresses}  # the override is for tests
install -d -m 0755 "$(dirname "$STATE")"
touch "$STATE"
# one at a time: the timer and provision.sh can start this at the same moment on a new server
exec 9>"$STATE.lock"
flock -w 60 9

for h in "${HOSTS[@]}"; do
  getent ahosts "$h" | awk '{print $1}' >> "$STATE" || true
done
# keep only real unicast addresses (never 0.0.0.0, ::, or a loopback someone put in /etc/hosts)
grep -vE '^(0\.0\.0\.0|::|127\.|::1$)' "$STATE" | sort -u > "$STATE.new" || true
mv -f "$STATE.new" "$STATE"

v4=$(grep -E '^[0-9]+(\.[0-9]+){3}$' "$STATE" | paste -sd, - || true)
v6=$(grep ':' "$STATE" | paste -sd, - || true)
[ -n "$v4$v6" ] || { echo "egress-block: no broker address known; cannot prove the block" >&2; exit 1; }

{
  echo "table inet optiondesk_egress"
  echo "delete table inet optiondesk_egress"
  echo "table inet optiondesk_egress {"
  echo "  set broker4 { type ipv4_addr; ${v4:+elements = { $v4 }} }"
  echo "  set broker6 { type ipv6_addr; ${v6:+elements = { $v6 }} }"
  # output: the host itself; forward: every container (runs before Docker's own forward rules)
  echo "  chain output  { type filter hook output  priority -10; policy accept; ip daddr @broker4 reject; ip6 daddr @broker6 reject; }"
  echo "  chain forward { type filter hook forward priority -10; policy accept; ip daddr @broker4 reject; ip6 daddr @broker6 reject; }"
  echo "}"
} | nft -f -

echo "egress-block: $(wc -l < "$STATE") broker addresses rejected"
