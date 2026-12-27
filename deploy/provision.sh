#!/usr/bin/env bash
# Prepare a fresh Ubuntu 24.04 server as optiondesk STAGING (PBI S0-06, #20). Run as root:
#     sudo deploy/provision.sh --env staging              # do it
#     deploy/provision.sh --env staging --dry-run         # only the checks and the plan; changes nothing
# Staging can never trade: no KITE_* anywhere, OD_ENV=staging in a root-owned /etc/optiondesk/env, and the host
# firewall rejects connections to the broker from the host and from every container.
# Live is provisioned by the v1.0 live PBI, never by this script.
set -euo pipefail

ENV_NAME=""
DRY=0
ETC=/etc/optiondesk
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
# shellcheck disable=SC1091
. "$HERE/lib.sh"

die() { echo "provision: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
  case "$1" in
    --env) ENV_NAME=${2:-}; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    --etc-dir) ETC=${2:-}; shift 2 ;;  # tests only, and only with --dry-run
    *) die "unknown argument: $1" ;;
  esac
done

[ "$ENV_NAME" = staging ] || die "--env must be staging (live is provisioned by the v1.0 live PBI)"
if [ "$ETC" != /etc/optiondesk ] && [ "$DRY" -ne 1 ]; then die "--etc-dir is only allowed with --dry-run"; fi

# 1. No broker credentials anywhere this server can see them.
if kite_env_present; then die "a KITE_* variable is set in this shell; staging must never hold broker credentials"; fi
if [ -e "$ETC/env" ]; then
  [ -f "$ETC/env" ] && [ ! -L "$ETC/env" ] || die "$ETC/env is not a regular file"
  if grep -qE '^[[:space:]]*(export[[:space:]]+)?KITE_' "$ETC/env"; then die "$ETC/env contains a KITE_* line"; fi
  if grep -qE '^[[:space:]]*OD_ENV=live[[:space:]]*$' "$ETC/env"; then die "$ETC/env says live; refusing to turn a live server into staging"; fi
fi

if [ "$DRY" -eq 1 ]; then
  cat <<PLAN
provision (dry run): checks passed. Would:
  - install docker, the compose plugin, nftables and curl if missing
  - write $ETC/env (root:root 0644) with OD_ENV=staging, and $ETC/db_password (root:root 0600) if missing
  - install the broker egress block (nftables table inet optiondesk_egress, refreshed every 10 min)
  - check that api.kite.trade and kite.zerodha.com refuse connections from this host
PLAN
  exit 0
fi

[ "$(id -u)" -eq 0 ] || die "run as root (sudo)"

# 2. Packages.
need=()
command -v docker >/dev/null || need+=(docker.io)
docker compose version >/dev/null 2>&1 || need+=(docker-compose-v2)
command -v nft >/dev/null || need+=(nftables)
command -v curl >/dev/null || need+=(curl)
if [ ${#need[@]} -gt 0 ]; then
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 update -q
  DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=300 install -y -q "${need[@]}"
fi
systemctl enable --now docker >/dev/null 2>&1 || true

# 3. The environment file: root-owned, written atomically, staging only.
install -d -o root -g root -m 0755 "$ETC"
[ "$(stat -c '%U:%a' /etc)" = "root:755" ] || die "/etc must be root-owned 0755"
tmp=$(mktemp "$ETC/.env.XXXXXX")
printf '# managed by deploy/provision.sh (S0-06); staging can never trade\nOD_ENV=staging\n' > "$tmp"
chown root:root "$tmp"; chmod 0644 "$tmp"; mv -f "$tmp" "$ETC/env"
if [ ! -s "$ETC/db_password" ]; then
  (umask 077; openssl rand -hex 24 > "$ETC/db_password")
fi
chown root:root "$ETC/db_password"; chmod 0600 "$ETC/db_password"

# 4. Broker egress block, for the host and for containers, kept fresh by a timer.
install -o root -g root -m 0755 "$HERE/egress-block.sh" /usr/local/sbin/optiondesk-egress-block
cat > /etc/systemd/system/optiondesk-egress-block.service <<UNIT
[Unit]
Description=optiondesk: reject connections to the broker (staging can never trade)
After=network-online.target
Wants=network-online.target
Before=docker.service
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/optiondesk-egress-block
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/optiondesk-egress-block.timer <<UNIT
[Unit]
Description=optiondesk: refresh the broker egress block
[Timer]
OnBootSec=30s
OnUnitActiveSec=10min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable optiondesk-egress-block.service >/dev/null  # at boot, before Docker starts any container
systemctl enable --now optiondesk-egress-block.timer >/dev/null
/usr/local/sbin/optiondesk-egress-block

# 5. Prove it, and re-check the file we wrote.
host_blocked || die "the broker block is not proven; this server is not ready"
grep -qx 'OD_ENV=staging' "$ETC/env" || die "$ETC/env does not say OD_ENV=staging"
if grep -q 'KITE_' "$ETC/env"; then die "$ETC/env mentions KITE_"; fi
echo "provision: staging ready. Next: sudo deploy/deploy.sh <version>"
