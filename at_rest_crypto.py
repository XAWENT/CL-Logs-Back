"""AES-GCM encryption for private values stored in SQLite."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from config import Config

AAD = b"CL-Logs-At-Rest-v1"
PREFIX = "enc:v1:"


def _key() -> bytes:
    try:
        raw = base64.urlsafe_b64decode(Config.DATA_ENCRYPTION_KEY.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise RuntimeError("DATA_ENCRYPTION_KEY must be URL-safe base64 for 32 random bytes") from exc
    if len(raw) != 32:
        raise RuntimeError("DATA_ENCRYPTION_KEY must decode to exactly 32 bytes")
    return raw


def storage_lookup_digest(value: str) -> str:
    """Keyed lookup fingerprint for private contact values; prevents DB-only enumeration."""
    return hmac.new(_key(), b"cl-logs-contact-v1:" + str(value).encode("utf-8"), hashlib.sha256).hexdigest()


def encrypt_storage_value(value: str) -> str:
    nonce = secrets.token_bytes(12)
    ciphertext = AESGCM(_key()).encrypt(nonce, str(value).encode("utf-8"), AAD)
    return PREFIX + base64.urlsafe_b64encode(nonce).decode("ascii") + ":" + base64.urlsafe_b64encode(ciphertext).decode("ascii")


def decrypt_storage_value(value: str) -> str:
    if not isinstance(value, str) or not value.startswith(PREFIX):
        raise ValueError("unsupported or unencrypted storage value")
    parts = value[len(PREFIX):].split(":", 1)
    if len(parts) != 2:
        raise ValueError("invalid encrypted log record")
    nonce = base64.urlsafe_b64decode(parts[0].encode("ascii"))
    ciphertext = base64.urlsafe_b64decode(parts[1].encode("ascii"))
    if len(nonce) != 12:
        raise ValueError("invalid AES-GCM nonce")
    return AESGCM(_key()).decrypt(nonce, ciphertext, AAD).decode("utf-8")
