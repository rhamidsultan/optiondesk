"""Prove on a running server that the broker gateway refuses every login and order here (PBI S0-06 AC4).

    python -m optiondesk.broker.guard_check

Exit 0 only if this process's environment is not live and every guarded call raised NotLiveEnvironment without
reaching the transport. The transport is a recorder: nothing is ever sent anywhere. On live it refuses to run (exit 2),
because there a pass-through would be the correct behaviour and this check would only add noise.
"""
from __future__ import annotations

import sys
from typing import Any

from optiondesk import env
from optiondesk.broker.gateway import GUARDED, BrokerGateway, NotLiveEnvironment


class _Recorder:
    """Stands in for the broker client; records any call that gets past the guard."""

    def __init__(self) -> None:
        self.reached: list[str] = []

    def __getattr__(self, name: str) -> Any:
        def call(**_: Any) -> None:
            self.reached.append(name)

        return call


def run() -> tuple[int, list[str]]:
    here = env.current()
    if here.is_live:
        return 2, ["guard_check: this server is live; the check only runs where orders must be refused"]
    recorder = _Recorder()
    gateway = BrokerGateway(recorder)
    lines, not_refused = [], []
    for method in GUARDED:
        try:
            getattr(gateway, method)()
        except NotLiveEnvironment:
            lines.append(f"refused: {method}")
        else:
            not_refused.append(method)
    if not_refused or recorder.reached:
        lines.append(f"guard_check FAILED on {here.name}: not refused {not_refused}, reached {recorder.reached}")
        return 1, lines
    lines.append(f"guard_check ok: {here.name}, {len(GUARDED)} broker calls refused, none reached the transport")
    return 0, lines


def main() -> int:
    code, lines = run()
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    sys.exit(main())
