"""Where a paper day and its backtest part: every sale and purchase of both, side by side (PBI #220, part of #96)."""
from __future__ import annotations

import html
from dataclasses import dataclass
from datetime import datetime

from optiondesk.backtest.cycle import RIGHTS
from optiondesk.backtest.engine import LEFT, Backtest, Day
from optiondesk.backtest.leg import REENTERED
from optiondesk.backtest.session import SELL, Trade
from optiondesk.paper import runner
from optiondesk.paper.sessions import PaperDay, Session
from optiondesk.prices.store import Store
from optiondesk.spec import Spec
from optiondesk.web.backtest_page import LEGS, reason_of
from optiondesk.web.parts import blocks, card
from optiondesk.web.rules_page import day_text, number
from optiondesk.web.straddle_page import signed

CHANGED = "The stored prices or the app changed since this day was compared: "


@dataclass(frozen=True)
class Pair:
    """The same sale or purchase in both, or one that only one of them made."""
    place: int  # among the trades of its option
    paper: Trade | None
    backtest: Trade | None

    @property
    def either(self) -> Trade:
        found = self.paper or self.backtest
        assert found
        return found

    @property
    def at(self) -> datetime:
        """When it first happened in one of them."""
        return min(t.at for t in (self.paper, self.backtest) if t)

    @property
    def alike(self) -> bool:
        return bool(self.paper and self.backtest and runner.near(self.paper, self.backtest))


def pairs(paper: Day, backtest: Day) -> list[Pair]:
    """Each option is sold and bought back in turns, so its first trade belongs to its first, its second to its
    second. In one minute an option may be stopped and sold again, so its own order decides before anything else."""
    out = []
    for right in RIGHTS:
        ours = [t for t in paper.trades if t.right == right]
        theirs = [t for t in backtest.trades if t.right == right]
        out += [Pair(n, ours[n] if n < len(ours) else None, theirs[n] if n < len(theirs) else None)
                for n in range(max(len(ours), len(theirs)))]
    return sorted(out, key=lambda p: (p.at, p.place, RIGHTS.index(p.either.right)))


def _did(t: Trade) -> str:
    again = " again" if t.reason == REENTERED else ""
    return f"{'sold' if t.side == SELL else 'bought back'} the {LEGS[t.right]}{again}"


def _at(t: Trade) -> str:
    return f"{t.at:%H:%M} at ₹{t.price:,.2f}"


def _other_option(paper: Day, backtest: Day) -> bool:
    return bool(paper.trades and backtest.trades
                and (paper.strike, paper.expiry) != (backtest.strike, backtest.expiry))


def _sentence(paper: Day, backtest: Day, found: list[Pair]) -> str:
    """The first thing that differs; nothing when all is as good as the same."""
    if not paper.trades:
        return f"Paper sold nothing: {html.escape(paper.reason)}. The backtest traded."
    if not backtest.trades:
        return f"The backtest sold nothing: {html.escape(backtest.reason)}. Paper traded."
    if _other_option(paper, backtest):
        ours, theirs = (f"the {number(d.strike or 0)} that expires {day_text(d.expiry, year=False)}" if d.expiry else
                        "another option" for d in (paper, backtest))
        index = (f" The index stood at {paper.index:,.2f} for paper and at {backtest.index:,.2f} for the backtest."
                 if paper.index and backtest.index and paper.index != backtest.index else "")
        return f"They part at the entry: paper sold {ours}, the backtest {theirs}.{index}"
    one = next((p for p in found if not p.alike), None)
    if not one:
        return ""
    if one.paper and one.backtest:
        if (one.paper.at, one.paper.price) == (one.backtest.at, one.backtest.price):
            return f"They part at {one.at:%H:%M}: both {_did(one.paper)} at the same price, for other reasons."
        return (f"They part at {one.at:%H:%M}: paper {_did(one.paper)} at {_at(one.paper)}, the backtest at "
                f"{_at(one.backtest)}.")
    who = "paper" if one.paper else "the backtest"
    return f"They part at {one.at:%H:%M}: only {who} {_did(one.either)}, at ₹{one.either.price:,.2f}."


def _row(pair: Pair, spec: Spec, paper: Day, backtest: Day) -> tuple[bool, str, list[tuple[str, str]], str]:
    other = _other_option(paper, backtest)
    sides = (("Paper", pair.paper, paper), ("Backtest", pair.backtest, backtest))
    only = "" if pair.paper and pair.backtest else f"only {'paper' if pair.paper else 'the backtest'}"
    marked = other or not pair.alike
    chip = f' <span class="chip doubt">{only or "differs"}</span>' if marked else ""
    told = "".join(f"<p>{name}: {reason}.</p>" for name, t, _ in sides if t and (reason := reason_of(t, spec)))
    figures = [(f"{name}, {number(day.strike or 0)}" if other else name, _at(t) if t else "–")
               for name, t, day in sides]
    return False, _did(pair.either).capitalize() + chip, figures, told if marked else ""


def body(store: Store | None, session: Session, kept: PaperDay) -> str:
    """For a day whose backtest made other trades; worked out again with the prices that are stored now."""
    if not store or not kept.compared.startswith(runner.OTHER) or kept.left_out:
        return ""
    paper, again, title = kept.day, Backtest(store, session.spec).day(kept.day.date), "Where they part"
    if again.state == LEFT and not again.filtered:
        return card(f"<p>{CHANGED}the backtest cannot use the day now: {html.escape(again.reason)}.</p>", title)
    if not paper.trades and not again.trades:
        return card(f"<p>{CHANGED}neither of them sells anything now.</p>", title)
    found = pairs(paper, again)
    sentence = _sentence(paper, again, found)
    if not sentence:
        return card(f"<p>{CHANGED}the backtest now makes the same trades as paper, at the same or nearly the same "
                    "prices.</p>", title)
    changed = (f"<p>{CHANGED}the backtest now makes {signed(again.net)} after charges.</p>"
               if again.net != runner.backtest_net(kept) else "")
    rows = blocks([_row(p, session.spec, paper, again) for p in found], "two")
    return card(f"{changed}<p><strong>{sentence}</strong></p>{rows}"
                '<p class="small under">After the first difference the rest of the day often differs too. A minute or '
                "a few rupees apart: a price was late or was corrected after the close. If you cannot explain it, tell "
                "Claude the day.</p>", title)
