"""Today's prices, handed in minute by minute (PBI P-01, #88): what is accepted, that the bars are those of an import of
the whole day, and the way from the recorder's files over the web into a paper session."""
import gzip
import http.server
import importlib.util
import json
import random
import subprocess
import sys
import threading
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from optiondesk import env
from optiondesk.paper import admin, intake, runner
from optiondesk.paper.admin import FeedKey
from optiondesk.paper.feed import Live
from optiondesk.paper.intake import HEADER, Builder, Intake, NotTaken
from optiondesk.paper.sessions import Sessions
from optiondesk.prices import importer
from optiondesk.prices.store import INDIA, Instrument, Store
from tests.price_files import any_day, quiet
from tests.unit.test_sign_in import HOST, ORIGIN, A, url, w  # noqa: F401  (fixtures)

pytestmark = pytest.mark.req("DATA-04", "DATA-10")
tc = pytest.mark.tc
ROOT = Path(__file__).parents[2]
DAY, EXPIRY = date(2026, 1, 22), date(2026, 1, 27)
FILE_HEADER = "time,open,high,low,close,bid,ask,volume,oi,ticks,day_open,day_high"  # Algo Lab's (algolab/sec1.py)
_spec = importlib.util.spec_from_file_location("forward_prices", ROOT / "deploy" / "forward" / "forward_prices.py")
sender = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sender)


def at(clock: str, day: date = DAY) -> datetime:
    return datetime.fromisoformat(f"{day}T{clock}").replace(tzinfo=INDIA)


def body(*rows: str, header: str = ",".join(HEADER)) -> bytes:
    return gzip.compress("\n".join([header, *rows, ""]).encode())


def row(clock: str = "09:15:03", name: str = "NIFTY", prices: str = "100,101,99,100", rest: str = ",,") -> str:
    return f"{name},{DAY} {clock},{prices},{rest}"


def record(folder: Path, minutes: int, seed: int = 1, hole: range = range(0)) -> None:
    """What the recorder writes: the index and VIX every second or two, the options now and then."""
    chance = random.Random(seed)
    folder.mkdir(parents=True)
    names = ["NIFTY", "INDIAVIX", *(f"{EXPIRY}_{k}{r}" for k in range(23_400, 23_650, 50) for r in ("CE", "PE"))]
    for name in names:
        price = {"NIFTY": 23_500.0, "INDIAVIX": 13.0}.get(name, 100.0 + abs(int(name[11:16] or 0) - 23_500)
                                                          if "_" in name else 0)
        total, high, lines, second = 0, price, [FILE_HEADER], chance.randrange(3)
        while second < minutes * 60:
            stamp = at("09:15:00") + timedelta(seconds=second)
            if second // 60 not in hole:
                close = round(max(price + chance.choice([-.5, -.05, 0, .05, .5]), .05), 2)
                total += chance.randrange(3) * 65
                high = max(high, price, close) + chance.choice([0, 0, 0, .05])
                lines.append(f"{stamp:%Y-%m-%d %H:%M:%S},{price},{max(price, close)},{min(price, close)},{close},,,"
                             f"{total if '_' in name else ''},{'130000' if '_' in name else ''},3,{price},{high:.2f}")
                price = close
            second += chance.choice([1, 2]) if "_" not in name else chance.choice([1, 3, 9, 40])
        (folder / f"{name}.csv").write_text("\n".join(lines) + "\n")


class Direct:
    """The sender's server without the web between them."""

    def __init__(self, root: Path) -> None:
        self.intake, self.now, self.sizes = Intake(root), at("09:00"), []

    def ask(self, minute=None, body=None) -> str:
        if minute:
            self.sizes.append(len(body))
            self.intake.take(datetime.fromisoformat(minute).replace(tzinfo=INDIA), body, self.now)
        wanted = self.intake.wanted(self.now)
        return f"{wanted:%Y-%m-%dT%H:%M}" if wanted else ""


def stored(store: Store, name: str) -> list:
    contract = (Instrument("options", "NIFTY", EXPIRY, int(name[11:16]), name[16:]) if "_" in name else
                Instrument("index", name))
    return store.read(contract, DAY, DAY).bars


# --- from the recorder's files to bars

