"""Fail if the repo tracks a secret, a token, account data or market data (house rule 7; PBI S0-02 AC1).

    python tools/check_no_secrets.py            # checks `git ls-files`
    python tools/check_no_secrets.py a b c      # checks the given paths (tests)

Three checks: file names that must never be committed; lines matching tools/secret_patterns.txt; real server
addresses (sslip.io / nip.io, dashed or dotted). Every finding names the file and line; the matched text is never
printed. Fails closed: a listed path that is not a readable regular file, or is too large to scan, is a finding.
Binary files are scanned byte for byte, and UTF-16 files are decoded first.
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

PATTERNS_FILE = Path(__file__).resolve().parent / "secret_patterns.txt"

BAD_NAMES = re.compile(
    r"(^|/)(secrets\.(ya?ml|toml|json)|\.env(\..+)?|\.envrc|[^/]+\.env|config\.json|token\.json|access_token[^/]*\.json"
    r"|\.secret_key|kite_session[^/]*|credentials\.json|\.netrc|settings\.local\.json)$"
    r"|\.(pem|key|p12|pfx|jks|keystore|kdbx|db|sqlite3?|duckdb|parquet|feather|h5|pkl|pickle)$"
    r"|^(data|runs|runtime|store)/",
    re.IGNORECASE,
)
ALLOWED = {".env.example"}  # compared case-insensitively
# a real-looking server address in sslip.io form; placeholders use 203-0-113-x (TEST-NET-3) or <...>
ADDRESS = re.compile(r"(?i)\b(?!203[-.]0[-.]113[-.])\d{1,3}([-.])\d{1,3}\1\d{1,3}\1\d{1,3}\.(sslip|nip)\.io\b")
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
    return [p for p in paths if BAD_NAMES.search(p) and p.rsplit("/", 1)[-1].lower() not in ALLOWED]


def _texts(path: str) -> tuple[list[str], Finding | None]:
    """The views of a file to scan: its bytes one-to-one (latin-1), plus UTF-16 text when it has a UTF-16 BOM."""
    p = Path(path)
    try:
        if p.is_symlink() or not p.is_file():
            return [], Finding(path, 0, "not a regular file; cannot prove it is clean")
        if p.stat().st_size > MAX_BYTES:
            return [], Finding(path, 0, f"larger than {MAX_BYTES} bytes; too large to scan, keep it out of the repo")
        data = p.read_bytes()
    except OSError as e:
        return [], Finding(path, 0, f"cannot be read ({e.strerror}); cannot prove it is clean")
    views = [data.decode("latin-1")]
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        views.append(data.decode("utf-16", errors="replace"))
    return views, None


def content_findings(paths: list[str], patterns: list[tuple[str, re.Pattern[str]]] | None = None) -> list[Finding]:
    patterns = load_patterns() if patterns is None else patterns
    found: set[Finding] = set()
    for p in paths:
        views, problem = _texts(p)
        if problem:
            found.add(problem)
        for text in views:
            for n, line in enumerate(text.split("\n"), 1):
                for name, rx in patterns:
                    if rx.search(line):
                        found.add(Finding(p, n, f"looks like a secret ({name}); value not shown"))
                if ADDRESS.search(line):
                    found.add(Finding(p, n, "real server address (use 203-0-113-10.sslip.io or "
                                            "<your-ip-with-dashes>.sslip.io)"))
    return sorted(found, key=lambda f: (f.path, f.line, f.what))


def tracked_files() -> list[str]:
    """`git ls-files -z`: keeps paths with spaces and non-ASCII names whole."""
    out = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout
    return [p.decode("utf-8", errors="surrogateescape") for p in out.split(b"\0") if p]


def addresses(paths: list[str]) -> list[str]:
    """Files holding a real server address (kept for callers of the first version)."""
    return sorted({f.path for f in content_findings(paths, patterns=[]) if "server address" in f.what})


def main(argv: list[str]) -> int:
    paths = argv or tracked_files()
    bad = bad_paths(paths)
    hits = content_findings(paths)
    for p in bad:
        print(f"{p}:0: must not be in the repo (secret, account or market data file)")
    for f in hits:
        print(f)
    return 1 if bad or hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
