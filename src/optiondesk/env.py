"""Which environment this process runs in: dev, test, staging or live (PBI S0-04, #18).

Rules:
- `live` comes only from the root-owned file /etc/optiondesk/env, never from the process environment.
- A live file that is not owned by root, or is group- or world-writable, stops the app.
- If the process sets OD_ENV and it differs from the file, or says live with no file, the app stops.
- With no file, a known non-live OD_ENV is used; anything else (unset, typo) runs as dev, with a warning.
"""
from __future__ import annotations

import logging
import os
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("optiondesk.env")

ENV_FILE = Path("/etc/optiondesk/env")
NAMES = ("dev", "test", "staging", "live")


class EnvironmentError_(RuntimeError):
    """The environment cannot be trusted; the app must not start."""


@dataclass(frozen=True)
class Environment:
    name: str

    def __post_init__(self) -> None:
        if self.name not in NAMES:
            raise ValueError(f"unknown environment {self.name!r}")

    @property
    def is_live(self) -> bool:
        return self.name == "live"


def _unsafe_mode(mode: int) -> bool:
    return bool(mode & (stat.S_IWGRP | stat.S_IWOTH))


def _read_file(path: Path) -> str | None:
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("OD_ENV="):
            return line.split("=", 1)[1].strip()
    return ""


def resolve(env_file: Path = ENV_FILE, environ: Mapping[str, str] | None = None, root_uid: int = 0) -> Environment:
    """Work out the environment. `root_uid` is only changed by tests (a temp file can't be owned by root)."""
    environ = os.environ if environ is None else environ
    file_value = _read_file(env_file)
    process_value = environ.get("OD_ENV")

    if file_value == "live":
        st = env_file.stat()
        if st.st_uid != root_uid or _unsafe_mode(st.st_mode):
            raise EnvironmentError_("env file must be owned by root and not group- or world-writable")

    if process_value is not None and process_value != "":
        if file_value is None:
            if process_value.strip().lower() == "live":
                raise EnvironmentError_("environment mismatch: live needs the root-owned env file")
        elif process_value != file_value:
            raise EnvironmentError_(f"environment mismatch: file says {file_value!r}, process says {process_value!r}")

    value = file_value if file_value is not None else process_value
    if value in NAMES:
        return Environment(value)
    log.warning("environment not set: running as dev")
    return Environment("dev")


@lru_cache(maxsize=1)
def current() -> Environment:
    """The process's environment, resolved once at first use."""
    return resolve()
