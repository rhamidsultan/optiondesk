"""Pieces that several pages are made of (#213): the result on top, a card, an option and its stop."""
from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from optiondesk.web.rules_page import number


def hero(words: str, amount: str = "", more: str = "") -> str:
    """The heading of a day or a backtest, with its result large. `more` stands below it."""
    if not amount:
        return f'<h2 class="day" id="result">{words}{more}</h2>'
    return (f'<h2 class="day" id="result"><span class="when">{words}:</span> '
            f"{amount}{more}</h2>")


FILLED = ("Orders fill at traded prices, worse by half the usual distance between bid and ask, as measured from "
          "October 2026 to January 2027. Fast minutes, and earlier years, may have cost more.")


def card(content: str, title: str = "", link: str = "") -> str:
    """`title` may hold markup of ours, never the owner's words unescaped."""
    head = f'<div class="title"><h2>{title}</h2>{link}</div>' if title else ""
    return f'<section class="card">{head}{content}</section>' if content else ""


def tiles(rows: list[tuple[str, str]]) -> str:
    odd = len(rows) % 2
    lines = "".join(f'<div{" class=\"last\"" if odd and n == len(rows) - 1 else ""}><dt>{a}</dt><dd>{b}</dd></div>'
                    for n, (a, b) in enumerate(rows))
    return f'<dl class="tiles">{lines}</dl>'


def whole(paise: int, sign: bool = True) -> str:
    """Whole rupees, so that several figures fit beside each other on a phone."""
    size = number(round(abs(paise) / 100))
    if not sign or size == "0":
        return f"₹{size}"
    return f'<span class="whole {"up" if paise > 0 else "down"}">{"+" if paise > 0 else "−"}\u2060₹{size}</span>'


Block = tuple[bool, str, Sequence[tuple[str, str]], str]  # the best one, its heading, its figures, what stands below


def blocks(rows: Sequence[Block], kind: str = "") -> str:
    """Things to compare, one below the other, the same figure always in the same place: nothing to swipe on a phone.
    `kind` "named": the headings are names rather than short values, and stand above the figures."""
    out = ""
    for best, heading, figures, below in rows:
        cells = "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in figures)
        out += (f'<li{" class=\"best\"" if best else ""}><p>{heading}</p><dl>{cells}</dl>'
                f'{f"<div class=\"small\">{below}</div>" if below else ""}</li>')
    return f'<ul class="tried{f" {kind}" if kind else ""}">{out}</ul>'


def rail(what: str, sold: Decimal, last: Decimal, stop: Decimal) -> str:
    """From nothing on the left to the stop on the right: where the option was sold and where it is now. Everything is
    placed in percent, so the picture has any width and needs no style of its own."""
    top = max(stop, sold, Decimal("0.05"))

    def at(price: Decimal) -> float:
        return round(float(min(max(price / top, Decimal(0)), Decimal(1))) * 100, 1)

    a, b, now = at(min(sold, last)), at(max(sold, last)), at(last)
    kind, word = ("up", "gain") if last <= sold else ("down", "loss")
    return (f'<svg class="rail" width="100%" height="24" role="img" aria-label="{what} at {last:.2f}, sold at '
            f'{sold:.2f}, stop at {stop:.2f}"><rect class="way" x="0" y="9" width="100%" height="6" rx="3"/>'
            f'<rect class="{word}" x="{a}%" y="9" width="{round(b - a, 1)}%" height="6"/>'
            f'<rect class="sold" x="{at(sold)}%" y="4" width="2" height="16"/>'
            f'<rect class="stop" x="{at(stop)}%" y="2" width="4" height="20" rx="2" transform="translate(-4 0)"/>'
            f'<circle class="at {kind}" cx="{min(max(now, 2.5), 97.5)}%" cy="12" r="6"/></svg>')
