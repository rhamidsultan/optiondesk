"""Where a paper day and its backtest part: every sale and purchase of both, side by side (PBI #220, part of #96)."""
from __future__ import annotations

import html
from dataclasses import dataclass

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

CHANGED = "The stored prices or the app changed since this day was compared: "


@dataclass(frozen=True)
class Pair:
    """The same sale or purchase in both, or one that only one of them made."""
    paper: Trade | None
    backtest: Trade | None

    @property
    def either(self) -> Trade:
        found = self.paper or self.backtest
        assert found
        return found

    @property
    def alike(self) -> bool:
        return bool(self.paper and self.backtest and runner.near(self.paper, self.backtest))

    @property
    def first(self) -> tuple[object, bool, int]:
        """When it first happened in one of them; a sale before a purchase, the call before the put."""
        return (min(t.at for t in (self.paper, self.backtest) if t), self.either.side != SELL,
                RIGHTS.index(self.either.right))


def pairs(paper: Day, backtest: Day) -> list[Pair]:
    """Each option is sold and bought back in turns, so its first trade belongs to its first, its second to its
    second."""
    out = []
    for right in RIGHTS:
        ours = [t for t in paper.trades if t.right == right]
        theirs = [t for t in backtest.trades if t.right == right]
        out += [Pair(ours[n] if n < len(ours) else None, theirs[n] if n < len(theirs) else None)
                for n in range(max(len(ours), len(theirs)))]
    return sorted(out, key=lambda pair: pair.first)


def _did(t: Trade) -> str:
    again = " again" if t.reason == REENTERED else ""
    return f"{'sold' if t.side == SELL else 'bought back'} the {LEGS[t.right]}{again}"


def _at(t: Trade) -> str:
    return f"{t.at:%H:%M} at ₹{t.price:.2f}"


def _sentence(paper: Day, backtest: Day, found: list[Pair]) -> str:
    """The first thing that differs; nothing when all is as good as the same."""
    if paper.trades and backtest.trades and (paper.strike, paper.expiry) != (backtest.strike, backtest.expiry):
        ours, theirs = (f"the {number(d.strike or 0)} that expires {day_text(d.expiry, year=False)}" if d.expiry else
                        "another option" for d in (paper, backtest))
        return (f"They part at the entry: paper sold {ours}, the backtest {theirs}. The index stood at {paper.index} "
                f"for paper and at {backtest.index} for the backtest.")
    one = next((p for p in found if not p.alike), None)
    if not one:
        return ""
    if one.paper and one.backtest:
        if (one.paper.at, one.paper.price) == (one.backtest.at, one.backtest.price):
            return f"They part at {one.first[0]:%H:%M}: both {_did(one.paper)} at the same price, for other reasons."
        return (f"They part at {one.first[0]:%H:%M}: paper {_did(one.paper)} at {_at(one.paper)}, the backtest at "
                f"{_at(one.backtest)}.")
    who = "paper" if one.paper else "the backtest"
    return f"They part at {one.either.at:%H:%M}: only {who} {_did(one.either)}, at ₹{one.either.price:.2f}."


def _row(pair: Pair, spec: Spec) -> tuple[bool, str, list[tuple[str, str]], str]:
    t = pair.either
    only = "" if pair.paper and pair.backtest else f"only {'paper' if pair.paper else 'the backtest'}"
    chip = "" if pair.alike else f' <span class="chip doubt">{only or "differs"}</span>'
    reasons = [(name, reason_of(x, spec)) for name, x in (("Paper", pair.paper), ("Backtest", pair.backtest)) if x]
    told = ("" if pair.alike else
            "".join(f"<p>{name}: {reason}.</p>" for name, reason in reasons if reason))
    return (False, _did(t).capitalize() + chip, [
        ("Paper", _at(pair.paper) if pair.paper else "–"), ("Backtest", _at(pair.backtest) if pair.backtest else "–")],
            told)


def body(store: Store | None, session: Session, kept: PaperDay) -> str:
    """For a day whose backtest made other trades; worked out again with the prices that are stored now."""
    if not store or not kept.compared.startswith(runner.OTHER) or kept.left_out:
        return ""
    again, title = Backtest(store, session.spec).day(kept.day.date), "Where they part"
    if again.state == LEFT and again.reason and not again.filtered:
        return card(f"<p>{CHANGED}the backtest cannot use the day now: {html.escape(again.reason)}.</p>", title)
    if not kept.day.trades or not again.trades:
        idle, day = ("Paper", kept.day) if not kept.day.trades else ("The backtest", again)
        if not (kept.day.trades or again.trades):
            return card(f"<p>{CHANGED}neither of them sells anything now.</p>", title)
        return card(f"<p>{idle} sold nothing: {html.escape(day.reason)}. The other one traded.</p>", title)
    found = pairs(kept.day, again)
    sentence = _sentence(kept.day, again, found)
    if not sentence:
        return card(f"<p>{CHANGED}the backtest now makes the same trades as paper.</p>", title)
    return card(f"<p><strong>{sentence}</strong></p>{blocks([_row(p, session.spec) for p in found], 'two')}"
                '<p class="small under">After the first difference the rest of the day often differs too. A minute or '
                "a few rupees apart: a price was late or was corrected after the close. If you cannot explain it, tell "
                "Claude the day.</p>", title)
