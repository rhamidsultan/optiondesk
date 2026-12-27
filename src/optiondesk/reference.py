"""CSV reference tables with a source on every row (PBI F-01a, #1).

The files are part of the package (`src/optiondesk/reference_data/`), so the image and the commit it was built
from pin the exact table version a backtest used. Nothing here guesses: a cell that cannot be read stops the load.
"""
from __future__ import annotations

import csv
import re
from collections.abc import Iterable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "reference_data"
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class TableError(ValueError):
    """A reference table is wrong; the message names the file, the line and, where one is to blame, the column."""


def parse_date(text: str) -> date:
    if not _DATE.fullmatch(text):
        raise ValueError(f"{text!r} is not a date like 2026-01-31")
    return date.fromisoformat(text)


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """(line number, cells) of every row; cells are stripped, blank lines skipped."""
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        try:
            header = [h.strip() for h in next(reader, [])]
            if not header or "" in header or len(set(header)) != len(header):
                raise TableError(f"{path.name}:1: the header is empty, has an unnamed column or names one twice")
            yield 1, dict.fromkeys(header, "")
            line = reader.line_num + 1  # where the row starts: a quoted cell can run over several lines
            for cells in reader:
                start, line = line, reader.line_num + 1
                if not any(c.strip() for c in cells):
                    continue
                if len(cells) != len(header):
                    raise TableError(f"{path.name}:{start}: {len(cells)} cells, the header has {len(header)}")
                yield start, {h: c.strip() for h, c in zip(header, cells, strict=True)}
        except (csv.Error, UnicodeDecodeError) as e:
            raise TableError(f"{path.name}:{reader.line_num}: not readable as CSV: {e}") from e


def load_table(path: Path, date_columns: Iterable[str]) -> list[dict[str, Any]]:
    """Rows of a table that is not a rule table (events, margins), with `date_columns` as dates."""
    dates = tuple(date_columns)
    rows = read_rows(path)
    _, header = next(rows)
    for column in ("source", *dates):
        if column not in header:
            raise TableError(f"{path.name}:1: there is no column {column}")
    out: list[dict[str, Any]] = []
    for line, cells in rows:
        if not cells["source"]:
            raise TableError(f"{path.name}:{line}: column source: empty")
        row: dict[str, Any] = dict(cells)
        for column in dates:
            try:
                row[column] = parse_date(cells[column])
            except ValueError as e:
                raise TableError(f"{path.name}:{line}: column {column}: {e}") from e
        out.append(row)
    return out
