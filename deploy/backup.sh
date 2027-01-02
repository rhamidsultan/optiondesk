#!/usr/bin/env bash
# Backups of what this server knows: paper sessions, backtests, alerts, passkeys (P-27, #116). Run as root:
#     sudo deploy/backup.sh now         one backup, as the timer makes every night
#     sudo deploy/backup.sh list        what there is, and what has reached the Mac
#     sudo deploy/backup.sh undo        back to what was there before the last restore
#     sudo deploy/backup.sh drop-old    delete for good what restores have set aside
#     ... setup | sent NAME | rehearse | restore    used by deploy/get-backup.command on the Mac
# A backup is encrypted for a key that is only on the Mac: this server cannot open it. Left out: sign-ins, links for new
# devices and the key with which prices are handed in; they are made anew. Prices are not in it: their originals are on
# the Mac. `rehearse` and `restore` take an opened backup on standard input.
set -euo pipefail
umask 077
FOLDER=/var/lib/optiondesk/backups
CERT=/etc/optiondesk/backup.crt
HERE=/usr/local/sbin/optiondesk-backup
KEEP=14
LEFT_OUT=(sessions passkey_links auth_challenges auth_attempts auth_blocks feed_key)
OWN=backups  # what is known about the backups is no part of them
TRIAL=optiondesk-rehearsal
NAME='^optiondesk-[0-9]{8}T[0-9]{6}Z\.backup$'  # a name comes back from the database, so it is checked every time
WORK="" DB=""
STOPPED=()

die() { echo "backup: $*" >&2; exit 1; }
[ "$(id -u)" -eq 0 ] || die "run as root (sudo)"
part() { docker ps -q --filter label=com.docker.compose.project=optiondesk --filter "label=com.docker.compose.service=$1"; }

clean() {  # nothing of an opened copy stays, also none of a run that was cut off
  rm -rf "$FOLDER"/.work.*
  docker rm -fv "$TRIAL" >/dev/null 2>&1 || true  # with its volume: it held everything
  [ -n "$DB" ] || return 0
  docker exec "$DB" rm -f /tmp/od.dump /tmp/od.known || true
  ask "DROP DATABASE IF EXISTS coming_back" postgres 2>/dev/null || true
}
finish() {
  [ "${#STOPPED[@]}" -eq 0 ] || docker start "${STOPPED[@]}" >/dev/null || echo "backup: start the parts again: sudo deploy/deploy.sh" >&2
  clean
}

begin() {  # a folder of our own, and nobody else at it
  install -d -m 0700 "$FOLDER"
  exec 9> "$FOLDER/.lock"
  flock -w 120 9 || die "another backup or rehearsal is running"
  DB=$(part db)
  [ -n "$DB" ] || die "the database is not running; deploy a version first"
  clean
  trap finish EXIT
  WORK=$(mktemp -d "$FOLDER/.work.XXXXXX")
}
# never reads standard input: an opened backup may be waiting there
ask() { docker exec "$DB" psql -v ON_ERROR_STOP=1 -U optiondesk -d "${2:-optiondesk}" -Atqc "$1" < /dev/null; }
note() {  # what the page Health reads; an old version of the app may not have the table yet
  ask "SET client_min_messages = warning; CREATE TABLE IF NOT EXISTS $OWN (
       name text PRIMARY KEY, made_at timestamptz NOT NULL DEFAULT now(), bytes bigint NOT NULL, sha256 text NOT NULL, sent_at timestamptz, rehearsed_at timestamptz)"
}

left_out_sql() { local t; for t in "${LEFT_OUT[@]}" "$OWN"; do printf "'%s'," "$t"; done | sed 's/,$//'; }
# One line for each table: its name, its rows, and a number that changes with any of their contents.
SUMS="SELECT format('SELECT %L, count(*), coalesce(sum(hashtextextended(t::text, 0)::numeric), 0) FROM %I t', tablename, tablename)
  FROM pg_tables WHERE schemaname = 'public' AND tablename NOT IN ($(left_out_sql)) ORDER BY tablename"
SAME="SET TimeZone = 'UTC'; SET extra_float_digits = 1; SET DateStyle = 'ISO';"