@tc("TC-P-01-1", "TC-P-01-3")
def test_the_minutes_that_arrive_are_those_of_an_import_of_the_whole_day(tmp_path):
    record(tmp_path / "in" / "sec1" / str(DAY), 50, hole=range(20, 23))
    server, state, builder = Direct(tmp_path / "live"), {}, Builder(tmp_path / "live")
    chance = random.Random(3)
    while server.now < at("10:03"):
        while sender.step(server, tmp_path / "in" / "sec1", state, server.now) == 0:
            pass
        if chance.random() < .2:
            state.clear()  # the sender starts again
        if chance.random() < .2:
            builder = Builder(tmp_path / "live")  # and so does the runner
        if chance.random() < .7:
            builder.build(server.now)
        server.now += timedelta(seconds=chance.choice([3, 20, 60, 200]))
    server.now = at("10:06:31")  # 90 seconds after the last one ended, no more: there is nothing of 10:05
    while sender.step(server, tmp_path / "in" / "sec1", state, server.now) == 0:
        pass
    builder.build(server.now)
    assert Live(tmp_path / "live", lambda: server.now).until() == at("10:05")
    whole, parts = Store(tmp_path / "whole"), Store(tmp_path / "live")
    importer.run(tmp_path / "in", whole, datetime.now(UTC), quiet)
    for path in sorted((tmp_path / "in" / "sec1" / str(DAY)).iterdir()):
        a, b = stored(whole, path.stem), stored(parts, path.stem)
        assert a == b and (len(a) > 40 or "_" in path.stem), path.stem
    assert len(stored(parts, "NIFTY")) in (46, 47)  # without the hole, and perhaps the first minute


@tc("TC-P-01-1")
def test_the_sender_waits_until_a_minute_is_whole(tmp_path):
    record(tmp_path / str(DAY), 1)
    server, state = Direct(tmp_path / "live"), {}
    index = tmp_path / str(DAY) / "NIFTY.csv"
    for now, more, sent in (("09:16:05", "", 0), ("09:16:30", "09:16:19", 0), ("09:16:31", "09:16:20", 1)):
        server.now = at(now)
        if more:
            with index.open("a") as f:
                f.write(f"{DAY} {more},1,1,1,1,,,,,1,1,1\n")
        assert sender.step(server, tmp_path, state, server.now) == (0 if sent else sender.PAUSE)
        assert len(server.sizes) == sent
    server.now = at("09:18:29")  # nothing came any more
    assert sender.step(server, tmp_path, state, server.now) == sender.PAUSE
    server.now = at("09:18:30")
    assert sender.step(server, tmp_path, state, server.now) == 0 and server.intake.minutes(DAY)[-1] == at("09:16")
    assert sender.step(server, tmp_path, state, at("08:00", DAY + timedelta(days=1))) == sender.BUSY


def test_a_line_that_is_still_being_written_waits(tmp_path):
    record(tmp_path / str(DAY), 1)
    index, seen = tmp_path / str(DAY) / "NIFTY.csv", sender.Recording(tmp_path / str(DAY))
    (tmp_path / str(DAY) / "2026-01-27_60000CE.csv.tmp").write_text("no")
    (tmp_path / str(DAY) / "BANKNIFTY.csv").write_text("no")
    with index.open("a") as f:
        f.write(f"{DAY} 09:16:19,1,1")
    seen.look(f"{DAY} 09:15")
    before = seen.newest
    with index.open("a") as f:
        f.write(",1,1,,,,,1,1,1\n")
    seen.look(f"{DAY} 09:15")
    assert before < seen.newest == f"{DAY} 09:16:19" and len(seen.minutes[f"{DAY} 09:16"]) == 1
    assert {r.partition(",")[0] for r in seen.minutes[f"{DAY} 09:15"]} >= {"NIFTY", "INDIAVIX"}
    assert "BANKNIFTY" not in str(seen.minutes)


# --- what is not accepted

