"""Made-up raw price files, in the shape the owner's files have."""
import gzip
from datetime import datetime, timedelta
from pathlib import Path

from optiondesk.prices.store import INDIA

NOW = datetime(2026, 12, 29, 21, 0, tzinfo=INDIA)


def quiet(_: str) -> None:
    pass


def raw(path: Path, header: str, rows: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join([header, *rows]) + "\n"
    path.write_bytes(gzip.compress(text.encode(), mtime=0) if path.suffix == ".gz" else text.encode())
    return path


def minutes(day: str, count: int, price: float, volume: str = "65,130") -> list[str]:
    start = datetime.fromisoformat(f"{day} 09:15")
    return [f"{start + timedelta(minutes=i)},{price + i},{price + i + 1.5},{price + i - .95},{price + i + .05}"
            f"{',' + volume if volume else ''}" for i in range(count)]
