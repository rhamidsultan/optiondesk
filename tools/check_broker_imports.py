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
- module loaders (runpy, importlib.util/machinery, pkgutil, imp, zipimport), sys.modules[<not a literal>];
- patching the guard (`env.current = …`, `BrokerGateway._guard = …`, setattr on them), naming
  "_transport", "import_module" or "__import__" in a string, passing import_module/__import__ around;
- object.__setattr__/__delattr__, writes through vars(…)[…] or .__dict__[…], type(…, (BrokerGateway,), …);
- any symlink inside SRC_DIR, any .pyc/.pyo outside __pycache__, and any file that cannot be read or parsed.
The raw bytes of every file (Python or not, decoded as UTF-8, UTF-16 and Latin-1) are also searched for the hosts and
for `kiteconnect`.
A static scan cannot see strings built at runtime (join, format, config). The real backstop is the runtime SDK block
and keeping `kiteconnect` and Kite credentials off non-live hosts, both in the broker adapter PBI (v1.0).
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
LOADERS = {"runpy", "imp", "zipimport", "importlib.util", "importlib.machinery", "pkgutil"}
PY_SUFFIXES = {".py", ".pyw", ".pyi"}
GUARD_OWNERS = {"BrokerGateway", "gateway", "env", "_env"}
GUARD_ATTRS = {"_guard", "_transport", "ENV_FILE", "kite_transport"}  # distinctive enough to flag on any object
GUARD_MODULES = {"optiondesk.env": "env", "optiondesk.broker.gateway": "gateway"}
SENSITIVE_STRINGS = {"_transport", "_guard", "import_module", "__import__", "BrokerGateway"}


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
    if isinstance(node, ast.FormattedValue) and node.format_spec is None:
        return _const_str(node.value)
    if isinstance(node, ast.JoinedStr):
        parts = [_const_str(v) for v in node.values]
        if all(p is not None for p in parts):
            return "".join(p for p in parts if p is not None)
    return None


def _patches_guard(target: ast.AST, owners: set[str]) -> bool:
    """`gateway.BrokerGateway._guard = …`, `env.current = …`, `vars(env)["current"] = …` and the like."""
    if isinstance(target, ast.Attribute):
        return target.attr in GUARD_ATTRS or _name(target.value) in owners
    if isinstance(target, ast.Subscript):  # writes through vars(x)[…] or x.__dict__[…]
        base = target.value
        if isinstance(base, ast.Call) and _name(base.func) == "vars":
            return True
        return isinstance(base, ast.Attribute) and base.attr == "__dict__"
    return False


