"""python -m optiondesk.backtest.worker: works through the runs that wait (PBI B-18, #41).

A process of its own with low priority and a limit on its memory, so a long run never slows the app or, later,
trading. The app starts it and starts it again if it ends (`Helper`).
"""
from __future__ import annotations

import logging
import os
import resource
import sys
import threading
import time
from pathlib import Path

import psycopg

from optiondesk import env, settings
from optiondesk.backtest.engine import Backtest
from optiondesk.backtest.recheck import differences
from optiondesk.backtest.runs import DIFFERENT, DONE, FAILED, Run, Runs
from optiondesk.beats import Beats
from optiondesk.build import build_info
from optiondesk.prices.store import Store
from optiondesk.prices.version import price_version
from optiondesk.rules import RuleMissing
from optiondesk.spec import SpecError

log = logging.getLogger("optiondesk.backtest")
MEMORY = 1_500 * 2**20  # bytes of address space
NICE = 15
BEAT = 15.0  # seconds between two signs of life
PAUSE = 1.0  # seconds between two looks for work


def work(runs: Runs, store: Store, run: Run, build: tuple[str, str] | None = None) -> None:
    """One run, from the day after its last finished one."""
    version, commit = build or build_info()
    try:
        prices = price_version(store)
        if (run.prices, run.version, run.commit) != (prices, version, commit):
            runs.begin_again(run.id, prices=prices, version=version, commit=commit)
        spec = run.spec
        test = Backtest(store, spec)
        days = test.trading_days(run.first, run.last)
        runs.expect(run.id, len(days))
        finished = runs.finished(run.id)
        for day in days:
            if day not in finished and not runs.add(run.id, test.day(day)):
                return  # stopped or deleted
        looked, wrong = differences(store, spec, settings.fills(), runs.days(run.id))
        if price_version(store) != prices:
            return  # prices came in meanwhile: `take` gives this run again, from its first day
        bad = sorted({d.day for d in wrong})
        note = f"{looked - len(bad)} of {looked}" + (DIFFERENT + ", ".join(bad) if bad else "")
        runs.end(run.id, DONE, note)
    except (RuleMissing, SpecError) as e:
        runs.end(run.id, FAILED, str(e))
    except psycopg.OperationalError:
        raise  # the database is away: the run goes on when it is back
    except Exception as e:
        log.exception("run %s failed", run.id)
        runs.end(run.id, FAILED, f"{type(e).__name__}: {e}"[:300])


def _say_so(beats: Beats) -> None:
    """A long run does not hold this up."""
    while True:
        try:
            beats.create_schema()
            while True:
                beats.tell("backtest")
                time.sleep(BEAT)
        except psycopg.Error:
            time.sleep(BEAT)  # the database is away


def main() -> int:
    env.current()  # refuses a place that does not say clearly which one it is (S0-04)
    logging.basicConfig(level=logging.INFO, format="%(name)s %(levelname)s %(message)s")
    os.nice(NICE)
    if sys.platform == "linux":
        resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    runs, store = Runs(os.environ["OD_DATABASE_URL"]), Store(Path(os.environ["OD_PRICES"]))
    parent = os.getppid()
    threading.Thread(target=_say_so, args=(Beats(os.environ["OD_DATABASE_URL"]),), daemon=True).start()
    while os.getppid() == parent:  # what started it is still there
        try:
            _work_on(runs, store, parent)
        except psycopg.OperationalError as e:
            log.warning("the database is away: %s", type(e).__name__)
        time.sleep(PAUSE)
    return 0


def _work_on(runs: Runs, store: Store, parent: int) -> None:
    """Until the database goes away. Returns at once if another worker, of the version before, is still ending."""
    runs.create_schema()
    with runs.only_worker() as mine:
        while mine and os.getppid() == parent:
            run = runs.take()
            if run:
                log.info("run %s: %s to %s", run.id, run.first, run.last)
                work(runs, store, run)
            else:
                time.sleep(PAUSE)


if __name__ == "__main__":
    sys.exit(main())
