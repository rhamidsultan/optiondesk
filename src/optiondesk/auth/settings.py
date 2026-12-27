"""Sign-in settings, read once at start (PBI B-19, #42)."""
from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass

from optiondesk.env import Environment

_ORIGIN = re.compile(r"^(https?)://([a-z0-9](?:[a-z0-9.-]*[a-z0-9])?)(:\d{1,5})?$")


class SettingsError(RuntimeError):
    """The sign-in settings are unsafe or incomplete; the app must not start."""


@dataclass(frozen=True)
class AuthSettings:
    database_url: str
    origin: str  # what the browser shows: https://<address>, or http://localhost:<port> in dev and test
    session_hours: float = 12

    @property
    def https(self) -> bool:
        return self.origin.startswith("https://")

    @property
    def host(self) -> str:
        """As browsers send it in the Host header."""
        return self.origin.split("://", 1)[1]

    @property
    def rp_id(self) -> str:
        """The name passkeys are tied to. If it changes, every passkey stops working."""
        return self.host.split(":", 1)[0]

    @property
    def cookie(self) -> str:
        return "__Host-od_session" if self.https else "od_session"


def load(environment: Environment, environ: Mapping[str, str] | None = None) -> AuthSettings | None:
    """None when no database is set: then only /health and /version answer."""
    environ = os.environ if environ is None else environ
    url = environ.get("OD_DATABASE_URL", "")
    served = environment.name in ("staging", "live")
    if not url:
        if served:
            raise SettingsError(f"{environment.name} needs OD_DATABASE_URL")
        return None
    origin = environ.get("OD_PUBLIC_ORIGIN", "") or ("" if served else "http://localhost:8000")
    match = _ORIGIN.match(origin)
    if not match:
        raise SettingsError("OD_PUBLIC_ORIGIN must look like https://<address>")
    if match[1] != "https" and (served or match[2] != "localhost"):
        raise SettingsError("OD_PUBLIC_ORIGIN must be https (http is only for localhost in dev and test)")
    try:
        hours = float(environ.get("OD_SESSION_HOURS") or 12)
    except ValueError as e:
        raise SettingsError("OD_SESSION_HOURS must be a number") from e
    if not 0 < hours <= 168:
        raise SettingsError("OD_SESSION_HOURS must be above 0 and at most 168")
    return AuthSettings(url, origin, hours)
