"""The web app: /health, /version, sign-in with a passkey, and the first page (PBI S0-04 AC7, B-19).

Everything is closed unless it is listed in OPEN: a new page or API needs a session without anyone remembering to ask.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import psycopg
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from optiondesk import env as _env
from optiondesk.alerts.store import Alerts
from optiondesk.auth import settings as _settings
from optiondesk.auth.passkeys import Passkeys, Refused, device_name
from optiondesk.auth.store import Store
from optiondesk.backtest.runs import CannotRun, Runs
from optiondesk.backups import Backups
from optiondesk.beats import Beats
from optiondesk.build import build_info
from optiondesk.paper.admin import FeedKey
from optiondesk.paper.intake import MOST_SENT, Intake, NotTaken, folder_of
from optiondesk.paper.sessions import Refused as PaperRefused
from optiondesk.paper.sessions import Sessions
from optiondesk.prices.store import Store as PriceStore
from optiondesk.web import (
    alerts_page,
    backtest_page,
    compare_page,
    home_page,
    pages,
    paper_page,
    prices_page,
    results_page,
    rules_page,
    runs_page,
    straddle_page,
)

log = logging.getLogger("optiondesk.web")
STATIC = Path(__file__).parent / "static"
MAX_BODY = 32_768

CHECKS = frozenset({"/health", "/version"})  # for the server's own checks: no HTTPS, no sign-in, no data
FONTS = frozenset({"/static/plex.woff2", "/static/plex-ext.woff2"})
OPEN = CHECKS | FONTS | {"/signin", "/enrol", "/static/app.css", "/static/app.js", "/api/auth/sign-in/options",
                 "/api/auth/sign-in", "/api/auth/enrol/options", "/api/auth/enrol",
                 "/api/feed"}  # the last one asks for a key of its own (P-01, #88)
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                               "font-src 'self'; "
                               "img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Robots-Tag": "noindex",
}
TOO_MANY = "Too many failed tries. Wait 15 minutes, then try again."


def client_address(request: Request, behind_proxy: bool) -> str:
    """Who is asking. Behind our own web server (the only way in from outside) it is the last address that server added.
    An IPv6 device can change its address freely inside its /64, so that is counted as one."""
    raw = request.client.host if request.client else ""
    if behind_proxy:
        raw = request.headers.get("x-forwarded-for", raw).rsplit(",", 1)[-1].strip()
    try:
        ip = ipaddress.ip_address(raw)
    except ValueError:
        return "unknown"
    return str(ipaddress.ip_network(f"{ip}/64", strict=False)) if ip.version == 6 else str(ip)


def create_app(environment: _env.Environment | None = None, commit: str | None = None, version: str | None = None,
               settings: _settings.AuthSettings | None = None, store: Store | None = None,
               prices: Path | None = None) -> FastAPI:
    if environment is None:
        environment = _env.current()
        settings = settings or _settings.load(environment)
    environ = environment
    built_version, built_commit = build_info()
    commit = commit or built_commit
    version = version or built_version
    if settings and store is None:
        store = Store(settings.database_url)
    auth = Passkeys(settings, store) if settings and store else None
    prices = prices or (Path(os.environ["OD_PRICES"]) if os.environ.get("OD_PRICES") else None)
    price_store = PriceStore(prices) if prices else None
    live = folder_of(environ)  # today's prices, handed in (P-01, #88)
    paper_store = PriceStore(prices, also=live) if prices else None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if auth:
            await run_in_threadpool(auth.store.create_schema)
            await run_in_threadpool(Runs(auth.settings.database_url).create_schema)
            await run_in_threadpool(Sessions(auth.settings.database_url).create_schema)
            for keeper in (FeedKey, Alerts, Beats):
                await run_in_threadpool(keeper(auth.settings.database_url).create_schema)
        yield

    app = FastAPI(title="optiondesk", version=version, docs_url=None, redoc_url=None, openapi_url=None,
                  lifespan=lifespan)

    def refuse(request: Request, status: int, title: str, text: str) -> Response:
        if request.scope["path"].startswith("/api/"):
            return JSONResponse({"error": text}, status)
        return HTMLResponse(pages.message(environ, title, text), status)

    async def gate(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        path = request.scope["path"]
        if path in CHECKS and request.method in ("GET", "HEAD"):
            return await call_next(request)
        if auth is None:
            return refuse(request, 503, "Not set up", "Sign-in is not set up here: there is no database.")
        cfg = auth.settings
        # AC4: only over HTTPS, only at our own address, and changes only from our own pages
        if request.headers.getlist("host") != [cfg.host]:
            return refuse(request, 421, "Wrong address", "This is not the address of this app.")
        if cfg.https and request.headers.getlist("x-forwarded-proto") != ["https"]:
            return refuse(request, 403, "HTTPS only", "Open this app with https://.")
        if request.method not in ("GET", "HEAD") and request.headers.getlist("origin") != [cfg.origin]:
            return refuse(request, 403, "Refused", "This request did not come from the app's own page.")
        request.state.address = client_address(request, cfg.https)
        if path not in OPEN:
            token = request.cookies.get(cfg.cookie, "")
            session = await run_in_threadpool(auth.store.session, token)  # also without a cookie: no database, no page
            if session is None:
                if path.startswith("/api/"):
                    return JSONResponse({"error": "Sign in first."}, 401)
                return RedirectResponse("/signin", 303)
            request.state.session = session
        return await call_next(request)

    @app.middleware("http")
    async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        try:
            response = await gate(request, call_next)
        except psycopg.OperationalError as e:  # fail closed: without the database nobody is signed in
            log.error("database not available: %s", type(e).__name__)
            response = refuse(request, 503, "Not available", "The database does not answer. Try again in a minute.")
        except Exception:
            log.exception("request failed")  # the path and trace; never the body, a link or a cookie
            response = refuse(request, 500, "Something went wrong", "The server had a problem. Try again in a minute.")
        for name, value in HEADERS.items():
            response.headers[name] = value
        if request.url.path in FONTS and response.status_code == 200:  # the same for everybody, and large
            response.headers["Cache-Control"] = "public, max-age=2592000"
        if auth and auth.settings.https:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, e: HTTPException) -> Response:
        title = "Not found" if e.status_code == 404 else "Refused"
        return refuse(request, e.status_code, title, "There is nothing at this address." if e.status_code == 404
                      else "The app cannot do that.")

    @app.get("/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/version")
    def version_info() -> dict[str, str]:
        return {"env": environ.name, "commit": commit, "version": version}

    if auth is None:
        return app
    passkeys = auth
    runs = Runs(auth.settings.database_url, auth.store.now)
    papers, feed_key = Sessions(auth.settings.database_url), FeedKey(auth.settings.database_url)
    alerts, beats = Alerts(auth.settings.database_url), Beats(auth.settings.database_url)
    backups = Backups(auth.settings.database_url)

    async def body(request: Request, *texts: str) -> dict[str, Any]:
        raw = b""
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MAX_BODY:
                raise Refused("That request is too large.", "body too large")
        try:
            data = json.loads(raw)
        except (ValueError, RecursionError) as e:
            raise Refused("That request is not complete.", "body not JSON") from e
        if not isinstance(data, dict) or not all(isinstance(data.get(t), str) and len(data[t]) <= 200 for t in texts):
            raise Refused("That request is not complete.", "body incomplete")
        if "credential" in data and not isinstance(data["credential"], dict):
            raise Refused("That request is not complete.", "credential not an object")
        return data

    async def attempt(request: Request, check: Callable[[], Awaitable[Response]]) -> Response:
        """Run one sign-in or link try; it counts as failed unless `check` returns."""
        address = request.state.address
        number = await run_in_threadpool(passkeys.store.begin_attempt, address)
        if number is None:
            return JSONResponse({"error": TOO_MANY}, 429, {"Retry-After": "900"})
        try:
            response = await check()
        except Refused as e:
            await run_in_threadpool(passkeys.store.log, "refused", address, e.reason)
            return JSONResponse({"error": str(e)}, 400)
        await run_in_threadpool(passkeys.store.attempt_succeeded, number)
        return response

    def challenge(token: str | None, options: dict[str, Any]) -> Response:
        if token is None:
            return JSONResponse({"error": "Too many tries were started. Wait 5 minutes."}, 429, {"Retry-After": "300"})
        return JSONResponse({"token": token, "options": options})

    def signed_in(session: str) -> Response:
        cfg = passkeys.settings
        response = JSONResponse({"ok": True})
        response.set_cookie(cfg.cookie, session, max_age=int(cfg.session_hours * 3600), path="/", secure=cfg.https,
                            httponly=True, samesite="strict")
        return response

    app.mount("/static", StaticFiles(directory=STATIC))

    @app.get("/signin", response_class=HTMLResponse)
    def signin_page() -> str:
        return pages.sign_in(environ)

    @app.get("/enrol", response_class=HTMLResponse)
    def enrol_page() -> str:
        return pages.enrol(environ)

    @app.post("/api/auth/sign-in/options")
    async def sign_in_options(request: Request) -> Response:
        return challenge(*await run_in_threadpool(passkeys.sign_in_options, request.state.address))

    @app.post("/api/auth/sign-in")
    async def sign_in(request: Request) -> Response:
        async def check() -> Response:
            data = await body(request, "token")
            return signed_in(await run_in_threadpool(passkeys.sign_in, data["token"], data.get("credential") or {},
                                                     request.state.address))
        return await attempt(request, check)

    @app.post("/api/auth/enrol/options")
    async def enrol_options(request: Request) -> Response:
        async def check() -> Response:
            data = await body(request, "code")
            return challenge(*await run_in_threadpool(passkeys.enrol_options, data["code"], request.state.address))
        return await attempt(request, check)

    @app.post("/api/auth/enrol")
    async def enrol(request: Request) -> Response:
        async def check() -> Response:
            data = await body(request, "code", "token")
            device = device_name(request.headers.get("user-agent", ""))
            return signed_in(await run_in_threadpool(passkeys.enrol, data["code"], data["token"],
                                                     data.get("credential") or {}, device, request.state.address))
        return await attempt(request, check)

    @app.post("/api/auth/sign-out")
    def sign_out(request: Request) -> Response:
        cfg = passkeys.settings
        passkeys.store.end_session(request.cookies.get(cfg.cookie, ""), request.state.address)
        response = JSONResponse({"ok": True})
        response.delete_cookie(cfg.cookie, path="/", secure=cfg.https, httponly=True, samesite="strict")
        return response

    @app.get("/", response_class=HTMLResponse)
    def home(request: Request) -> str:
        session = request.state.session
        content = home_page.body(price_store, paper_store, runs, papers, passkeys.store.now)
        return pages.signed_in(environ, "Home", content, "home", session.expires_at)

    @app.get("/more", response_class=HTMLResponse)
    def more(request: Request) -> str:
        session = request.state.session
        return pages.more(environ, version, session.device, session.expires_at)

    @app.get("/rules", response_class=HTMLResponse)
    def market_rules(request: Request) -> Response:
        today = passkeys.store.now().astimezone(pages.INDIA).date()
        status, content = rules_page.body(request.query_params.get("date"), today)
        return HTMLResponse(pages.signed_in(environ, "Market rules", content, "rules",
                                            request.state.session.expires_at), status)

    @app.get("/data", response_class=HTMLResponse)
    def price_history(request: Request) -> Response:
        today = passkeys.store.now().astimezone(pages.INDIA).date()
        status, content = prices_page.body(price_store, request.query_params.get("date"), today)
        return HTMLResponse(pages.signed_in(environ, "Price history", content, "data",
                                            request.state.session.expires_at), status)

    @app.get("/straddle", response_class=HTMLResponse)
    def straddle_chart(request: Request) -> Response:
        status, content = straddle_page.body(price_store, dict(request.query_params))
        return HTMLResponse(pages.signed_in(environ, "Straddle chart", content, "straddle",
                                            request.state.session.expires_at), status)

    @app.get("/backtest", response_class=HTMLResponse)
    def backtest_of_a_day(request: Request) -> Response:
        run = runs_page.find(runs, request.query_params.get("run", ""))
        status, content = backtest_page.body(price_store, request.query_params.get("date"), run)
        return HTMLResponse(pages.signed_in(environ, "Backtest of a day", content, "backtest",
                                            request.state.session.expires_at), status)

    @app.get("/backtest.csv")
    def trades_of_a_day(request: Request) -> Response:
        run = runs_page.find(runs, request.query_params.get("run", ""))
        content = backtest_page.as_csv(price_store, request.query_params.get("date"), run.spec if run else None)
        if content is None:
            return PlainTextResponse("There are no trades of that day.", 404)
        return PlainTextResponse(content, media_type="text/csv")

    @app.get("/runs", response_class=HTMLResponse)
    def backtests(request: Request) -> Response:
        status, content = runs_page.body(price_store, runs, request.query_params.get("id"),
                                           request.query_params.get("like", ""))
        return HTMLResponse(pages.signed_in(environ, "Backtests", content, "runs", request.state.session.expires_at),
                            status)

    @app.get("/compare", response_class=HTMLResponse)
    def compare(request: Request) -> Response:
        status, content = compare_page.body(price_store, runs, request.query_params.get("id"),
                                            request.query_params.get("like", ""))
        return HTMLResponse(pages.signed_in(environ, "Compare", content, "compare", request.state.session.expires_at),
                            status)

    @app.get("/api/compare")
    def compare_state(request: Request) -> Response:
        found = compare_page.state(runs, request.query_params.get("id", ""))
        return JSONResponse(found) if found else JSONResponse({"error": "There is no such comparison."}, 404)

    @app.post("/api/compare")
    async def ask_compare(request: Request) -> Response:
        try:
            data = await body(request, "from", "to", "setting", "values")
            number = await run_in_threadpool(compare_page.ask, price_store, runs, data, version, commit)
        except (Refused, CannotRun) as e:
            return JSONResponse({"error": str(e), "values": isinstance(e, compare_page.ValuesWrong)}, 400)
        return JSONResponse({"id": number})

    @app.get("/api/runs")
    def run_state(request: Request) -> Response:
        found = runs_page.state(runs, request.query_params.get("id", ""))
        return JSONResponse(found) if found else JSONResponse({"error": "There is no such backtest."}, 404)

    @app.post("/api/runs")
    async def ask_run(request: Request) -> Response:
        try:
            data = await body(request, "from", "to")
            number = await run_in_threadpool(runs_page.ask, price_store, runs, data, version, commit)
        except (Refused, CannotRun) as e:
            return JSONResponse({"error": str(e)}, 400)
        return JSONResponse({"id": number})

    @app.post("/api/runs/{what}")
    async def change_run(request: Request, what: str) -> Response:
        action = {"stop": runs_page.stop, "delete": runs_page.delete, "stop-series": compare_page.stop,
                  "delete-series": compare_page.delete}.get(what)
        if action is None:
            raise HTTPException(404)
        try:
            data = await body(request, "id")
        except Refused as e:
            return JSONResponse({"error": str(e)}, 400)
        if not await run_in_threadpool(action, runs, data["id"]):
            return JSONResponse({"error": "That is not possible any more. Load the page again."}, 409)
        return JSONResponse({"ok": True})

    @app.get("/paper", response_class=HTMLResponse)
    def paper(request: Request) -> Response:
        status, content = paper_page.body(paper_store, runs, papers, auth.store.now, dict(request.query_params),
                                          feed_key.times())
        return HTMLResponse(pages.signed_in(environ, "Paper trading", content, "paper",
                                            request.state.session.expires_at), status)

    @app.get("/alerts", response_class=HTMLResponse)
    def alerts_list(request: Request) -> str:
        return pages.signed_in(environ, "Alerts", alerts_page.body(alerts), "alerts", request.state.session.expires_at)

    @app.get("/health-page", response_class=HTMLResponse)
    def health_page(request: Request) -> str:
        content = alerts_page.health(alerts, beats, papers, backups, price_store, prices, version, auth.store.now())
        return pages.signed_in(environ, "Health", content, "health-page", request.state.session.expires_at)

    @app.post("/api/alerts/{what}")
    async def change_alerts(request: Request, what: str) -> Response:
        if what not in ("test", "seen", "mute"):
            raise HTTPException(404)
        try:
            data = await body(request, *([] if what == "test" else ["id"]))
            await run_in_threadpool(alerts_page.change, alerts, what, data, auth.store.now())
        except ValueError as e:  # Refused is one too
            return JSONResponse({"error": str(e)}, 400)
        return JSONResponse({"ok": True})

    @app.get("/results", response_class=HTMLResponse)
    def results(request: Request) -> Response:
        status, content = results_page.body(papers, request.query_params.getlist("s"),
                                            paper_page.today_of(papers, auth.store.now))
        return HTMLResponse(pages.signed_in(environ, "Paper results", content, "results",
                                            request.state.session.expires_at), status)

    @app.get("/api/paper")
    def paper_state() -> Response:
        return JSONResponse(paper_page.state(papers, auth.store.now))

    @app.post("/api/paper")
    async def start_paper(request: Request) -> Response:
        try:
            data = await body(request, "name")
            started = await run_in_threadpool(paper_page.start, paper_store, papers, auth.store.now, data, version,
                                              commit)
        except (Refused, PaperRefused) as e:
            return JSONResponse({"error": str(e)}, 400)
        return JSONResponse({"id": started})

    @app.post("/api/paper/{what}")
    async def change_paper(request: Request, what: str) -> Response:
        if what not in ("close", "stop"):
            raise HTTPException(404)
        try:
            data = await body(request, "id")
            await run_in_threadpool(paper_page.act, paper_store, papers, auth.store.now, what, data)
        except (Refused, PaperRefused) as e:
            return JSONResponse({"error": str(e)}, 400)
        return JSONResponse({"ok": True})

    async def sender(request: Request) -> Intake:
        """The server that hands in today's prices; it has a key of its own and no session (P-01, #88)."""
        kind, _, key = request.headers.get("authorization", "").partition(" ")
        if live is None or kind != "Bearer" or not await run_in_threadpool(feed_key.opens, key):
            log.warning("prices refused: no valid key, from %s", request.state.address)
            raise HTTPException(401)
        return Intake(live)

    @app.get("/api/feed")
    async def wanted_minute(request: Request) -> Response:
        intake, now = await sender(request), auth.store.now()
        return JSONResponse({"wanted": wanted(await run_in_threadpool(intake.wanted, now)), "quotes": True})

    @app.post("/api/feed")
    async def take_minute(request: Request) -> Response:
        intake, now, raw = await sender(request), auth.store.now(), b""
        async for chunk in request.stream():
            raw += chunk
            if len(raw) > MOST_SENT:
                return JSONResponse({"error": "too large"}, 413)
        try:
            minute = datetime.strptime(request.query_params.get("minute", ""), "%Y-%m-%dT%H:%M")
            await run_in_threadpool(intake.take, minute.replace(tzinfo=pages.INDIA), raw, now)
        except (ValueError, OverflowError) as e:
            log.warning("prices refused: %s", e if isinstance(e, NotTaken) else "no minute named")
            return JSONResponse({"error": str(e) if isinstance(e, NotTaken) else "no minute named"}, 400)
        return JSONResponse({"wanted": wanted(await run_in_threadpool(intake.wanted, now)), "quotes": True})

    def wanted(minute: datetime | None) -> str:
        return f"{minute:%Y-%m-%dT%H:%M}" if minute else ""

    @app.get("/api/data/coverage")
    def price_coverage(request: Request) -> Response:
        status, content = prices_page.as_json(price_store, dict(request.query_params))
        return JSONResponse(content, status)

    return app
