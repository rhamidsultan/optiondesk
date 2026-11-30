"""Create the GitHub labels, milestones and issues for the seed PBIs in backlog/pbi/.

    python tools/seed_backlog.py --repo rhamidsultan/optiondesk [--dry-run]

Idempotent: an issue whose title already exists is skipped. Writes backlog/issue-map.json (key -> issue number)
and rewrites dependency keys (S0-04, F-01, ...) into issue links in each new issue.
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PBI_DIR = ROOT / "backlog" / "pbi"

LABELS = {
    "type:story": "1d76db", "type:bug": "d73a4a", "type:spike": "c5def5", "type:chore": "bfdadc",
    "status:new": "ededed", "status:refining": "fbca04", "status:ready-for-owner": "0e8a16", "needs-owner": "b60205",
    "r0": "c2e0c6", "r1": "fef2c0", "r2": "f9d0c4", "r3": "b60205", "nn": "5319e7",
    "epic:delivery-setup": "006b75", "epic:market-rules": "006b75", "epic:data": "006b75",
}
MILESTONES = {"sprint-0": "Sprint 0 — delivery setup", "v0.1": "v0.1 Foundations"}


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
    for name, color in LABELS.items():
        gh(["label", "create", name, "--color", color, "--force", "--repo", a.repo], a.dry_run)
    for p in items:
        for r in p.get("requirements") or []:
            gh(["label", "create", f"req:{r}", "--color", "ededed", "--force", "--repo", a.repo], a.dry_run)
    for title in MILESTONES.values():
        try:
            gh(["api", f"repos/{a.repo}/milestones", "-f", f"title={title}"], a.dry_run)
        except subprocess.CalledProcessError:
            pass  # exists
    existing = {} if a.dry_run else {
        i["title"]: i["number"] for i in json.loads(gh(["issue", "list", "--repo", a.repo, "--state", "all",
                                                         "--limit", "500", "--json", "title,number"], False))}
    issue_of: dict[str, int] = {}
    for p in items:
        if p["title"] in existing:
            issue_of[p["key"]] = existing[p["title"]]
            continue
        args = ["issue", "create", "--repo", a.repo, "--title", p["title"], "--body", body_for(p, issue_of),
                "--milestone", MILESTONES[p["release"]]]
        for label in labels_for(p):
            args += ["--label", label]
        url = gh(args, a.dry_run).strip()
        if url:
            issue_of[p["key"]] = int(url.rsplit("/", 1)[-1])
    if not a.dry_run:
        (ROOT / "backlog" / "issue-map.json").write_text(json.dumps(issue_of, indent=1))
    print(f"{len(items)} PBIs; {len(issue_of)} issues mapped")


if __name__ == "__main__":
    main()
