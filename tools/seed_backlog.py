"""Create the GitHub labels, milestones and issues for the seed PBIs in backlog/pbi/.

    python tools/seed_backlog.py --repo rhamidsultan/optiondesk [--dry-run]

Idempotent: an issue whose title already exists is skipped. Writes backlog/issue-map.json (key -> issue number)
and rewrites dependency keys (S0-04, F-01, ...) into issue links in each new issue.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PBI_DIR = ROOT / "backlog" / "pbi"

LABELS = {
    "type:story": "1d76db", "type:bug": "d73a4a", "type:spike": "c5def5", "type:chore": "bfdadc",
    "status:new": "ededed", "status:refining": "fbca04", "status:ready-for-owner": "c2e0c6", "status:ready": "0e8a16",
    "needs-owner": "b60205", "design": "c5def5",
    "r0": "c2e0c6", "r1": "fef2c0", "r2": "f9d0c4", "r3": "b60205", "nn": "5319e7",
}
EPIC_COLOR = "006b75"
MILESTONES = {
    "sprint-0": "Sprint 0 — delivery setup",
    "v0.1": "v0.1 Foundations — price the straddle",
    "v0.2": "v0.2 Backtest the straddle",
    "v0.3": "v0.3 Tune the straddle",
    "v0.4": "v0.4 Paper-trade the straddle",
    "v1.0": "v1.0 Trade the straddle live",
    "v1.x": "v1.x Beyond the straddle",
}
RENAMED = {"v0.1 Foundations": "v0.1 Foundations — price the straddle"}


def load() -> list[dict]:
    items = []
    for path in sorted(PBI_DIR.glob("*.md")):
        text = path.read_text()
        _, front, body = text.split("---", 2)
        meta = yaml.safe_load(front)
        meta["body"] = body.strip()
        meta["path"] = path.name
        items.append(meta)
    return items


def gh(args: list[str], dry: bool) -> str:
    if dry:
        print("gh", " ".join(args))
        return ""
    return subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout


def api(method: str, path: str, fields: list[str], dry: bool, ok_codes: tuple[str, ...] = ()) -> str:
    """REST call through `gh api` (GraphQL is not used, so this works where only REST is allowed)."""
    for attempt in range(4):
        try:
            out = gh(["api", "-X", method, path, *fields], dry)
            if method == "POST" and not dry:
                time.sleep(1)  # stay under GitHub's secondary rate limit for content creation
            return out
        except subprocess.CalledProcessError as e:
            err = e.stderr or ""
            if any(c in err for c in ok_codes):
                return ""
            if attempt < 3 and ("rate limit" in err.lower() or "403" in err or "429" in err):
                time.sleep(60 * (attempt + 1))
                continue
            raise
    return ""


def labels_for(p: dict) -> list[str]:
    status = "status:ready-for-owner" if str(p.get("review", "")).startswith("READY") else "status:refining"
    out = [f"type:{p['type']}", status, p["risk"], "epic:" + p["epic"].lower().replace(" ", "-")]
    if p.get("nn"):
        out.append("nn")
    out += [f"req:{r}" for r in p.get("requirements") or []]
    return out


def body_for(p: dict, issue_of: dict[str, int]) -> str:
    deps = ", ".join(f"#{issue_of[d]}" if d in issue_of else d for d in p.get("depends") or []) or "none"
    reqs = ", ".join(p.get("requirements") or []) or "none (delivery)"
    head = (f"**Key:** {p['key']} · **Release:** {p['release']} · **Risk:** {p['risk']} · **Size:** {p['size']}\n"
            f"**Requirements:** {reqs}{' (NN)' if p.get('nn') else ''} · **Depends on:** {deps}\n"
            f"**Reviewers:** {', '.join(p.get('reviewers') or []) or 'owner'}"
            f" · **Backlog review:** {p.get('review', 'new')}\n\n")
    return head + p["body"] + f"\n\n_Seeded from `backlog/pbi/{p['path']}`._"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    items = load()
    r, dry = a.repo, a.dry_run
    wanted = dict(LABELS)
    for p in items:
        for req in p.get("requirements") or []:
            wanted[f"req:{req}"] = "ededed"
    for p in items:
        wanted["epic:" + p["epic"].lower().replace(" ", "-")] = EPIC_COLOR
    for name, color in wanted.items():
        api("POST", f"repos/{r}/labels", ["-f", f"name={name}", "-f", f"color={color}"], dry, ("422",))
    old = {} if dry else {m["title"]: m["number"] for m in json.loads(
        api("GET", f"repos/{r}/milestones?state=all&per_page=100", [], False))}
    for before, after in RENAMED.items():
        if before in old:
            api("PATCH", f"repos/{r}/milestones/{old[before]}", ["-f", f"title={after}"], dry)
    for title in MILESTONES.values():
        api("POST", f"repos/{r}/milestones", ["-f", f"title={title}"], dry, ("422",))
    ms = {} if dry else {m["title"]: m["number"] for m in json.loads(
        api("GET", f"repos/{r}/milestones?state=all&per_page=100", [], False))}
    existing: dict[str, int] = {}
    for page in ([] if dry else [1, 2, 3]):
        for i in json.loads(api("GET", f"repos/{r}/issues?state=all&per_page=100&page={page}", [], False)):
            if "pull_request" not in i:
                existing[i["title"]] = i["number"]
    issue_of: dict[str, int] = {}
    for p in items:
        if p["title"] in existing:
            issue_of[p["key"]] = existing[p["title"]]
            continue
        fields = ["-f", f"title={p['title']}", "-f", f"body={body_for(p, issue_of)}"]
        if ms:
            fields += ["-F", f"milestone={ms[MILESTONES[p['release']]]}"]
        for label in labels_for(p):
            fields += ["-f", f"labels[]={label}"]
        out = api("POST", f"repos/{r}/issues", fields, dry)
        if out:
            issue_of[p["key"]] = json.loads(out)["number"]
    if not dry:
        (ROOT / "backlog" / "issue-map.json").write_text(json.dumps(issue_of, indent=1) + "\n")
    print(f"{len(items)} PBIs; {len(issue_of)} issues mapped")


if __name__ == "__main__":
    main()
