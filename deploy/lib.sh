# shellcheck shell=bash
# Shared by provision.sh and deploy.sh (PBI S0-06, #20). Sourced, never run.

BROKER_HOSTS=(api.kite.trade kite.zerodha.com)

# True (0) if a KITE_* variable is set in this shell or in any program that started it. sudo removes the caller's
# variables before a script sees them, but they stay readable in the parent processes.
kite_env_present() {
  if grep -q '^KITE_' <<<"$(compgen -e)"; then return 0; fi
  local pid=$$ vars
  while [ "$pid" -gt 1 ]; do
    if [ -r "/proc/$pid/environ" ]; then
      vars=$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null || true)
      if grep -q '^KITE_' <<<"$vars"; then return 0; fi
    fi
    pid=$(awk '/^PPid:/{print $2}' "/proc/$pid/status" 2>/dev/null || true)
    pid=${pid:-0}
  done
  return 1
}

# True (0) only if this host is refused by every broker host. curl 7 = found the address, could not connect;
# anything else (no DNS, a timeout, any HTTP answer) proves nothing and counts as a failure.
host_blocked() {
  local h rc
  for h in "${BROKER_HOSTS[@]}"; do
    rc=0
    curl -s --max-time 5 -o /dev/null "https://$h" || rc=$?
    [ "$rc" -eq 7 ] || { echo "broker block not proven on this host: https://$h gave curl code $rc, want 7 (refused)" >&2; return 1; }
  done
}

# The same proof inside a container, as Python source: every address must be refused or have no route,
# at least one must be refused, and a name that does not resolve is a failure.
# shellcheck disable=SC2034
CONTAINER_PROBE='
import errno, socket, sys
for host in sys.argv[1:]:
    refused = False
    for fam, kind, proto, _, addr in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        s = socket.socket(fam, kind, proto)
        s.settimeout(5)
        try:
            s.connect(addr)
        except OSError as e:
            if e.errno == errno.ECONNREFUSED:
                refused = True
            elif e.errno not in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EADDRNOTAVAIL):
                sys.exit(f"{host}: not proven: {e!r}")
        else:
            sys.exit(f"{host}: reachable")
        finally:
            s.close()
    if not refused:
        sys.exit(f"{host}: no address refused the connection")
print("blocked")
'

# For a part that must have no way out at all: every address outside has no route.
# shellcheck disable=SC2034
NO_WAY_OUT='
import errno, socket, sys
for host in ("1.1.1.1", "8.8.8.8"):
    try:
        socket.create_connection((host, 443), 5).close()
    except OSError as e:
        if e.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH) or isinstance(e, TimeoutError):
            continue
    sys.exit(1)
'

# Print this server's web address and remember it: passkeys are tied to it, so it must not change by itself.
# First use: <public-ip-with-dashes>.sslip.io, from the cloud's own metadata.
server_host() {  # server_host <etc dir>
  local file=$1/host host ip token
  if [ ! -s "$file" ]; then
    token=$(curl -s --max-time 5 -X PUT http://169.254.169.254/latest/api/token \
              -H 'X-aws-ec2-metadata-token-ttl-seconds: 60' || true)
    ip=$(curl -s --max-time 5 -H "X-aws-ec2-metadata-token: $token" \
           http://169.254.169.254/latest/meta-data/public-ipv4 || true)
    [[ "$ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || { echo "cannot find this server's public address; write its web address into $file" >&2; return 1; }
    printf '%s.sslip.io\n' "${ip//./-}" > "$file.tmp" && chmod 0644 "$file.tmp" && mv -f "$file.tmp" "$file"
  fi
  host=$(cat "$file")
  [[ "$host" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]] \
    || { echo "$file does not hold a web address" >&2; return 1; }
  printf '%s\n' "$host"
}