@tc("TC-P-01-2")
@pytest.mark.parametrize("sent, says", [
    (b"", "not whole"), (b"no", "gzip"), (body(row())[:-9], "not whole"), (body(row()) + b"more", "not whole"),
    (body(row(), header="name,time"), "columns"), (gzip.compress(b""), "columns"),
    (gzip.compress("é".encode()), "text"),
    (gzip.compress(b"a" * (intake.MOST_UNPACKED + 1)), "too large"), (b"a" * (intake.MOST_SENT + 1), "too large"),
    (body(row(name="BANKNIFTY")), "does not belong"), (body(row(name="../../etc/passwd")), "does not belong"),
    (body(row(name="2026-01-27_23500XX")), "does not belong"), (body(row(name="2026-02-30_23500CE")), "not a number"),
    (body(row("09:16:00")), "does not belong"), (body(row("09:15:60")), "does not belong"),
    (body(row(prices="a,101,99,100")), "not a number"), (body(row(prices="nan,101,99,100")), "not a number"),
    (body(row(prices="100 ,101,99,100")), "not a number"), (body(row(prices='"100\n",101,99,100')), "not a number"),
    (body(row(prices="inf,inf,99,100")), "not a number"), (body(row(prices=",101,99,100")), "cannot be"),
    (body(row(prices="-1,101,-2,100")), "cannot be"), (body(row(prices="100,99,99,100")), "contradict"),
    (body(row(rest="1e99,,")), "cannot be"), (body(row(rest="-2147483649,,")), "cannot be"),
    (body(row(rest=",-1,")), "cannot be"), (body(row(rest=",,-1")), "cannot be"),
    (body(row(rest="1,2")), "not whole"), (body('"NIFTY'), "CSV"),
])
def test_what_is_refused(tmp_path, sent, says):
    with pytest.raises(NotTaken, match=says):
        Intake(tmp_path).take(at("09:15"), sent, at("09:16"))
    assert not list(tmp_path.rglob("*.gz"))


@tc("TC-I211-01-2")
def test_a_busy_option_of_the_last_day_is_taken_and_its_volume_is_right(tmp_path):
    """Past 2,147,483,647 the recorder writes the total below zero; the minute must not be refused again and again."""
    intake, builder = Intake(tmp_path), Builder(tmp_path)
    call = f"{EXPIRY}_23500CE"
    for minute, totals in (("09:15", (2_147_483_000,) * 6),
                           ("09:16", (2_147_483_647, *[-2_147_483_648] * 4, -2_147_483_001)),
                           ("09:17", (-2_147_482_936,) * 6)):
        rows = [row(f"{minute}:{n}5", name, "10,10,10,10", rest) for n, total in enumerate(totals)
                for name, rest in (("NIFTY", ",,"), (call, f"{total},5,10"))]
        intake.take(at(f"{minute}:00"), body(*rows), at("10:00:00"))
    assert builder.build(at("10:00:00")) == 3
    assert [b.volume for b in stored(builder.store, call)] == [2_147_483_000, 1_295, 65]


@tc("TC-P-01-7")
def test_too_many_names_and_expiries(tmp_path):
    many = [row(name=f"2026-01-27_{20_000 + 50 * n}CE") for n in range(intake.MOST_NAMES + 1)]
    dates = [row(name=f"2026-0{n}-01_23500CE") for n in range(1, intake.MOST_EXPIRIES + 2)]
    for name, sent in (("names", many), ("dates", dates)):
        here = Intake(tmp_path / name)
        with pytest.raises(NotTaken, match="too many names"):
            here.take(at("09:15"), body(*sent), at("09:16"))
        here.take(at("09:15"), body(*sent[:-1]), at("09:16"))


@tc("TC-P-01-7")
def test_a_whole_recorded_day_is_never_in_memory(tmp_path):
    """It is switched on in the evening, and staging wants the day from 09:15 on: 246 files of the whole day."""
    record(tmp_path / str(DAY), 390)
    server, state, most = Direct(tmp_path / "live"), {}, 0
    server.now = at("20:00")
    while sender.step(server, tmp_path, state, server.now) == 0:
        most = max(most, len(state["recording"].minutes))
    assert server.intake.minutes(DAY)[-1] == at("15:44") and most <= 3
    whole = sum(p.stat().st_size for p in (tmp_path / str(DAY)).iterdir())
    assert sum(state["recording"].read_to.values()) == whole


def test_a_raw_minute_that_the_disk_lost(tmp_path):
    here, builder = Intake(tmp_path), Builder(tmp_path)
    for minute in ("09:15", "09:16"):
        here.take(at(minute), body(*(row(f"{minute}:{s:02d}") for s in range(60))), at("09:20"))
    here.path(at("09:15")).write_bytes(b"")
    assert builder.build(at("09:20")) == 2 and len(stored(builder.store, "NIFTY")) == 1


