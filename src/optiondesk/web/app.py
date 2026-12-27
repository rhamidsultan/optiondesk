"""Minimal web app: /health, /version and the base page that shows which environment this is (PBI S0-04 AC7)."""
from __future__ import annotations

import html
import importlib

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from optiondesk import __version__
from optiondesk import env as _env

BASE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>optiondesk · {label}</title></head>
<body style="margin:0;font-family:Inter,system-ui,sans-serif;background:#F6F7F8;color:#14171A">
{bar}
<main style="padding:20px"><h1 style="font-size:22px;margin:0 0 6px">optiondesk</h1>
<p style="margin:0;color:#5B6470">Environment: <b>{label}</b> · version {version}</p></main>
</body></html>"""

NOT_LIVE_BAR = (
    '<div data-env-bar="not-live" role="status" style="background:#1D4ED8;color:#fff;font-weight:600;'
    'font-size:13px;padding:8px 20px">{label}: not live, no real orders</div>'
)
LIVE_BAR = (
    '<div data-env-bar="live" role="status" style="background:#B4400A;color:#fff;font-weight:600;'
    'font-size:13px;padding:8px 20px">LIVE: real money</div>'
)


def build_info() -> tuple[str, str]:
    """(version, commit) written into the image at build time (S0-05); never read from the process environment."""
    try:
        build = importlib.import_module("optiondesk._build")
    except ModuleNotFoundError:
        return __version__, "unknown"
    return str(build.VERSION), str(build.COMMIT)


def create_app(environment: _env.Environment | None = None, commit: str | None = None,
               version: str | None = None) -> FastAPI:
    environment = environment or _env.current()
    built_version, built_commit = build_info()
    commit = commit or built_commit
    version = version or built_version
    app = FastAPI(title="optiondesk", version=version, docs_url=None, redoc_url=None, openapi_url=None)
    label = environment.name.upper()

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/version")
    def version_info() -> dict[str, str]:
        return {"env": environment.name, "commit": commit, "version": version}

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        bar = LIVE_BAR if environment.is_live else NOT_LIVE_BAR.format(label=label)
        return BASE.format(label=label, bar=bar, version=html.escape(version))

    return app
