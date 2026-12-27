"""The single gateway to the broker (PBI S0-04, #18).

Every broker login, token exchange, order and GTT call goes through BrokerGateway. Outside the live environment
each of them raises NotLiveEnvironment before the transport is touched. The environment is always the process's
own (`optiondesk.env.current()`), checked on every call; no caller can hand in a different one.
This is the only module allowed to import the broker SDK (`kiteconnect`) or name the broker's
hosts; CI enforces that (tools/check_broker_imports.py).
"""
from __future__ import annotations

from typing import Any

from optiondesk import env as _env

GUARDED = (
    "login_url", "generate_session", "renew_access_token",
    "place_order", "modify_order", "cancel_order",
    "place_gtt", "modify_gtt", "delete_gtt",
)


class NotLiveEnvironment(PermissionError):
    """A broker login or order was asked for outside the live environment."""


class BrokerGateway:
    __slots__ = ("_transport",)

    def __init__(self, transport: Any) -> None:
        self._transport = transport

    def _guard(self, action: str) -> None:
        environment = _env.current()
        if not environment.is_live:
            raise NotLiveEnvironment(f"{action} refused: this server is {environment.name}, not live")

    def _call(self, action: str, **kwargs: Any) -> Any:
        self._guard(action)
        return getattr(self._transport, action)(**kwargs)

    def login_url(self, **kw: Any) -> Any:
        return self._call("login_url", **kw)

    def generate_session(self, **kw: Any) -> Any:
        return self._call("generate_session", **kw)

    def renew_access_token(self, **kw: Any) -> Any:
        return self._call("renew_access_token", **kw)

    def place_order(self, **kw: Any) -> Any:
        return self._call("place_order", **kw)

    def modify_order(self, **kw: Any) -> Any:
        return self._call("modify_order", **kw)

    def cancel_order(self, **kw: Any) -> Any:
        return self._call("cancel_order", **kw)

    def place_gtt(self, **kw: Any) -> Any:
        return self._call("place_gtt", **kw)

    def modify_gtt(self, **kw: Any) -> Any:
        return self._call("modify_gtt", **kw)

    def delete_gtt(self, **kw: Any) -> Any:
        return self._call("delete_gtt", **kw)


def kite_transport(**kwargs: Any) -> Any:
    """Build the real Kite Connect client. Refused outside live; the SDK is imported only here and only then."""
    environment = _env.current()
    if not environment.is_live:
        raise NotLiveEnvironment(f"broker client refused: this server is {environment.name}, not live")
    from kiteconnect import KiteConnect  # noqa: PLC0415  (lazy on purpose)

    return KiteConnect(**kwargs)
