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

for h in "${HOSTS[@]}"; do   # one "address host" line each
  getent ahosts "$h" | awk -v h="$h" '{print $1, h}' >> "$STATE" || true
done
# keep only real unicast addresses (never 0.0.0.0, ::, or a loopback someone put in /etc/hosts)
grep -vE '^(0\.0\.0\.0|::|127\.[0-9.]*|::1) ' "$STATE" | sort -u > "$STATE.new" || true
mv -f "$STATE.new" "$STATE"

for h in api.kite.trade kite.zerodha.com; do
  grep -q " $h\$" "$STATE" || { echo "egress-block: no address known for $h; cannot prove the block" >&2; exit 1; }
done
v4=$(awk '$1 !~ /:/{print $1}' "$STATE" | sort -u | paste -sd, -)
v6=$(awk '$1 ~ /:/{print $1}' "$STATE" | sort -u | paste -sd, -)
el4=""; [ -z "$v4" ] || el4="elements = { $v4 }"
el6=""; [ -z "$v6" ] || el6="elements = { $v6 }"

{
  echo "table inet optiondesk_egress"
  echo "delete table inet optiondesk_egress"
  echo "table inet optiondesk_egress {"
  echo "  set broker4 { type ipv4_addr; $el4 }"
  echo "  set broker6 { type ipv6_addr; $el6 }"
  # output: the host itself; forward: every container (runs before Docker's own forward rules)
  echo "  chain output  { type filter hook output  priority -10; policy accept; ip daddr @broker4 reject; ip6 daddr @broker6 reject; }"
  echo "  chain forward { type filter hook forward priority -10; policy accept; ip daddr @broker4 reject; ip6 daddr @broker6 reject; }"
  echo "}"
} | nft -f -

echo "egress-block: $(awk '{print $1}' "$STATE" | sort -u | wc -l) broker addresses rejected"
