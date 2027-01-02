"""python -m optiondesk.alerts.admin telegram: connects the owner's bot (#229).

deploy/alerts.sh runs it in the container.

The bot's key comes in on standard input and goes out, with the chat, on standard output, for the script to keep in a
file that only the alerts program can read. What the owner reads goes to standard error and never holds the key.
"""
from __future__ import annotations

import json
import secrets
import sys
import time
from collections.abc import Callable
from typing import TextIO

from optiondesk.alerts import telegram
from optiondesk.alerts.telegram import TOKEN, Ask, Chat, TelegramError

WAIT = 300  # seconds for the owner to open the bot


def connect(token: str, say: Callable[[str], None], call: Ask = telegram.ask, wait: float = WAIT,
            pause: float = 2) -> Chat | None:
    """Whoever sends the bot the word of this moment is the owner: a stranger who finds the bot does not know it."""
    if not TOKEN.fullmatch(token):
        say("That is not a bot's key. It looks like 123456789:AAE… and comes from @BotFather.")
        return None
    name, word, after = str(call(token, "getMe", {})["username"]), secrets.token_urlsafe(9), 0
    say(f"Found your bot {name}. Now open this on your phone and tap Start:\n\n  https://t.me/{name}?start={word}\n")
    until = time.monotonic() + wait
    while time.monotonic() < until:
        for update in call(token, "getUpdates", {"offset": after + 1, "timeout": 0,
                                                 "allowed_updates": ["message", "callback_query"]}) or []:
            after = max(after, int(update["update_id"]))
            message = update.get("message") or {}
            chat = message.get("chat") or {}
            if message.get("text") == f"/start {word}" and chat.get("type") == "private":
                out = Chat(token, int(chat["id"]), name)
                telegram.send(out, "optiondesk is connected. Its messages come here.", call=call)
                return out
        time.sleep(pause)
    say("Nobody tapped Start within 5 minutes. Run the command again.")
    return None


def main(argv: list[str], given: TextIO = sys.stdin) -> int:
    def say(text: str) -> None:
        print(text, file=sys.stderr)

    if argv != ["telegram"]:
        say("use: telegram")
        return 2
    try:
        found = connect(given.readline().strip(), say)
    except TelegramError as e:
        say(f"{e}.")
        return 1
    if not found:
        return 1
    print(json.dumps({"token": found.token, "chat": found.chat, "name": found.name}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
