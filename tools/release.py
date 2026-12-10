"""Release checks for the image workflow (PBI S0-05, #19). One image per version, built once, promoted unchanged.

    python tools/release.py plan --tag v0.1.0-rc.1 --sha <commit> --repo owner/name   # gate; prints KEY=VALUE
    python tools/release.py smoke --url http://127.0.0.1:8000 --version 0.1.0-rc.1 --commit <sha>

`plan` fails (exit 1, nothing pushed) unless: the tag is vX.Y.Z or vX.Y.Z-rc.N; the commit is on origin/main;
the commit's `checks` run of the ci workflow succeeded; and, for a final tag, an rc tag of the same version points
at the same commit (the final tag only re-labels that rc image).
`smoke` fails unless GET /version answers with that version and commit.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass

TAG = re.compile(r"^v(?P<base>\d+\.\d+\.\d+)(?:-rc\.(?P<rc>[1-9]\d*))?$")
CI_CHECK = "checks"
IMAGE = "ghcr.io/rhamidsultan/optiondesk"


class ReleaseError(RuntimeError):
    pass


@dataclass(frozen=True)
class Release:
    tag: str
    version: str  # tag without the leading v
    base: str  # X.Y.Z
    is_rc: bool


def parse_tag(tag: str) -> Release:
    m = TAG.match(tag)
    if not m:
        raise ReleaseError(f"tag {tag!r} is not vX.Y.Z or vX.Y.Z-rc.N")
    return Release(tag=tag, version=tag[1:], base=m["base"], is_rc=m["rc"] is not None)


def ci_passed(check_runs: dict) -> bool:
    """The latest `checks` run of GitHub Actions on the commit completed with success."""
    runs = [r for r in check_runs.get("check_runs", [])
            if r.get("name") == CI_CHECK and (r.get("app") or {}).get("slug") == "github-actions"]
    if not runs:
        return False
    latest = max(runs, key=lambda r: r.get("id", 0))
    return latest.get("status") == "completed" and latest.get("conclusion") == "success"


def rc_tags_for(release: Release, tags_on_commit: list[str]) -> list[str]:
    return sorted(t for t in tags_on_commit if (m := TAG.match(t)) and m["base"] == release.base and m["rc"])


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True)


def on_main(sha: str) -> bool:
    return _run(["git", "merge-base", "--is-ancestor", sha, "origin/main"]).returncode == 0


def plan(tag: str, sha: str, repo: str) -> dict[str, str]:
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise ReleaseError("commit must be a full 40-character sha")
    release = parse_tag(tag)
    if not on_main(sha):
        raise ReleaseError(f"{tag} points at {sha[:12]}, which is not on main; nothing pushed")
    got = _run(["gh", "api", f"repos/{repo}/commits/{sha}/check-runs?check_name={CI_CHECK}&per_page=100"])
    if got.returncode != 0 or not ci_passed(json.loads(got.stdout or "{}")):
        raise ReleaseError(f"ci `{CI_CHECK}` is not success on {sha[:12]}; nothing pushed")
    out = {"version": release.version, "kind": "rc" if release.is_rc else "final",
           "image": IMAGE, "sha_tag": f"sha-{sha}"}
    if not release.is_rc:
        tags = _run(["git", "tag", "--points-at", sha]).stdout.split()
        rcs = rc_tags_for(release, tags)
        if not rcs:
            raise ReleaseError(f"{tag}: no v{release.base}-rc.N tag on {sha[:12]}; a final tag only promotes an rc")
        out["rc_version"] = rcs[-1][1:]
    return out


def smoke(url: str, version: str, commit: str, tries: int = 30, wait: float = 1.0) -> None:
    last = ""
    for _ in range(tries):
        try:
            with urllib.request.urlopen(f"{url}/version", timeout=3) as r:  # noqa: S310 (local container)
                body = json.loads(r.read())
            if body.get("version") == version and body.get("commit") == commit:
                return
            last = f"/version answered {body}"
            break
        except OSError as e:
            last = str(e)
            time.sleep(wait)
    raise ReleaseError(f"smoke failed: want version={version} commit={commit}; {last}")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--tag", required=True)
    p.add_argument("--sha", required=True)
    p.add_argument("--repo", required=True)
    s = sub.add_parser("smoke")
    s.add_argument("--url", required=True)
    s.add_argument("--version", required=True)
    s.add_argument("--commit", required=True)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "plan":
            for k, v in plan(a.tag, a.sha, a.repo).items():
                print(f"{k}={v}")
        else:
            smoke(a.url, a.version, a.commit)
            print("smoke ok")
    except ReleaseError as e:
        print(f"release refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
