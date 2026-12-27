"""A passkey made of software, for tests: it answers the browser's two questions the way Face ID would."""
from __future__ import annotations

import hashlib
import json
import os
import struct
from typing import Any

import cbor2
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url

USER_PRESENT, USER_VERIFIED, HAS_KEY = 0x01, 0x04, 0x40


class SoftPasskey:
    def __init__(self, origin: str, rp_id: str) -> None:
        self.origin, self.rp_id = origin, rp_id
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = os.urandom(32)
        self.handle = b""

    def _client_data(self, kind: str, challenge: str, origin: str | None) -> bytes:
        return json.dumps({"type": kind, "challenge": challenge, "origin": origin or self.origin,
                           "crossOrigin": False}).encode()

    def _auth_data(self, flags: int, extra: bytes = b"") -> bytes:
        return hashlib.sha256(self.rp_id.encode()).digest() + struct.pack(">BI", flags, 0) + extra

    def create(self, options: dict[str, Any], origin: str | None = None, verified: bool = True) -> dict[str, Any]:
        self.handle = base64url_to_bytes(options["user"]["id"])
        n = self.key.public_key().public_numbers()
        cose = cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})
        flags = USER_PRESENT | HAS_KEY | (USER_VERIFIED if verified else 0)
        data = self._auth_data(flags, bytes(16) + struct.pack(">H", len(self.id)) + self.id + cose)
        return self._answer({
            "clientDataJSON": self._client_data("webauthn.create", options["challenge"], origin),
            "attestationObject": cbor2.dumps({"fmt": "none", "attStmt": {}, "authData": data})})

    def get(self, options: dict[str, Any], origin: str | None = None, verified: bool = True,
            spoil: bool = False) -> dict[str, Any]:
        client = self._client_data("webauthn.get", options["challenge"], origin)
        data = self._auth_data(USER_PRESENT | (USER_VERIFIED if verified else 0))
        signature = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        if spoil:
            signature = signature[:-1] + bytes([signature[-1] ^ 1])
        return self._answer({"clientDataJSON": client, "authenticatorData": data, "signature": signature,
                             "userHandle": self.handle})

    def _answer(self, response: dict[str, bytes]) -> dict[str, Any]:
        name = bytes_to_base64url(self.id)
        return {"id": name, "rawId": name, "type": "public-key",
                "response": {k: bytes_to_base64url(v) for k, v in response.items()}}
