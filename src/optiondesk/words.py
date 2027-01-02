"""Days and amounts as the owner reads them, on a page or in a message."""
from __future__ import annotations

from datetime import date

from optiondesk.numbers import indian


def day_text(day: date, year: bool = True) -> str:
    return f"{day:%a} {day.day} {day:%b %Y}" if year else f"{day:%a} {day.day} {day:%b}"


def rupees(paise: int) -> str:
    whole, rest = divmod(paise, 100)
    return f"₹{indian(whole)}.{rest:02d}"


def signed_text(paise: int) -> str:
    return f"{'+' if paise > 0 else '−' if paise < 0 else ''}{rupees(abs(paise))}"
