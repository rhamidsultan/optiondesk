"""Which environment this process runs in: dev, test, staging or live (PBI S0-04, #18).

Rules:
- `live` comes only from the file /etc/optiondesk/env, never from the process environment.
- Whenever that file exists it must be a regular file (not a symlink), owned by root and not group- or
  world-writable, and its folder and the folder above must be owned by root and not group- or world-writable.
  The file is opened once without following symlinks; ownership is checked on the open handle and the content is
  read from the same handle, so the file cannot be swapped between check and read.
- The file holds only blank lines, `#` comments and KEY=VALUE lines. A malformed line or a second OD_ENV stops the app.
- If the process sets OD_ENV and it differs from the file, or says live with no file, the app stops.
- With no file, a known non-live OD_ENV is used; anything else (unset, typo) runs as dev, with a warning.

`current()` caches the answer for the life of the process. Only tests call `current.cache_clear()`.
"""
from __future__ import annotations

import errno
import logging
import os
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

log = logging.getLogger("optiondesk.env")

ENV_FILE = Path("/etc/optiondesk/env")
NAMES = ("dev", "test", "staging", "live")
_LINE = re.compile(r"^[A-Z_][A-Z0-9_]*=.*$")
_MAX_BYTES = 4096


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


def _check_folders(path: Path, root_uid: int) -> None:
    for folder in (path.parent, path.parent.parent):
        try:
            st = os.lstat(folder)
        except OSError as e:
            raise EnvironmentError_(f"env folder {folder} cannot be checked: {e.strerror}") from e
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != root_uid or _unsafe_mode(st.st_mode):
            raise EnvironmentError_(
                f"env folder {folder} must be a real folder owned by root and not group- or world-writable")


def _parse(text: str) -> str:
    value: str | None = None
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if not _LINE.match(line):
            raise EnvironmentError_(f"env file line {n} is not KEY=VALUE")
        key, val = line.split("=", 1)
        if key == "OD_ENV":
            if value is not None:
                raise EnvironmentError_("env file sets OD_ENV more than once")
            value = val.strip()
    return "" if value is None else value


def _read_file(path: Path, root_uid: int) -> str | None:
    """None if there is no file; otherwise the OD_ENV value ("" if absent), after all safety checks."""
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except FileNotFoundError:
        return None
    except OSError as e:
        if e.errno == errno.ELOOP:
            raise EnvironmentError_("env file must not be a symlink") from e
        raise EnvironmentError_(f"env file cannot be opened: {e.strerror}") from e
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise EnvironmentError_("env file must be a regular file")
        if st.st_uid != root_uid or _unsafe_mode(st.st_mode):
            raise EnvironmentError_("env file must be owned by root and not group- or world-writable")
        _check_folders(path, root_uid)
        data = os.read(fd, _MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > _MAX_BYTES:
        raise EnvironmentError_("env file is too large")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as e:
        raise EnvironmentError_("env file is not UTF-8 text") from e
    return _parse(text)


def resolve(env_file: Path | None = None, environ: Mapping[str, str] | None = None,
            root_uid: int = 0) -> Environment:
    """Work out the environment. `root_uid` is only changed by tests (a temp file can't be owned by root)."""
    env_file = ENV_FILE if env_file is None else env_file
    environ = os.environ if environ is None else environ
    file_value = _read_file(env_file, root_uid)
    process_value = environ.get("OD_ENV")

    if process_value is not None and process_value != "":
        if file_value is None:
            if process_value.strip().lower() == "live":
                raise EnvironmentError_("environment mismatch: live needs the root-owned env file")
        elif process_value != file_value:
            known = process_value if process_value in NAMES else "an unknown value"
            raise EnvironmentError_(f"environment mismatch: file says {file_value!r}, process says {known}")

    value = file_value if file_value is not None else process_value
    if value in NAMES:
        return Environment(value)
    log.warning("environment not set: running as dev")
    return Environment("dev")


@lru_cache(maxsize=1)
def current() -> Environment:
    """The process's environment, resolved once at first use."""
    return resolve()
