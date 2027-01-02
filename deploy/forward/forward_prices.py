#!/usr/bin/env python3
"""Passes today's prices on from the server that records them (PBI P-01, #88). Runs on the Algo Lab server.

It only READS the one-second files that Algo Lab writes there anyway (`<folder>/<day>/<name>.csv`) and sends each
finished minute of them to optiondesk, once and in order. It logs in nowhere, places no order, changes nothing of Algo
Lab and needs nothing but Python. optiondesk says which minute it wants next, so nothing is remembered here: after a
restart on either side it goes on where it was.

    forward_prices.py <config file>      {"url": "https://...", "key": "...", "folder": "/opt/algolab/data/sec1"}
"""
import gzip
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

INDIA = timezone(timedelta(hours=5, minutes=30))
NAME = re.compile(r"NIFTY|INDIAVIX|\d{4}-\d\d-\d\d_\d{4,6}(CE|PE)")
SENT = ("time", "open", "high", "low", "close", "volume", "oi", "day_high")
MORE = ("bid", "ask")  # only to a server that asks for them: an older one refuses what it does not know (#234)
MINUTE = timedelta(minutes=1)
LATER = timedelta(seconds=20)  # the recorder writes every 15 seconds, one file after the other
AT_LAST = timedelta(seconds=90)  # a minute nothing came after is sent as it is
AHEAD = timedelta(minutes=2)  # how far beyond the wanted minute a file is read
PAUSE, BUSY = 3, 60  # seconds
BEAT = timedelta(seconds=55)  # at least this often staging hears from this program


def say(text):
    print(text, flush=True)


class Recording:
    """The files of one day, read on from where the last look ended, and never much further than the wanted minute: a
    day that is sent afterwards must not fill the memory of the server that trades."""

    def __init__(self, folder, more=()):
        self.folder = folder
        self.sent = (*SENT, *more)
        self.read_to = {}  # file: bytes read
        self.columns = {}  # file: where the sent columns are
        self.minutes = {}  # "2026-12-30 09:15": rows as text
        self.newest = ""

    def look(self, wanted):
        """Read what is new and forget what is older than the wanted minute."""
        enough = f"{datetime.strptime(wanted, '%Y-%m-%d %H:%M') + AHEAD:%Y-%m-%d %H:%M}"
        self.minutes = {m: rows for m, rows in self.minutes.items() if m >= wanted}
        for path in sorted(self.folder.glob("*.csv")):
            if not NAME.fullmatch(path.stem):
                continue
            with path.open("rb") as f:
                f.seek(self.read_to.get(path, 0))
                for line in f:
                    if not line.endswith(b"\n") or line[:16].decode("ascii", "replace") > enough and line[:1].isdigit():
                        break  # still being written, or not needed yet
                    self.read_to[path] = self.read_to.get(path, 0) + len(line)
                    self._take(path, line.decode("ascii", "replace").strip().split(","), wanted)

    def _take(self, path, values, wanted):
        if path not in self.columns:
            self.columns[path] = [values.index(c) if c in values else None for c in self.sent]
            return
        row = [values[i] if i is not None and i < len(values) else "" for i in self.columns[path]]
        self.newest = max(self.newest, row[0])
        if row[0][:16] >= wanted:
            self.minutes.setdefault(row[0][:16], []).append(",".join([path.stem, *row]))


def packed(rows, sent=SENT):
    return gzip.compress("\n".join([",".join(("name", *sent)), *rows, ""]).encode())


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """The key goes to the address in the config file and nowhere else."""

    def redirect_request(self, *_):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


class Server:
    def __init__(self, url, key):
        self.url, self.key = url.rstrip("/"), key
        self.more = ()

    def ask(self, minute=None, body=None):
        """The minute that is wanted next, "" when the day is complete."""
        where = self.url + "/api/feed" + (f"?minute={minute.replace(' ', 'T')}" if minute else "")
        request = urllib.request.Request(where, data=body, method="POST" if minute else "GET", headers={
            "Authorization": "Bearer " + self.key, "Origin": self.url, "Content-Type": "application/gzip"})
        with OPENER.open(request, timeout=30) as answer:
            told = json.load(answer)
        self.more = MORE if told.get("quotes") is True else ()
        return told["wanted"]


def step(server, folder, state, now):
    """One look; how many seconds to wait until the next one."""
    today = f"{now:%Y-%m-%d}"
    if now - state.get("heard", now - BEAT) >= BEAT:
        server.ask()  # whatever there is to send: staging sees that this program is there (#224)
        state["heard"] = now
    if not (folder / today).is_dir():
        return BUSY  # no market today, or not open yet
    if state.get("day") != today:
        state.clear()
        wanted = server.ask()
        state.update(day=today, heard=now, recording=Recording(folder / today, server.more), wanted=wanted)
    wanted, recording = state["wanted"], state["recording"]
    if not wanted:
        return BUSY
    wanted = wanted.replace("T", " ")
    recording.look(wanted)
    ends = datetime.strptime(wanted, "%Y-%m-%d %H:%M").replace(tzinfo=INDIA) + MINUTE
    if recording.newest < f"{ends + LATER:%Y-%m-%d %H:%M:%S}" and now < ends + AT_LAST:
        return PAUSE
    if now < ends:
        return PAUSE
    rows = recording.minutes.get(wanted, [])
    state["wanted"] = server.ask(wanted, packed(rows, recording.sent))
    if ends.minute % 15 == 0:
        say(f"{wanted}: {len(rows)} seconds of {len({r.partition(',')[0] for r in rows})} prices sent")
    return 0


def main(argv):
    config = json.loads(Path(argv[0]).read_text())
    server, folder, state, failed = Server(config["url"], config["key"]), Path(config["folder"]), {}, 0
    os.listdir(folder)  # a folder that cannot be read is said at once, not when the market opens
    say(f"passing prices on from {folder}")
    while True:
        try:
            pause = step(server, folder, state, datetime.now(INDIA))
            failed = 0
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as e:  # most are OSErrors
            why = f"{e.code} {e.read(200).decode('utf-8', 'replace')}" if isinstance(e, urllib.error.HTTPError) else e
            failed += 1
            pause = min(5 * 2 ** min(failed, 4), BUSY)
            state.clear()  # ask again which minute is wanted
            say(f"not sent: {why}; trying again in {pause} s")
        time.sleep(pause)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
