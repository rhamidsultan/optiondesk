"""Fail if anything other than optiondesk/broker/gateway.py touches the broker SDK or the broker's hosts (S0-04 AC6).

    python tools/check_broker_imports.py [SRC_DIR]      # default: src

Python files are parsed (AST), not pattern-matched. Outside the gateway it flags:
- any import of `kiteconnect` (also inside `import os, kiteconnect`);
- any dynamic import (`import_module`, `__import__`, however aliased) whose module is not a plain string literal,
  or is `kiteconnect`; any `exec`, `eval` or `compile` call; the string "kiteconnect" anywhere;
- the broker's hosts (`kite.trade`, `zerodha.com`) in any string, including strings joined with `+`
  or implicit concatenation;
- reaching into the gateway: `._transport`, or a class that subclasses BrokerGateway;
- a file that does not parse.
Every other text file under SRC_DIR (yaml, json, html, …) is scanned for the hosts.
A static scan cannot see every trick; blocking the SDK at runtime belongs to the broker adapter PBI (v1.0).
"""
from __future__ import annotations

import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ALLOWED = Path("optiondesk/broker/gateway.py")
SDK = "kiteconnect"
HOSTS = re.compile(r"kite\.trade|zerodha\.com", re.I)
DYNAMIC_IMPORT = {"import_module", "__import__"}
CODE_EXEC = {"exec", "eval", "compile"}


@dataclass(frozen=True)
class Violation:
    path: Path
    line: int
    text: str


def _name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return None


def _const_str(node: ast.AST) -> str | None:
    """A string literal, or literals joined with +; None if any part is not a literal."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _const_str(node.left), _const_str(node.right)
        if left is not None and right is not None:
            return left + right
    if isinstance(node, ast.JoinedStr):
        parts = [_const_str(v) for v in node.values]
        if all(p is not None for p in parts):
            return "".join(p for p in parts if p is not None)
    return None


def _scan_python(path: Path, text: str) -> list[Violation]:
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as e:
        return [Violation(path, e.lineno or 0, "file does not parse; cannot prove it is clean")]
    found: list[Violation] = []

    def flag(node: ast.AST, why: str) -> None:
        found.append(Violation(path, getattr(node, "lineno", 0), why))

    dynamic = set(DYNAMIC_IMPORT)
    for node in ast.walk(tree):  # aliases first: `from importlib import import_module as im`
        if isinstance(node, ast.ImportFrom) and node.module == "importlib":
            for a in node.names:
                if a.name == "import_module" and a.asname:
                    dynamic.add(a.asname)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == SDK:
                    flag(node, f"import {a.name}")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] == SDK:
                flag(node, f"from {node.module} import …")
        elif isinstance(node, ast.Call):
            fn = _name(node.func)
            if fn in CODE_EXEC and (isinstance(node.func, ast.Name) or fn != "compile"):  # not re.compile
                flag(node, f"{fn}() call")
            elif fn in dynamic:
                arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "name"), None)
                mod = _const_str(arg) if arg is not None else None
                if mod is None:
                    flag(node, f"{fn}() with a module name that is not a string literal")
                elif mod.split(".")[0] == SDK:
                    flag(node, f"{fn}({mod!r})")
        elif isinstance(node, ast.Attribute) and node.attr == "_transport":
            flag(node, "reaches into the gateway's ._transport")
        elif isinstance(node, ast.ClassDef):
            if any(_name(b) == "BrokerGateway" for b in node.bases):
                flag(node, f"class {node.name} subclasses BrokerGateway")

        s = _const_str(node) if isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)) else None
        if s is not None:
            if SDK in s.lower():
                flag(node, f"string mentions {SDK}")
            if HOSTS.search(s):
                flag(node, "string names a broker host")
    # de-duplicate (a joined string is seen as a BinOp and as its parts)
    return sorted(set(found), key=lambda v: (v.line, v.text))


def violations(src: Path) -> list[Violation]:
    found: list[Violation] = []
    for path in sorted(p for p in src.rglob("*") if p.is_file()):
        if path.relative_to(src) == ALLOWED or "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binary; data files are not allowed in src anyway
        if path.suffix == ".py":
            found.extend(_scan_python(path, text))
        else:
            for m in HOSTS.finditer(text):
                found.append(Violation(path, text.count("\n", 0, m.start()) + 1, f"names a broker host: {m.group(0)}"))
    return found


def main(argv: list[str]) -> int:
    bad = violations(Path(argv[0]) if argv else Path("src"))
    for v in bad:
        print(f"{v.path}:{v.line}: broker SDK or host outside optiondesk/broker/gateway.py: {v.text}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
