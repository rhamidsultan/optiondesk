"""A phone made of software, for the staging-sim job: it reaches the deployed server through its real web server on 443.

    python -m tests.server.client <host> enrol <link> | signed-in | refused | sign-in | closed | flood |
                                         prices <day> <state>
State (cookie and passkey) is kept in $RUNNER_TEMP between steps. The certificate is not checked: CI signs its own.
"""
from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path
from typing import Any

import httpx
from cryptography.hazmat.primitives import serialization

from tests.soft_passkey import SoftPasskey

STATE = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "soft-phone.json"


class Phone:
    def __init__(self, host: str) -> None:
        self.host, self.origin, self.cookie = host, f"https://{host}", ""
        self.key = SoftPasskey(self.origin, host)
        if STATE.exists():
            s = json.loads(STATE.read_text())
            self.cookie = s["cookie"]
            self.key.id, self.key.handle = bytes.fromhex(s["id"]), bytes.fromhex(s["handle"])
            self.key.key = serialization.load_pem_private_key(s["key"].encode(), None)  # type: ignore[assignment]
        self.http = httpx.Client(verify=False, timeout=20)

    def save(self) -> None:
        pem = self.key.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                         serialization.NoEncryption())
        STATE.touch(0o600)
        STATE.write_text(json.dumps({"cookie": self.cookie, "id": self.key.id.hex(), "handle": self.key.handle.hex(),
                                     "key": pem.decode()}))

    def ask(self, method: str, path: str, body: Any = None, **headers: str) -> httpx.Response:
        sent = {"host": self.host, "origin": self.origin, **{k.replace("_", "-"): v for k, v in headers.items()}}
        if self.cookie:
            sent["cookie"] = f"__Host-od_session={self.cookie}"
        request = self.http.build_request(method, f"https://127.0.0.1{path}", json=body, headers=sent,
                                          extensions={"sni_hostname": self.host})
        r = self.http.send(request)
        self.http.cookies.clear()
        return r

    def finish(self, r: httpx.Response) -> None:
        assert r.status_code == 200, r.text
        self.cookie = r.headers["set-cookie"].split("=", 1)[1].split(";")[0]
        self.save()


def main(host: str, what: str, *rest: str) -> None:
    if what == "closed":
        with socket.socket() as s:
            assert s.connect_ex(("127.0.0.1", 443)) != 0, "port 443 answers"
        return
    p = Phone(host)
    if what == "enrol":
        code = rest[0].split("#")[1]
        o = p.ask("POST", "/api/auth/enrol/options", {"code": code}).json()
        p.finish(p.ask("POST", "/api/auth/enrol", {"code": code, "token": o["token"],
                                                   "credential": p.key.create(o["options"])}))
    elif what == "sign-in":
        o = p.ask("POST", "/api/auth/sign-in/options", {}).json()
        p.finish(p.ask("POST", "/api/auth/sign-in", {"token": o["token"], "credential": p.key.get(o["options"])}))
    elif what == "signed-in":
        assert p.ask("GET", "/").status_code == 200
        r = p.ask("GET", "/more")
        assert r.status_code == 200 and "Signed in on" in r.text, r.status_code
    elif what == "prices":  # the app reads what deploy/prices.sh brought in
        day, state = rest
        r = p.ask("GET", f"/api/data/coverage?from={day}&to={day}&underlying=NIFTY")
        assert r.status_code == 200 and [d["state"] for d in r.json()["days"]] == [state], r.text
        assert f": {state}</h2>" in p.ask("GET", f"/data?date={day}").text
    elif what == "refused":
        assert p.ask("GET", "/").status_code == 303
    elif what == "flood":  # TC-B-19-17: a made-up X-Forwarded-For per try does not avoid the limit
        codes = [p.ask("POST", "/api/auth/enrol/options", {"code": "wrong"}, x_forwarded_for=f"198.51.100.{i}",
                       x_forwarded_proto="https").status_code for i in range(11)]
        assert codes == [400] * 10 + [429], codes
    else:
        raise SystemExit(f"unknown: {what}")


if __name__ == "__main__":
    main(*sys.argv[1:])
    print(f"phone: {sys.argv[2]} ok")
