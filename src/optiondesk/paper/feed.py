"""Where a paper session's time and prices come from (PBI P-03, #90).

    feed.now()    the market's time
    feed.until()  every price up to here is in the store; None when there are none today

A session is worked out from stored minutes alone (`runner`), so a feed is only a clock that says how far they are
complete. `Live` is for prices that another program puts into the store during the day: it writes `live.json` after
each minute, with the minute's end. Which program that is, is not chosen yet (docs/DECISIONS.md). `Replay` shows a
stored day once more as if it were happening now, faster if asked; it is for tests and for trying the app, never for
the live environment.
"""
from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from optiondesk.prices.store import BAR, INDIA

LIVE_FILE = "live.json"


class FeedError(ValueError):
    pass


class Feed(Protocol):
    name: str

    def now(self) -> datetime: ...

    def until(self) -> datetime | None: ...


def whole_minute(moment: datetime) -> datetime:
    return moment.astimezone(INDIA).replace(second=0, microsecond=0)


@dataclass
class Live:
    root: Path  # of the store
    clock: Callable[[], datetime]
    name: str = "live"

    def now(self) -> datetime:
        return self.clock().astimezone(INDIA)

    def until(self) -> datetime | None:
        """A file that cannot be read or speaks of another day or of later than now says nothing."""
        try:
            told = datetime.fromisoformat(json.loads((self.root / LIVE_FILE).read_text())["until"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        now = self.now()
        if told.tzinfo is None or told > now or told.astimezone(INDIA).date() != now.date():
            return None
        return whole_minute(told)


@dataclass
class Replay:
    """`text` is "2026-12-29 09:10 x60": the stored day, the time it begins at, and how much faster it goes."""
    text: str
    began: datetime
    clock: Callable[[], datetime]

    def __post_init__(self) -> None:
        self.name = f"replay {self.text}"
        found = re.fullmatch(r"(\d{4}-\d\d-\d\d) (\d\d:\d\d) x(\d{1,5})", self.text)
        if not found:
            raise FeedError(f'a replay is written like "2026-12-29 09:10 x60", not {self.text!r}')
        self.start = datetime.fromisoformat(f"{found[1]}T{found[2]}").replace(tzinfo=INDIA)
        self.speed = int(found[3])

    def now(self) -> datetime:
        """It stands still at the end of its day."""
        passed = max((self.clock() - self.began) * self.speed, timedelta(0))
        return min(self.start + passed, self.start.replace(hour=23, minute=59))

    def until(self) -> datetime | None:
        return whole_minute(self.now())


def lag(feed_now: datetime, until: datetime | None) -> timedelta | None:
    """How far the prices are behind, beyond the minute that is still going on."""
    return None if until is None else max(feed_now - until - BAR, timedelta(0))
