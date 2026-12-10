"""Fail if the repo tracks a secret, a token, account data or market data (house rule 7; PBI S0-02 AC1).

    python tools/check_no_secrets.py            # checks `git ls-files`
    python tools/check_no_secrets.py a b c      # checks the given paths (tests)

Three checks: file names that must never be committed; lines matching tools/secret_patterns.txt; real server
addresses in sslip.io form. Every finding names the file and line. The matched text is never printed.
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PATTERNS_FILE = Path(__file__).resolve().parent / "secret_patterns.txt"

BAD_NAMES = re.compile(
    r"(^|/)(secrets\.ya?ml|\.env(\..+)?|config\.json|token\.json|access_token[^/]*\.json|\.secret_key|kite_session\.json)$"
    r"|\.(pem|key|db|sqlite3?|parquet)$"
    r"|^(data|runs|runtime|store)/"
)
ALLOWED = {".env.example"}
# a real-looking server address in sslip.io form; placeholders use 203-0-113-x (TEST-NET-3) or <...>
ADDRESS = re.compile(r"\b(?!203-0-113-)\d{1,3}-\d{1,3}-\d{1,3}-\d{1,3}\.sslip\.io\b")
MAX_BYTES = 5_000_000


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    what: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.what}"


def load_patterns(path: Path = PATTERNS_FILE) -> list[tuple[str, re.Pattern[str]]]:
    out = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        name, _, regex = raw.partition("\t")
        if not regex:
            raise ValueError(f"{path}: line without a TAB between name and regex: {name!r}")
        out.append((name.strip(), re.compile(regex)))
    return out


def bad_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if BAD_NAMES.search(p) and p.rsplit("/", 1)[-1] not in ALLOWED]


def _text(path: str) -> str | None:
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size > MAX_BYTES:
            return None
        data = p.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:
        return None  # binary
    return data.decode("utf-8", errors="replace")


def content_findings(paths: list[str], patterns: list[tuple[str, re.Pattern[str]]] | None = None) -> list[Finding]:
    patterns = load_patterns() if patterns is None else patterns
    found = []
    for p in paths:
        text = _text(p)
        if text is None:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            for name, rx in patterns:
                if rx.search(line):
                    found.append(Finding(p, n, f"looks like a secret ({name}); value not shown"))
            if ADDRESS.search(line):
                found.append(Finding(p, n, "real server address (use 203-0-113-10.sslip.io or "
                                           "<your-ip-with-dashes>.sslip.io)"))
    return found


def addresses(paths: list[str]) -> list[str]:
    """Files holding a real server address (kept for callers of the first version)."""
    return sorted({f.path for f in content_findings(paths, patterns=[]) if "server address" in f.what})


def main(argv: list[str]) -> int:
    paths = argv or subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    bad = bad_paths(paths)
    hits = content_findings(paths)
    for p in bad:
        print(f"{p}:0: must not be in the repo (secret, account or market data file)")
    for f in hits:
        print(f)
    return 1 if bad or hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