@tc("TC-P-01-7")
def test_the_live_environment_takes_no_prices_from_another_machine(tmp_path, monkeypatch):
    monkeypatch.setenv("OD_LIVE", str(tmp_path))
    assert intake.folder_of(env.Environment("staging")) == tmp_path
    assert intake.folder_of(env.Environment("live")) is None
    monkeypatch.delenv("OD_LIVE")
    assert intake.folder_of(env.Environment("staging")) is None


@tc("TC-P-01-7")
def test_the_key_is_not_sent_on_to_another_address():
    """A server that answers with a redirect gets an error, not the key a second time."""
    asked = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            asked.append((self.path, self.headers["Authorization"]))
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()

        def log_message(self, *_) -> None: ...

    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as web:
        threading.Thread(target=web.serve_forever, daemon=True).start()
        with pytest.raises(OSError, match="302"):
            sender.Server(f"http://127.0.0.1:{web.server_port}", "secret").ask()
        web.shutdown()
    assert asked == [("/api/feed", "Bearer secret")]


def test_too_many_rows(tmp_path, monkeypatch):
    monkeypatch.setattr(intake, "MOST_ROWS", 2)
    Intake(tmp_path).take(at("09:15"), body(row(), row()), at("09:16"))
    with pytest.raises(NotTaken, match="too many"):
        Intake(tmp_path).take(at("09:16"), body(*[row("09:16:01")] * 3), at("09:17"))


@tc("TC-P-01-2")
def test_only_the_minute_that_is_wanted_and_only_once(tmp_path):
    here = Intake(tmp_path)
    assert here.wanted(at("08:00")) == at("09:15") and here.wanted(at("18:00")) == at("09:15")
    for minute, now, says in (("09:15:00", "09:15:59", "ended"), ("09:15:30", "10:00", "ended"),
                              ("09:16", "10:00", "wanted"), ("09:14", "10:00", "wanted")):
        with pytest.raises(NotTaken, match=says):
            here.take(at(minute), body(), at(now))
    with pytest.raises(NotTaken, match="wanted"):
        here.take(at("09:15", DAY - timedelta(days=1)), body(), at("10:00"))
    here.take(at("09:15"), body(row()), at("10:00"))
    here.take(at("09:15"), body(row(prices="1,1,1,1")), at("10:00"))  # sent again: the first one stays
    assert next(intake.rows(intake.unpacked(here.path(at("09:15")).read_bytes())))[2] == "100"
    assert here.wanted(at("10:00")) == at("09:16")
    for n in range(1, 390):
        here.path(at("09:15") + timedelta(minutes=n)).write_bytes(body())
    assert here.minutes(DAY)[-1] == at("15:44") and here.wanted(at("16:00")) is None


def test_old_days_are_thrown_away(tmp_path):
    here = Intake(tmp_path)
    for n in range(8):
        day = DAY + timedelta(days=n)
        here.take(at("09:15", day), body(), at("09:16", day))
    assert sorted(p.name[-2:] for p in (tmp_path / "raw").iterdir()) == ["25", "26", "27", "28", "29"]


def test_minutes_without_an_index_or_with_nothing_give_no_bars(tmp_path, monkeypatch):
    here, builder = Intake(tmp_path), Builder(tmp_path)
    here.take(at("09:15"), body(row(name=f"{EXPIRY}_23500CE")), at("09:20"))
    here.take(at("09:16"), body(), at("09:20"))
    assert builder.build(at("09:20")) == 2 and builder.build(at("09:20")) == 0
    assert Live(tmp_path, lambda: at("09:20")).until() == at("09:17") and not list(tmp_path.rglob("*.parquet"))
    here.take(at("09:17"), body(row("09:17:01")), at("09:20"))
    monkeypatch.setattr(importer, "load", lambda *_: (_ for _ in ()).throw(importer.ImportFailed("broken")))
    # nobody is told that the minute is complete until it was tried often enough; then it goes on without its prices
    assert [builder.build(at("09:20")) for _ in range(intake.TRIES)] == [0] * (intake.TRIES - 1) + [1]
    assert Live(tmp_path, lambda: at("09:20")).until() == at("09:18")


