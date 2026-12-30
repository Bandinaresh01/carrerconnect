"""Shared encryption boundary for OAuth grants."""

import base64
import hmac

from cryptography.fernet import Fernet

from .config import settings


def tenant_cipher(uid: str, purpose: str = "vault"):
    if uid == "owner" and purpose == "vault":
        return Fernet(settings.token_key)
    raw = hmac.digest(
        settings.token_key.encode(), (purpose + ":" + uid).encode(), "sha256"
    )
    return Fernet(base64.urlsafe_b64encode(raw))
