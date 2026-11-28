"""Per-device authenticated encryption for incoming event payloads."""
from __future__ import annotations

import base64
import hashlib
import json
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


AAD = b"CL-Logs-Ingest-v1"


def _key(device_key: str) -> bytes:
    return hashlib.sha256(b"cl-logs-ingest-v1:" + device_key.encode("utf-8")).digest()


def decrypt_envelope(envelope: dict, device_key: str):
    if not isinstance(envelope, dict) or envelope.get("v") != 1:
        raise ValueError("unsupported envelope")
    nonce = base64.urlsafe_b64decode(envelope["nonce"].encode("ascii"))
    ciphertext = base64.urlsafe_b64decode(envelope["ciphertext"].encode("ascii"))
    if len(nonce) != 12 or not ciphertext or len(ciphertext) > 200_000:
        raise ValueError("invalid envelope size")
    plaintext = AESGCM(_key(device_key)).decrypt(nonce, ciphertext, AAD)
    payload = json.loads(plaintext.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("invalid payload")
    return payload, nonce