@tc("TC-P-01-4")
def test_today_beside_the_history(tmp_path):
    from tests.price_files import fill
    fill(Store(tmp_path / "old"), date(2026, 1, 21), price="23500")
    fill(Store(tmp_path / "old"), DAY, price="23500", source="zerodha", last="09:20")
    fill(Store(tmp_path / "new"), DAY, price="23600", source="from_1s", last="09:25")
    both = Store(tmp_path / "old", also=tmp_path / "new")
    bars = both.read(Instrument("index", "NIFTY"), date(2026, 1, 21), DAY).bars
    assert both.days("index", "NIFTY") == [date(2026, 1, 21), DAY] and len(bars) == 375 + 11
    assert [b.close for b in bars[-7:]] == [23_500.0, 23_500.0, *[23_600.0] * 5]
    fill(Store(tmp_path / "old"), DAY, price="23500", source="from_1s", last="09:25")  # brought in and checked later
    assert {b.close for b in both.read(Instrument("index", "NIFTY"), DAY, DAY).bars} == {23_500.0}
    assert Store(tmp_path / "old").days("index", "NIFTY") == [date(2026, 1, 21), DAY]


# --- over the web

@tc("TC-P-01-2")
def test_the_door_for_prices(request, tmp_path, monkeypatch):
    monkeypatch.setenv("OD_LIVE", str(tmp_path))
    site = request.getfixturevalue("w")
    key = FeedKey(site.url)
    key.create_schema()
    server = site.browser(A)
    sent = {"authorization": f"Bearer {key.new()}"}
    site.clock.t = at("09:30").astimezone(UTC)
    bare = sent["authorization"].removeprefix("Bearer ")
    for wrong in ({}, {"authorization": "Bearer "}, {"authorization": "Bearer x"}, {"authorization": bare},
                  {"authorization": f"Basic {bare}"}):
        assert server.get("/api/feed", headers=wrong).status_code == 401
        assert server.post("/api/feed?minute=2026-01-22T09:15", content=body(), headers=wrong).status_code == 401
    assert server.get("/api/feed", headers=sent).json() == {"wanted": "2026-01-22T09:15"}
    put = server.post("/api/feed?minute=2026-01-22T09:15", content=body(row()), headers=sent)
    assert (put.status_code, put.json()) == (200, {"wanted": "2026-01-22T09:16"})
    for path, content, status in (("/api/feed", body(), 400), ("/api/feed?minute=soon", body(), 400),
                                  ("/api/feed?minute=2026-01-22T09:17", body(), 400),
                                  ("/api/feed?minute=9999-12-31T23:59", body(), 400),
                                  ("/api/feed?minute=2026-01-22T09:16", b"no", 400),
                                  ("/api/feed?minute=2026-01-22T09:16", b"a" * (intake.MOST_SENT + 1), 413)):
        assert server.post(path, content=content, headers=sent).status_code == status
    assert server.post("/api/feed?minute=2026-01-22T09:16", content=body(), headers=sent | {"origin": "https://x.example"}
                       ).status_code == 403
    for path in ("/", "/paper", "/api/paper", "/data"):  # the key opens nothing else
        assert server.get(path, headers=sent).status_code in (303, 401)
    key.new()
    assert server.get("/api/feed", headers=sent).status_code == 401


