"""The two passkey exchanges, on top of the `webauthn` library (PBI B-19, #42)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import psycopg.errors
import webauthn
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from optiondesk.auth.settings import AuthSettings
from optiondesk.auth.store import Store


class Refused(Exception):
    """The try failed. The message is safe to show; the reason goes to the log."""

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


BAD_LINK = "This link was used already or has run out. Make a new one on the server."
BAD_SIGN_IN = "That did not work. Try again, or add this device with a new link from the server."


@dataclass(frozen=True)
class Passkeys:
    settings: AuthSettings
    store: Store

    # ---- add a device
    def enrol_options(self, code: str, address: str) -> tuple[str | None, dict[str, Any]]:
        user = self.store.link_user(code)
        if not user:
            raise Refused(BAD_LINK, "bad link")
        options = webauthn.generate_registration_options(
            rp_id=self.settings.rp_id, rp_name="optiondesk", user_id=bytes(user["handle"]), user_name=user["name"],
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED, user_verification=UserVerificationRequirement.REQUIRED),
            exclude_credentials=[PublicKeyCredentialDescriptor(id=k.credential_id)
                                 for k in self.store.passkeys(user["id"])])
        token = self.store.new_challenge("enrol", options.challenge, address)
        return token, json.loads(webauthn.options_to_json(options))

    def enrol(self, code: str, token: str, credential: dict[str, Any], device: str, address: str) -> str:
        """Store the new passkey and return a session."""
        if not self.store.link_user(code):
            raise Refused(BAD_LINK, "bad link")
        challenge = self.store.take_challenge("enrol", token)
        if challenge is None:
            raise Refused("That took too long. Open the link again.", "no challenge")
        try:
            done = webauthn.verify_registration_response(
                credential=credential, expected_challenge=challenge, expected_rp_id=self.settings.rp_id,
                expected_origin=self.settings.origin, require_user_verification=True)
        except Exception as e:  # the library raises many types on bad input; all mean "refused"
            raise Refused("This device could not be added. Open the link again.",
                          f"registration {type(e).__name__}") from e
        try:
            key = self.store.add_passkey(code, done.credential_id, done.credential_public_key, done.sign_count, device,
                                         address)
        except psycopg.errors.UniqueViolation as e:
            raise Refused("This device is added already. Sign in.", "passkey exists") from e
        if key is None:
            raise Refused(BAD_LINK, "link used meanwhile")
        return self._session(key, done.sign_count, address)

    # ---- sign in
    def sign_in_options(self, address: str) -> tuple[str | None, dict[str, Any]]:
        options = webauthn.generate_authentication_options(
            rp_id=self.settings.rp_id, user_verification=UserVerificationRequirement.REQUIRED)
        token = self.store.new_challenge("sign-in", options.challenge, address)
        return token, json.loads(webauthn.options_to_json(options))

    def sign_in(self, token: str, credential: dict[str, Any], address: str) -> str:
        challenge = self.store.take_challenge("sign-in", token)
        if challenge is None:
            raise Refused(BAD_SIGN_IN, "no challenge")
        try:
            key = self.store.passkey(base64url_to_bytes(str(credential["id"])))
        except Exception as e:
            raise Refused(BAD_SIGN_IN, "malformed credential") from e
        if key is None:
            raise Refused(BAD_SIGN_IN, "unknown passkey")
        try:
            done = webauthn.verify_authentication_response(
                credential=credential, expected_challenge=challenge, expected_rp_id=self.settings.rp_id,
                expected_origin=self.settings.origin, credential_public_key=key.public_key,
                credential_current_sign_count=key.sign_count, require_user_verification=True)
        except Exception as e:
            raise Refused(BAD_SIGN_IN, f"sign-in {type(e).__name__}") from e
        return self._session(key.id, done.new_sign_count, address)

    def _session(self, passkey_id: int, sign_count: int, address: str) -> str:
        session = self.store.new_session(passkey_id, sign_count, self.settings.session_hours, address)
        if session is None:
            raise Refused(BAD_SIGN_IN, "passkey removed meanwhile")
        return session


def device_name(user_agent: str) -> str:
    for mark, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android phone"), ("Macintosh", "Mac"),
                       ("Windows", "Windows PC"), ("Linux", "Linux PC")):
        if re.search(mark, user_agent):
            return name
    return "Unknown device"
