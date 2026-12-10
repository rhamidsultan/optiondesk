# Shell helpers for .github/workflows/release.yml (PBI S0-05, #19). Sourced under bash -eo pipefail.
# Needs IMAGE set. Every function fails closed: an unreadable registry is an error, never "same digest".

digest() {  # digest <ref> -> sha256:<64 hex>, or fail
  local d
  d=$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$1")
  [[ "$d" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "::error::no digest for $1" >&2; return 1; }
  printf '%s\n' "$d"
}

digest_or_absent() {  # like digest, but prints "absent" when the registry says the tag does not exist
  local out
  if out=$(docker buildx imagetools inspect --format '{{.Manifest.Digest}}' "$1" 2>&1); then
    [[ "$out" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "::error::no digest for $1" >&2; return 1; }
    printf '%s\n' "$out"
  elif grep -qxF "ERROR: $1: not found" <<<"$out" || grep -qiE '\bMANIFEST_UNKNOWN\b|manifest unknown' <<<"$out"; then
    # only "this tag does not exist"; any other error (auth, network, a 404 from the token service) is an error
    echo absent
  else
    echo "::error::cannot read $1 from the registry: $out" >&2
    return 1
  fi
}

require_revision() {  # require_revision <ref> <sha>: the image says it was built from <sha>
  docker pull -q "$1" >/dev/null
  local rev
  rev=$(docker inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$1")
  [ "$rev" = "$2" ] || { echo "::error::$1 was built from $rev, not $2" >&2; return 1; }
}

tag_digest() {  # tag_digest <digest> <tag>: point IMAGE:<tag> at IMAGE@<digest>; never move an existing tag
  local now
  now=$(digest_or_absent "$IMAGE:$2")
  if [ "$now" = "$1" ]; then echo "$IMAGE:$2 already is $1"; return 0; fi
  [ "$now" = absent ] || { echo "::error::$IMAGE:$2 exists as $now; refusing to move it to $1" >&2; return 1; }
  docker buildx imagetools create --prefer-index=false --tag "$IMAGE:$2" "$IMAGE@$1"
  [ "$(digest "$IMAGE:$2")" = "$1" ] || { echo "::error::$IMAGE:$2 does not match $1 after tagging" >&2; return 1; }
  echo "$IMAGE:$2 -> $1"
}
