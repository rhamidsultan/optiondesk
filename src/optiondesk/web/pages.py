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
<main>{body}</main>{tabs}{script}
</body></html>"""

NOT_LIVE_BAR = '<div class="bar not-live" data-env-bar="not-live" role="status">{label}: not live, no real orders</div>'
LIVE_BAR = '<div class="bar live" data-env-bar="live" role="status">LIVE: real money</div>'
TABS = (("home", "/", "Home"), ("paper", "/paper", "Paper"), ("straddle", "/straddle", "Chart"),
        ("runs", "/runs", "Backtests"), ("more", "/more", "More"))
PARENT = {"backtest": "runs", "compare": "runs", "results": "paper", "data": "more",
          "rules": "more", "alerts": "more", "health-page": "more"}  # the tab a page belongs to
ICONS = {"home": "M4 11l8-7 8 7v9h-5v-6H9v6H4z", "paper": "M4 7h16M4 12h10M4 17h13", "straddle": "M3 17l6-6 4 4 8-9",
         "runs": "M4 12a8 8 0 1 0 3-6.2M4 4v4h4M12 8v4l3 2", "more": "M5 6h14M5 12h14M5 18h14",
         "backtest": "M5 5h14v15H5zM5 10h14M9 3v4M15 3v4", "data": "M5 20V10M10 20V4M15 20v-8M20 20V7",
         "rules": "M6 3h9l4 4v14H6zM9 11h7M9 15h7", "alerts": "M6 17V11a6 6 0 0 1 12 0v6l2 2H4zM10 21h4",
         "health-page": "M3 12h4l3-7 4 14 3-7h4"}
INDIA = ZoneInfo("Asia/Kolkata")
_SCRIPT = '<script src="/static/app.js" defer></script>'


def page(environment: Environment, title: str, body: str, attrs: str = "", script: bool = False, tabs: str = "") -> str:
    label = environment.name.upper()
    bar = LIVE_BAR if environment.is_live else NOT_LIVE_BAR.format(label=label)
    return BASE.format(title=html.escape(title), label=label, bar=bar, body=body, attrs=attrs,
                       script=_SCRIPT if script else "", tabs=tabs)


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
    return page(environment, title, body, f' class="tabbed" data-page="{name}" '
                f'data-expires="{int(expires_at.timestamp())}"', script=True, tabs=_tabs(name))


def icon(name: str) -> str:
    return f'<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="{ICONS[name]}"/></svg>'


def _tabs(name: str) -> str:
    here = PARENT.get(name, name)
    links = "".join(f'<a href="{path}"{" aria-current=\"page\"" if tab == here else ""}>{icon(tab)}{text}</a>'
                    for tab, path, text in TABS)
    return f'\n<nav class="tabs" aria-label="Main">{links}</nav>'


def more(environment: Environment, version: str, device: str, expires_at: datetime) -> str:
    until = expires_at.astimezone(INDIA)
    links = "".join(f'<a href="/{name}">{icon(name)}<span>{text}<small>{what}</small></span></a>'
                    for name, text, what in (
        ("backtest", "Backtest of a day", "every sale, stop and re-entry of one day"),
        ("data", "Price history", "which days have prices"),
        ("rules", "Market rules", "expiries, lots, hours and charges of a day"),
        ("alerts", "Alerts", "what reaches your phone, and what was sent"),
        ("health-page", "Health", "whether each part works")))
    return signed_in(environment, "More", f'''<h1>More</h1>
<section class="card"><nav class="menu" aria-label="Pages">{links}</nav></section>
<section class="card"><h2>This app</h2><dl class="rows"><dt>Environment</dt><dd>{environment.name.upper()}</dd>
<dt>Version</dt><dd>{html.escape(version)}</dd><dt>Signed in on</dt><dd>{html.escape(device)}</dd>
<dt>Until</dt><dd>{until:%d %b %Y, %H:%M} IST</dd></dl></section>
<button id="sign-out" type="button" class="quiet">Sign out</button>
<p id="message" role="alert"></p>''', "more", expires_at)


def message(environment: Environment, title: str, text: str) -> str:
    return page(environment, title, f"<h1>{html.escape(title)}</h1><p>{html.escape(text)}</p>"
                             "<p><a href='/'>Go to the start</a></p>")