def test_the_key_on_the_command_line(url, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(admin.settings, "load", lambda _: type("S", (), {"database_url": url}))
    assert admin.main(["show"]) == 0 and "No key" in capsys.readouterr().out
    assert admin.main(["new"]) == 0
    key = capsys.readouterr().out.strip()
    assert len(key) == 43 and FeedKey(url).opens(key) and not FeedKey(url).opens(key + "x")
    assert admin.main(["show"]) == 0 and "last used" in (said := capsys.readouterr().out) and key not in said
    with __import__("psycopg").connect(url) as con:
        assert key not in str(con.execute("SELECT * FROM feed_key").fetchall())
    assert admin.main(["remove"]) == 0 and not FeedKey(url).opens(key) and admin.main([]) == 2


@tc("TC-P-01-4", "TC-P-03-1")
def test_from_the_recorder_to_a_paper_trade(request, tmp_path, monkeypatch):
    record(tmp_path / "sec1" / str(DAY), 12)
    monkeypatch.setenv("OD_LIVE", str(tmp_path / "live"))
    site = request.getfixturevalue("w")
    FeedKey(site.url).create_schema()
    key, browser = FeedKey(site.url).new(), site.browser(A)

    class Answer:
        def __init__(self, r) -> None:
            self.r = r

        def __enter__(self):
            return self

        def __exit__(self, *_) -> None: ...

        def read(self) -> bytes:
            return self.r.content

    def over_the_web(request, timeout):
        r = browser.request(request.get_method(), request.full_url, content=request.data,
                            headers=dict(request.header_items()))
        assert r.status_code == 200, r.text
        return Answer(r)

    monkeypatch.setattr(sender, "OPENER", type("O", (), {"open": staticmethod(over_the_web)}))
    server, state, sessions = sender.Server(f"https://{HOST}/", key), {}, Sessions(site.url)
    assert ORIGIN == server.url
    sessions.create_schema()
    number = sessions.start("Straddle", any_day(day_stop=5_000.0), at=at("09:10"), version="1", commit="c")
    store, builder = Store(tmp_path / "history", also=tmp_path / "live"), Builder(tmp_path / "live")
    now = at("09:26:30")
    site.clock.t = now.astimezone(UTC)
    while sender.step(server, tmp_path / "sec1", state, now) == 0:
        pass
    builder.build(now)
    feed = Live(tmp_path / "live", lambda: now)
    assert runner.look(sessions, store, feed) == 1
    kept = sessions.day(number, DAY)
    assert kept.until == at("09:26") and kept.day.state == "open" and set(kept.day.sources) == {"from_1s"}
    assert [t.side for t in kept.day.trades[:2]] == ["sell", "sell"]


# --- the scripts

def test_the_sender_needs_nothing_but_python(tmp_path):
    record(tmp_path / "sec1" / str(DAY), 1)
    config = {"url": "http://127.0.0.1:9", "key": "k", "folder": str(tmp_path / "sec1")}
    (tmp_path / "c.json").write_text(json.dumps(config))
    run = subprocess.run(["timeout", "2", sys.executable, "-I", "-S", str(ROOT / "deploy/forward/forward_prices.py"),
                          str(tmp_path / "c.json")], capture_output=True, text=True)
    assert "passing prices on from" in run.stdout and "Traceback" not in run.stderr


def test_the_recorders_columns_are_known():
    assert set(sender.SENT) <= set(FILE_HEADER.split(",")) and ("name", *sender.SENT) == HEADER


@tc("TC-P-01-6")
def test_after_the_close_the_day_is_checked_for_the_next_one(tmp_path):
    """The next day's filters need the closing prices of a day that nobody brought into the history."""
    from optiondesk.backtest.engine import Backtest
    from tests.unit.test_backtest_engine import prices
    history = prices(tmp_path / "history")  # its only day is DAY, checked, with options but no VIX
    live, after = Builder(tmp_path / "live"), date(2026, 1, 23)
    here = live.intake
    here.path(at("09:15", after)).parent.mkdir(parents=True)
    from tests.price_files import fill
    fill(live.store, after, source="from_1s")
    fill(live.store, after, underlying="INDIAVIX", price="13", source="from_1s")
    fill(live.store, after, expiry=EXPIRY, source="from_1s")
    both = Store(history.root, also=live.store.root)
    test = Backtest(both, any_day(max_gap_pct=0.6, vix_jump_pct=10.0))
    assert test.lacks(date(2026, 1, 27)) == ["NIFTY", "India VIX"]
    assert live.check(at("15:49", after)) == [] and live.check(at("15:50", after)) == [after]
    assert live.check(at("16:00", after)) == []
    test = Backtest(both, any_day(max_gap_pct=0.6, vix_jump_pct=10.0))
    assert test.lacks(date(2026, 1, 27)) == []
    assert (d := Backtest(both, any_day()).day(after)).state == "traded", d.reason
    assert Backtest(both, any_day()).day(DAY) == Backtest(history, any_day()).day(DAY)
    before = runner.checked_prices(both)
    (live.store.root / "dq" / "NIFTY" / f"{after}.json").unlink()
    assert runner.checked_prices(both) != before


def test_a_check_that_fails_is_not_repeated_all_the_time(tmp_path, monkeypatch):
    live = Builder(tmp_path)
    live.intake.path(at("09:15")).parent.mkdir(parents=True)
    calls = []
    monkeypatch.setattr(intake.quality, "check", lambda *_: calls.append(1) or (_ for _ in ()).throw(ValueError("x")))
    assert [live.check(at("16:00")) for _ in range(3)] == [[], [], []] and len(calls) == 1
    live.check(at("16:05"))  # but after five minutes
    assert len(calls) == 2
