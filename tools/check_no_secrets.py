"""Fail if the repo tracks a secret, a token, account data or market data (house rule 7).

    python tools/check_no_secrets.py            # checks `git ls-files`
    python tools/check_no_secrets.py a b c      # checks the given paths (tests)
"""
from __future__ import annotations

import re
import subprocess
import sys

BAD_NAMES = re.compile(
    r"(^|/)(secrets\.ya?ml|\.env(\..+)?|config\.json|token\.json|access_token[^/]*\.json|\.secret_key|kite_session\.json)$"
    r"|\.(pem|key|db|sqlite3?|parquet)$"
    r"|^(data|runs|runtime|store)/"
)
ALLOWED = {".env.example"}
# a real-looking server address in sslip.io form; placeholders use 203-0-113-x (TEST-NET-3) or <...>
ADDRESS = re.compile(r"\b(?!203-0-113-)\d{1,3}-\d{1,3}-\d{1,3}-\d{1,3}\.sslip\.io\b")


def bad_paths(paths: list[str]) -> list[str]:
    return [p for p in paths if BAD_NAMES.search(p) and p.rsplit("/", 1)[-1] not in ALLOWED]


def addresses(paths: list[str]) -> list[str]:
    found = []
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="ignore") as f:
                if ADDRESS.search(f.read()):
                    found.append(p)
        except (IsADirectoryError, FileNotFoundError):
            continue
    return found


def main(argv: list[str]) -> int:
    paths = argv or subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
    bad = bad_paths(paths)
    addr = addresses(paths)
    for p in bad:
        print(f"Must not be in the repo: {p}")
    for p in addr:
        print(f"Real server address in: {p} (use 203-0-113-10.sslip.io or <your-ip-with-dashes>.sslip.io)")
    return 1 if bad or addr else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
