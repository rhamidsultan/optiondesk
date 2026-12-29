"""The HTML pages. Every page is built by `page`, so every page names its environment (S0-04 AC7, B-19 AC10)."""
from __future__ import annotations

import html
from datetime import datetime
from zoneinfo import ZoneInfo

from optiondesk.env import Environment

BASE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="color-scheme" content="light dark"><title>{title} · optiondesk · {label}</title>
<link rel="stylesheet" href="/static/app.css"></head>
<body{attrs}>
{bar}
<main>{body}</main>{script}
</body></html>"""

NOT_LIVE_BAR = '<div class="bar not-live" data-env-bar="not-live" role="status">{label}: not live, no real orders</div>'
LIVE_BAR = '<div class="bar live" data-env-bar="live" role="status">LIVE: real money</div>'
INDIA = ZoneInfo("Asia/Kolkata")
_SCRIPT = '<script src="/static/app.js" defer></script>'


def page(environment: Environment, title: str, body: str, attrs: str = "", script: bool = False) -> str:
    label = environment.name.upper()
    bar = LIVE_BAR if environment.is_live else NOT_LIVE_BAR.format(label=label)
    return BASE.format(title=html.escape(title), label=label, bar=bar, body=body, attrs=attrs,
                       script=_SCRIPT if script else "")


def sign_in(environment: Environment) -> str:
    return page(environment, "Sign in", '''<h1>optiondesk</h1>
<p>Sign in with Face ID, Touch ID or your device's passkey.</p>
<button id="sign-in" type="button">Sign in</button>
<p id="message" role="alert"></p>
<p class="small">New device? Make a link on the server with
<code>cd ~/optiondesk &amp;&amp; sudo deploy/passkey.sh add</code> and open it here.</p>''',
                ' data-page="sign-in"', script=True)


def enrol(environment: Environment) -> str:
    return page(environment, "Add this device", '''<h1>Add this device</h1>
<p>This saves a passkey on it. After that, Face ID or Touch ID signs you in.</p>
<button id="enrol" type="button">Add this device</button>
<p id="message" role="alert"></p>
<p><a href="/signin">Sign in instead</a></p>''', ' data-page="enrol"', script=True)


def signed_in(environment: Environment, title: str, body: str, name: str, expires_at: datetime) -> str:
    """A page that leaves by itself when the sign-in ends (static/app.js)."""
    return page(environment, title, body, f' data-page="{name}" data-expires="{int(expires_at.timestamp())}"',
                script=True)


def home(environment: Environment, version: str, device: str, expires_at: datetime) -> str:
    until = expires_at.astimezone(INDIA)
    return signed_in(environment, "Start", f'''<h1>optiondesk</h1>
<dl><dt>Environment</dt><dd>{environment.name.upper()}</dd><dt>Version</dt><dd>{html.escape(version)}</dd>
<dt>Signed in on</dt><dd>{html.escape(device)}</dd><dt>Until</dt><dd>{until:%d %b %Y, %H:%M} IST</dd></dl>
<nav class="menu" aria-label="Pages"><a href="/paper">Paper trading</a><a href="/runs">Backtests</a>
<a href="/backtest">Backtest of a day</a><a href="/straddle">Straddle chart</a><a href="/data">Price history</a>
<a href="/rules">Market rules</a></nav>
<button id="sign-out" type="button" class="quiet">Sign out</button>
<p id="message" role="alert"></p>''', "home", expires_at)


def message(environment: Environment, title: str, text: str) -> str:
    return page(environment, title, f"<h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>"
                             "<p><a href='/'>Go to the start</a></p>")
