"""The owner's own Telegram bot. Its key is in every address it is called at, so no address is ever logged or shown."""
from __future__ import annotations

import http.client
import json
import re
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

HOST = "https://api.telegram.org"
TOKEN = re.compile(r"\d{5,20}:[A-Za-z0-9_-]{30,60}", re.ASCII)
SEEN = re.compile(r"seen:(\d{1,18})", re.ASCII)


class TelegramError(Exception):
    """What went wrong, in words that hold no key."""


@dataclass(frozen=True)
class Chat:
    """The file deploy/alerts.sh keeps on the server; only the alerts program can read it."""
    token: str
    chat: int
    name: str  # of the bot

    @classmethod
    def load(cls, path: Path) -> Chat | None:
        try:
            r = json.loads(path.read_text())
            out = cls(r["token"], r["chat"], r["name"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        return out if TOKEN.fullmatch(str(out.token)) and type(out.chat) is int else None

    def __repr__(self) -> str:
        return f"Chat({self.name})"


Ask = Callable[[str, str, dict[str, Any]], Any]


def ask(token: str, what: str, data: dict[str, Any], timeout: float = 10) -> Any:
    request = urllib.request.Request(f"{HOST}/bot{token}/{what}", data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            found = json.load(answer)
    except urllib.error.HTTPError as e:
        why = {401: "Telegram does not know this bot any more", 403: "you have blocked the bot",
               404: "Telegram does not know this bot", 429: "too many messages; Telegram asks to wait"}
        raise TelegramError(why.get(e.code, f"Telegram answered with error {e.code}")) from None
    except (OSError, ValueError, http.client.HTTPException) as e:
        raise TelegramError(f"Telegram could not be reached ({type(e).__name__})") from None
    if not isinstance(found, dict) or not found.get("ok"):
        raise TelegramError("Telegram refused the message")
    return found.get("result")


def send(to: Chat, text: str, number: int | None = None, call: Ask = ask) -> None:
    """`number`: the alert that a button under the message marks as seen."""
    data: dict[str, Any] = {"chat_id": to.chat, "text": text[:4000], "disable_web_page_preview": True}
    if number is not None:
        data["reply_markup"] = {"inline_keyboard": [[{"text": "Seen", "callback_data": f"seen:{number}"}]]}
    call(to.token, "sendMessage", data)


def answers(to: Chat, after: int, call: Ask = ask) -> tuple[int, list[int]]:
    """(the last update there was, the alerts the owner marked as seen). Anybody else's taps are left alone."""
    seen = []
    for update in call(to.token, "getUpdates", {"offset": after + 1, "timeout": 0,
                                                "allowed_updates": ["callback_query"]}) or []:
        after = max(after, int(update["update_id"]))
        tap = update.get("callback_query") or {}
        found = SEEN.fullmatch(str(tap.get("data", "")))
        if found and (tap.get("from") or {}).get("id") == to.chat:
            seen.append(int(found[1]))
            call(to.token, "answerCallbackQuery", {"callback_query_id": tap.get("id"), "text": "Marked as seen"})
    return after, seen
