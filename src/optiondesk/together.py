"""python -m optiondesk.together: all parts of optiondesk on one computer, for a developer (#227).

On a server each part is a container of its own (deploy/compose.yaml) and nothing starts anything else.
"""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
from collections.abc import Sequence

BACKTEST, PAPER = ("-m", "optiondesk.backtest.worker"), ("-m", "optiondesk.paper.runner")
ALERTS = ("-m", "optiondesk.alerts.worker")
WEB = ("-m", "uvicorn", "optiondesk.web.app:create_app", "--factory")


class Helper:
    """Keeps one program running, and starts it again when it ends."""

    def __init__(self, command: Sequence[str], wait: float = 5, **environment: str) -> None:
        self._command, self._environment = [sys.executable, *command], os.environ | environment
        self._wait, self._ended = wait, threading.Event()
        self._process: subprocess.Popen[bytes] | None = None
        self._thread = threading.Thread(target=self._keep, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def _keep(self) -> None:
        while not self._ended.is_set():
            self._process = subprocess.Popen(self._command, env=self._environment)
            self._process.wait()
            self._ended.wait(self._wait)

    def end(self) -> None:
        self._ended.set()
        if self._process and self._process.poll() is None:
            self._process.terminate()
        self._thread.join(10)


def main(arguments: Sequence[str]) -> int:
    """The arguments go to the web server, for example `--port 8011`."""
    parts, ended = [Helper((*WEB, *arguments))], threading.Event()
    if os.environ.get("OD_DATABASE_URL") and os.environ.get("OD_PRICES"):
        parts += [Helper(BACKTEST), Helper(PAPER), Helper(ALERTS)]
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: ended.set())
    for part in parts:
        part.start()
    ended.wait()
    for part in parts:
        part.end()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