def _hosts_in_raw(path: Path, data: bytes) -> list[Violation]:
    """Search the raw bytes too: catches any spelling or encoding the AST pass does not see as one string."""
    found = []
    for enc in ("utf-8", "utf-16", "latin-1"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        for m in HOSTS.finditer(text):
            found.append(Violation(path, text.count("\n", 0, m.start()) + 1, f"names a broker host: {m.group(0)}"))
        for m in re.finditer(SDK, text, re.I):
            found.append(Violation(path, text.count("\n", 0, m.start()) + 1, f"mentions {SDK}"))
    return found


def _scan_python(path: Path, source: bytes) -> list[Violation]:
    try:
        tree = ast.parse(source, filename=str(path))  # bytes: Python honours any coding line
    except (SyntaxError, ValueError) as e:
        return [Violation(path, getattr(e, "lineno", 0) or 0, "file does not parse; cannot prove it is clean")]
    found: list[Violation] = []

    def flag(node: ast.AST, why: str) -> None:
        found.append(Violation(path, getattr(node, "lineno", 0), why))

    dynamic = set(DYNAMIC_IMPORT)
    gateway_names = {"BrokerGateway"}
    owners = set(GUARD_OWNERS)
    called: set[int] = set()
    for node in ast.walk(tree):  # aliases first: `from importlib import import_module as im`, `… as B`
        if isinstance(node, ast.ImportFrom) and node.module == "importlib":
            for a in node.names:
                if a.name == "import_module" and a.asname:
                    dynamic.add(a.asname)
        if isinstance(node, ast.ImportFrom):
            for a in node.names:
                if a.name == "BrokerGateway" and a.asname:
                    gateway_names.add(a.asname)
                if a.name in {"env", "gateway"}:  # from optiondesk import env as X, from .. import env
                    owners.add(a.asname or a.name)
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in GUARD_MODULES and a.asname:  # import optiondesk.env as X
                    owners.add(a.asname)
        if isinstance(node, ast.Call):
            called.add(id(node.func))

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == SDK:
                    flag(node, f"import {a.name}")
                elif a.name in LOADERS or a.name.split(".")[0] in LOADERS:
                    flag(node, f"import {a.name} (module loader)")
        elif isinstance(node, ast.ImportFrom):
            root = (node.module or "").split(".")[0]
            if root == SDK:
                flag(node, f"from {node.module} import …")
            elif root in LOADERS or (node.module or "") in LOADERS or (
                    node.module == "importlib" and any(a.name in {"util", "machinery"} for a in node.names)):
                flag(node, f"from {node.module} import … (module loader)")
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
            targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else [node.target]
            if any(_patches_guard(t, owners | gateway_names) for t in targets):
                flag(node, "patches the environment guard or the gateway")
        elif isinstance(node, ast.Call):
            fn = _name(node.func)
            if fn in {"setattr", "delattr"} and node.args and _name(node.args[0]) in owners | gateway_names:
                flag(node, f"{fn}() on the environment guard or the gateway")
            if fn in {"__setattr__", "__delattr__"}:
                flag(node, f"{fn}() call (bypasses frozen or slotted objects)")
            if fn == "type" and len(node.args) == 3 and isinstance(node.args[1], ast.Tuple) \
                    and any(_name(b) in gateway_names for b in node.args[1].elts):
                flag(node, "type() builds a BrokerGateway subclass")
            if fn in CODE_EXEC and (isinstance(node.func, ast.Name) or fn != "compile"):  # not re.compile
                flag(node, f"{fn}() call")
            elif fn in dynamic:
                arg = node.args[0] if node.args else next((k.value for k in node.keywords if k.arg == "name"), None)
                mod = _const_str(arg) if arg is not None else None
                if mod is None:
                    flag(node, f"{fn}() with a module name that is not a string literal")
                elif mod.split(".")[0] == SDK:
                    flag(node, f"{fn}({mod!r})")
        elif isinstance(node, ast.Attribute) and node.attr in {"util", "machinery"} \
                and _name(node.value) == "importlib":
            flag(node, f"importlib.{node.attr} (module loader)")
        elif isinstance(node, ast.Subscript) and isinstance(node.value, ast.Attribute) \
                and node.value.attr == "modules" and _name(node.value.value) == "sys" \
                and _const_str(node.slice) is None:
            flag(node, "sys.modules[...] with a name that is not a string literal")
        elif isinstance(node, ast.Attribute) and node.attr == "_transport":
            flag(node, "reaches into the gateway's ._transport")
        elif isinstance(node, ast.ClassDef):
            if any(_name(b) in gateway_names for b in node.bases):
                flag(node, f"class {node.name} subclasses BrokerGateway")

        if isinstance(node, (ast.Name, ast.Attribute)) and _name(node) in dynamic and id(node) not in called:
            flag(node, f"{_name(node)} passed around instead of called with a literal")

        if isinstance(node, ast.Constant) and isinstance(node.value, bytes):
            raw = node.value.decode("latin-1")
            if SDK in raw.lower() or HOSTS.search(raw):
                flag(node, "bytes literal names the broker SDK or a host")
        s = _const_str(node) if isinstance(node, (ast.Constant, ast.BinOp, ast.JoinedStr)) else None
        if s is not None:
            if SDK in s.lower():
                flag(node, f"string mentions {SDK}")
            if s in SENSITIVE_STRINGS:
                flag(node, f"string names {s} (getattr/vars/__dict__ access)")
            if HOSTS.search(s):
                flag(node, "string names a broker host")
    # de-duplicate (a joined string is seen as a BinOp and as its parts)
    return sorted(set(found), key=lambda v: (v.line, v.text))


def violations(src: Path) -> list[Violation]:
    found: list[Violation] = []
    for path in sorted(src.rglob("*")):
        if path.is_symlink():  # rglob does not follow linked folders; Python does
            found.append(Violation(path, 0, "symlink inside src; cannot prove what it points to is clean"))
            continue
        if not path.is_file():
            continue
        if path.relative_to(src) == ALLOWED:
            continue
        if path.suffix in {".pyc", ".pyo"}:
            if path.parent.name == "__pycache__":
                continue  # Python's own cache of a scanned source file
            # Python imports a sourceless .pyc from a package folder
            found.append(Violation(path, 0, "compiled file outside __pycache__; cannot prove it is clean"))
            continue
        try:
            data = path.read_bytes()
        except OSError as e:
            found.append(Violation(path, 0, f"cannot be read ({e.strerror}); cannot prove it is clean"))
            continue
        if path.suffix in PY_SUFFIXES:
            found.extend(_scan_python(path, data))
        found.extend(_hosts_in_raw(path, data))
    return sorted(set(found), key=lambda v: (str(v.path), v.line, v.text))


def main(argv: list[str]) -> int:
    bad = violations(Path(argv[0]) if argv else Path("src"))
    for v in bad:
        print(f"{v.path}:{v.line}: broker SDK or host outside optiondesk/broker/gateway.py: {v.text}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
