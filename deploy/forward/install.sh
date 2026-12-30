#!/usr/bin/env bash
# Runs on the Algo Lab server, sent there by deploy/forward-prices.command (PBI P-01, #88).
#     install    forward_prices.py and config.json from ~/.od-forward become the service optiondesk-forward
#     remove     take all of it away
# Its user belongs to no group of Algo Lab. Of /opt, where Algo Lab and the portfolio dashboard live, it sees the
# recordings and itself, nothing more, and it cannot reach the dashboard or the broker's gateway on this machine. It
# cannot write anywhere, gets little of the machine and never slows trading. Algo Lab's own files, services and users
# are not touched.
set -euo pipefail
NAME=optiondesk-forward
HOME_DIR=/opt/$NAME
[ "$(id -u)" -eq 0 ] || { echo "forward: run as root" >&2; exit 1; }

if [ "${1:-}" = remove ]; then
  systemctl disable --now $NAME.service 2>/dev/null || true
  rm -rf "/etc/systemd/system/$NAME.service" "$HOME_DIR"
  systemctl daemon-reload
  if id $NAME >/dev/null 2>&1; then userdel $NAME; fi
  echo "forward: removed"
  exit 0
fi
[ "${1:-}" = install ] || { echo "usage: install | remove" >&2; exit 2; }
from=$(getent passwd "${SUDO_USER:-root}" | cut -d: -f6)/.od-forward
trap 'rm -rf "$from"' EXIT  # the key stays only where the service reads it
folder=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["folder"])' "$from/config.json")
[ -d "$folder" ] || { echo "forward: there are no recordings in $folder" >&2; exit 1; }
id $NAME >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin $NAME
install -d -m 0755 "$HOME_DIR"
install -m 0644 "$from/forward_prices.py" "$HOME_DIR/forward_prices.py"
install -m 0640 -g $NAME "$from/config.json" "$HOME_DIR/config.json"
cat > /etc/systemd/system/$NAME.service <<UNIT
[Unit]
Description=Passes the recorded prices on to optiondesk (paper trading)
After=network-online.target
Wants=network-online.target

[Service]
User=$NAME
ExecStart=/usr/bin/python3 $HOME_DIR/forward_prices.py $HOME_DIR/config.json
Restart=always
RestartSec=30
Nice=15
IOSchedulingClass=idle
CPUQuota=25%
MemoryMax=200M
MemorySwapMax=0
NoNewPrivileges=true
ProtectSystem=strict
TemporaryFileSystem=/opt:ro
BindReadOnlyPaths=$HOME_DIR $folder
IPAddressDeny=localhost link-local 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16
IPAddressAllow=127.0.0.53
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictAddressFamilies=AF_INET AF_INET6
CapabilityBoundingSet=
SystemCallFilter=@system-service

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable $NAME.service >/dev/null 2>&1
systemctl restart $NAME.service
sleep 3
systemctl is-active --quiet $NAME.service || { journalctl -u $NAME.service -n 20 --no-pager >&2; exit 1; }
echo "forward: running"