now() {
  local name="$1" flags=() t size sum
  [ -s "$CERT" ] || die "no key yet: run deploy/get-backup.command on the Mac"
  size=$(ask "SELECT pg_database_size('optiondesk') / 1024")
  [ "$(df -k --output=avail "$FOLDER" | tail -1)" -gt $((size * 4 + 500000)) ] || die "there is too little room on the disk"
  for t in "${LEFT_OUT[@]}"; do flags+=("--exclude-table-data=public.$t"); done
  # the copy and the sums see the same moment: both use one snapshot
  docker exec -i "$DB" psql -v ON_ERROR_STOP=1 -U optiondesk -d optiondesk -Atq > "$WORK/sums" <<SQL
BEGIN ISOLATION LEVEL REPEATABLE READ;
$SAME
SELECT pg_export_snapshot() AS snap \\gset
\\setenv SNAP :snap
\\! pg_dump -U optiondesk -d optiondesk -Fc --no-owner --no-privileges --exclude-table=public.$OWN ${flags[*]} --snapshot="\$SNAP" -f /tmp/od.dump || rm -f /tmp/od.dump
$SUMS \\gexec
COMMIT;
SQL
  docker exec "$DB" cat /tmp/od.dump > "$WORK/dump" || die "the database could not be copied"
  [ -s "$WORK/dump" ] && [ -s "$WORK/sums" ] || die "the database could not be copied"
  tar -C "$WORK" -cf "$WORK/all.tar" dump sums
  openssl smime -encrypt -binary -aes256 -outform DER -in "$WORK/all.tar" -out "$WORK/$name" "$CERT"
  sum=$(sha256sum "$WORK/$name" | cut -d' ' -f1); size=$(stat -c %s "$WORK/$name")
  mv "$WORK/$name" "$FOLDER/$name"
  note
  ask "INSERT INTO $OWN (name, bytes, sha256) VALUES ('$name', $size, '$sum')"
  # the oldest go, but never one that has not reached the Mac unless there are more than twice as many
  local old; old=$(ask "SELECT name FROM (SELECT name, sent_at, row_number() OVER (ORDER BY made_at DESC) n FROM $OWN) x
                        WHERE n > $KEEP * 2 OR n > $KEEP AND sent_at IS NOT NULL")
  for t in $old; do
    [[ "$t" =~ $NAME ]] || continue
    rm -f "${FOLDER:?}/$t"; ask "DELETE FROM $OWN WHERE name = '$t'"
  done
  echo "backup: $name, $((size / 1024)) KB"
}

open_it() {  # an opened backup from standard input
  cat > "$WORK/all.tar"
  tar -C "$WORK" -xf "$WORK/all.tar" dump sums || die "this is not an opened backup"
}
compare() {  # compare <container> <database>: does it hold what the backup says?
  docker exec -i "$1" psql -v ON_ERROR_STOP=1 -U optiondesk -d "$2" -Atq > "$WORK/found" <<SQL
$SAME
$SUMS \\gexec
SQL
  diff "$WORK/sums" "$WORK/found" >&2 || die "the restored database is not what the backup says"
  local t rows
  for t in "${LEFT_OUT[@]}"; do
    rows=$(docker exec "$1" psql -U optiondesk -d "$2" -Atqc "SELECT CASE WHEN to_regclass('public.$t') IS NULL THEN 0 ELSE
      (xpath('/row/n/text()', query_to_xml('SELECT count(*) AS n FROM $t', false, true, '')))[1]::text::int END")
    [ "$rows" = 0 ] || die "the backup holds $t, which must never be in one"
  done
}
no_keys() {  # a last look for what should never be there
  docker exec -i "$TRIAL" pg_restore -f - < "$WORK/dump" > "$WORK/text"
  if grep -qE 'KITE_|(^|[^0-9])[0-9]{8,10}:[A-Za-z0-9_-]{35}($|[^A-Za-z0-9_-])' "$WORK/text"; then
    die "the backup holds something that looks like a broker or alert key"
  fi
}
said() { awk -F'|' '{rows += $2} END {print NR " tables, " rows " rows, all as in the backup"}' "$WORK/sums"; }

rehearse() {  # into a database of its own, without any network, that is thrown away
  local image
  open_it
  image=$(docker inspect -f '{{.Image}}' "$DB")
  docker run -d --name "$TRIAL" --network none --memory 500m -e POSTGRES_USER=optiondesk -e POSTGRES_DB=optiondesk \
    -e POSTGRES_HOST_AUTH_METHOD=trust "$image" >/dev/null
  for _ in $(seq 60); do  # it starts twice: the first time without a port
    docker exec "$TRIAL" pg_isready -q -h 127.0.0.1 -U optiondesk 2>/dev/null && break; sleep 1
  done
  docker exec -i "$TRIAL" pg_restore -U optiondesk -d optiondesk --no-owner --exit-on-error < "$WORK/dump"
  compare "$TRIAL" optiondesk
  no_keys
  note
  ask "UPDATE $OWN SET rehearsed_at = now() WHERE name = '$1'"
  echo "backup: the rehearsal worked: $(said)"
}

others() {  # every running part but the database
  local all
  all=$(docker ps -q --filter label=com.docker.compose.project=optiondesk) || die "docker does not answer"
  mapfile -t STOPPED < <(grep -v "^$DB" <<<"$all" || true)
}
swap() {  # swap <database>: it becomes the one that is used; the present one is set aside. All parts stand still meanwhile.
  local aside
  aside="before_$(date -u +%Y%m%d_%H%M%S)"
  trap '' PIPE HUP INT TERM  # the Mac's line may drop now: this goes on to its end, and `finish` starts the parts again
  others
  [ "${#STOPPED[@]}" -eq 0 ] || docker stop -t 20 "${STOPPED[@]}" >/dev/null
  docker exec -i "$DB" psql -v ON_ERROR_STOP=1 -U optiondesk -d postgres -q <<SQL || die "NOT done; everything is as it was"
SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('optiondesk', '$1') \\g /dev/null
BEGIN;
ALTER DATABASE optiondesk RENAME TO $aside;
ALTER DATABASE $1 RENAME TO optiondesk;
COMMIT;
SQL
  echo "backup: what was there before is kept as the database $aside; go back to it with: sudo deploy/backup.sh undo"
}
set_aside() { ask "SELECT datname FROM pg_database WHERE datname ~ '^before_[0-9_]+\$' ORDER BY datname DESC" postgres; }

restore() {  # the real thing. What was there stays, under another name.
  open_it
  ask "CREATE DATABASE coming_back OWNER optiondesk" postgres
  docker exec -i "$DB" pg_restore -U optiondesk -d coming_back --no-owner --exit-on-error < "$WORK/dump"
  compare "$DB" coming_back
  note  # what is known about the backups is not in one; it goes along
  docker exec "$DB" sh -c "pg_dump -U optiondesk -d optiondesk --no-owner -t public.$OWN -f /tmp/od.known &&
    psql -v ON_ERROR_STOP=1 -q -U optiondesk -d coming_back -f /tmp/od.known" >/dev/null
  swap coming_back
  echo "backup: restored: $(said)"
}
undo() {
  local last
  last=$(set_aside | head -1)
  [ -n "$last" ] || die "nothing was set aside"
  swap "$last"
}
drop_old() {  # what restores have set aside
  local name
  for name in $(set_aside); do ask "DROP DATABASE $name" postgres; echo "backup: $name is deleted"; done
}

setup() {  # the Mac's public key on standard input, and the timer
  local new
  new=$(mktemp); cat > "$new"
  openssl x509 -in "$new" -noout -checkend 0 >/dev/null || { rm -f "$new"; die "this is not a certificate"; }
  install -o root -g root -m 0644 "$new" "$CERT"; rm -f "$new"
  install -d -m 0700 "$FOLDER"
  [ "$(readlink -f "$0")" = "$HERE" ] || install -o root -g root -m 0755 "$0" "$HERE"
  cat > /etc/systemd/system/optiondesk-backup.service <<UNIT
[Unit]
Description=optiondesk: nightly backup, encrypted for the Mac
After=docker.service
[Service]
Type=oneshot
ExecStart=$HERE now
UNIT
  cat > /etc/systemd/system/optiondesk-backup.timer <<UNIT
[Unit]
Description=optiondesk: nightly backup
[Timer]
OnCalendar=*-*-* 17:15:00 UTC
Persistent=true
[Install]
WantedBy=timers.target
UNIT
  systemctl daemon-reload && systemctl enable --now optiondesk-backup.timer >/dev/null 2>&1
  echo "backup: every night at 20:15 Qatar time"
}

[ -z "${2:-}" ] || [[ "$2" =~ $NAME ]] || die "bad name"
case "${1:-}" in
  setup) setup ;;
  now) begin; now "optiondesk-$(date -u +%Y%m%dT%H%M%SZ).backup" ;;
  list) begin; note; ask "SELECT name, pg_size_pretty(bytes), 'on the Mac: ' || coalesce(to_char(sent_at, 'YYYY-MM-DD'), 'no'),
          'rehearsed: ' || coalesce(to_char(rehearsed_at, 'YYYY-MM-DD'), 'no') FROM $OWN ORDER BY made_at DESC LIMIT $KEEP" ;;
  waiting) begin; note; ask "SELECT name || ' ' || sha256 FROM $OWN WHERE sent_at IS NULL AND name ~ '$NAME'
          ORDER BY made_at DESC LIMIT $KEEP" ;;
  read) [ -n "${2:-}" ] || die "which one?"; cat "$FOLDER/$2" ;;
  sent) [ -n "${2:-}" ] || die "which one?"; begin; ask "UPDATE $OWN SET sent_at = now() WHERE name = '$2'" ;;
  rehearse) begin; rehearse "${2:-}" ;;
  restore) begin; restore ;;
  undo) begin; undo ;;
  drop-old) begin; drop_old ;;
  *) echo "usage: sudo deploy/backup.sh now | list | undo | drop-old" >&2; exit 2 ;;
esac
