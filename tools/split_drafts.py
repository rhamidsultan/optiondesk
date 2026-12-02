"""Turn compact PBI drafts (backlog/drafts/*.md) into one PBI file each in backlog/pbi/.

Draft format, one block per PBI:

    === E-07 | story | Engine | v0.2 | r1 | M | BT-01, DATA-06 | nn | deps: F-08, E-06 | reviewers: backtest-auditor
    title: Decisions use only data known at the time; fills come after it
    story: As a researcher, I want ..., so that ...
    AC1 Given ..., When ..., Then ...
    AC2 ...
    out: what is left out (optional)
    note: anything else (optional)
    levels: unit, golden

`nn` may be `-`. Test cases are written by test-designer when the release is refined.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEAD = re.compile(r"^=== (.+)$", re.M)
REVIEW = "review: round 1 fixes applied; round 2 with test-designer at release refinement"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:48].rstrip("-")


def parse(block: str) -> dict:
    lines = block.strip().splitlines()
    parts = [p.strip() for p in lines[0].split("|")]
    key, typ, epic, release, risk, size, reqs, nn = parts[:8]
    meta = {"key": key, "type": typ, "epic": epic, "release": release, "risk": risk, "size": size,
            "requirements": [r.strip() for r in reqs.split(",") if r.strip() and r.strip() != "-"],
            "nn": nn == "nn", "depends": [], "reviewers": []}
    for p in parts[8:]:
        name, _, value = p.partition(":")
        name = {"deps": "depends"}.get(name.strip(), name.strip())
        meta[name] = [v.strip() for v in value.split(",") if v.strip()]
    body: dict[str, list[str]] = {"ac": [], "out": [], "note": []}
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        if re.match(r"AC\d+ ", line):
            body["ac"].append(line)
        else:
            name, _, value = line.partition(":")
            body.setdefault(name.strip(), []).append(value.strip())
    meta["title"] = body["title"][0]
    meta["story"] = body["story"][0]
    meta["ac"] = body["ac"]
    meta["out"] = body["out"]
    meta["note"] = body["note"]
    meta["levels"] = body.get("levels", [""])[0]
    return meta


def render(m: dict) -> str:
    def lst(xs: list[str]) -> str:
        return "[" + ", ".join(xs) + "]"
    front = [
        "---", f"key: {m['key']}", f"title: {json.dumps(m['title'], ensure_ascii=False)}", f"type: {m['type']}",
        f"epic: {m['epic']}",
        f"release: {m['release']}", f"risk: {m['risk']}", f"size: {m['size']}",
        f"requirements: {lst(m['requirements'])}",
    ]
    if m["nn"]:
        front.append("nn: true")
    front += [f"reviewers: {lst(m['reviewers'])}", REVIEW, f"depends: {lst(m['depends'])}",
              "---"]
    body = ["## Story", m["story"], "", "## Acceptance criteria", *[f"- {a}" for a in m["ac"]]]
    if m["out"]:
        body += ["", "## Out of scope", *m["out"]]
    if m["note"]:
        body += ["", "## Notes", *m["note"]]
    body += ["", "## Test cases",
             f"Written by test-designer when release {m['release']} is refined. Expected levels: {m['levels']}."]
    return "\n".join(front + body) + "\n"


def main(argv: list[str]) -> int:
    files = [Path(a) for a in argv] or sorted((ROOT / "backlog" / "drafts").glob("*.md"))
    keys = set()
    for f in files:
        chunks = HEAD.split(f.read_text())[1:]
        for head, rest in zip(chunks[0::2], chunks[1::2], strict=True):
            m = parse(head + "\n" + rest)
            if m["key"] in keys:
                raise SystemExit(f"duplicate key {m['key']}")
            keys.add(m["key"])
            out = ROOT / "backlog" / "pbi" / f"{m['key']}-{slug(m['title'])}.md"
            out.write_text(render(m))
    print(f"{len(keys)} PBIs written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
