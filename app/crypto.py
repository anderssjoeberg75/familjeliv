"""Envelope encryption, as in HealthChat: AES-256-GCM for data, Argon2id to derive key-encryption
keys from secrets people know (password, invite code).

Each household has one random data key (DEK). It is never stored as is, only wrapped:
- per member, with a key derived from that member's password,
- per household, with a key derived from the secret half of the invite code,
- per session, with a key derived from the session cookie's token (the server keeps only a hash of
  the token, so the database alone cannot unlock it).
"""
import base64
import contextlib
import json
import os
import threading

from argon2.low_level import Type, hash_secret_raw
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

PREFIX = "v1:"
# OWASP's Argon2id recommendation; tests lower it (tests/conftest.py).
KDF_PARAMS = {"time_cost": 3, "memory_cost": 64 * 1024, "parallelism": 4}
# Each Argon2id run takes 64 MiB. Never more than this many at once, whatever the number of requests,
# so a burst of logins cannot exhaust the server's memory (password hashing shares the limit).
ARGON2_AT_ONCE = 4
ARGON2_SLOTS = threading.BoundedSemaphore(ARGON2_AT_ONCE)
ARGON2_WAIT = 10.0  # seconds a request may wait for a slot before the server answers "busy"


class Busy(Exception):
    """Every Argon2 slot stayed taken for ARGON2_WAIT seconds."""


@contextlib.contextmanager
def argon2_slot():
    slots = ARGON2_SLOTS
    if not slots.acquire(timeout=ARGON2_WAIT):
        raise Busy()
    try:
        yield
    finally:
        slots.release()


def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode()


def _b64d(s: str) -> bytes:
    return base64.urlsafe_b64decode(s.encode())


def new_key() -> bytes:
    return os.urandom(32)


def new_salt() -> bytes:
    return os.urandom(16)


def seal(key: bytes, data: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, None)


def open_sealed(key: bytes, blob: bytes) -> bytes:
    return AESGCM(key).decrypt(blob[:12], blob[12:], None)


def enc(key: bytes, text: str | None) -> str | None:
    if text is None:
        return None
    return PREFIX + _b64e(seal(key, text.encode()))


def dec(key: bytes, value: str | None) -> str | None:
    if value is None:
        return None
    if not value.startswith(PREFIX):
        raise ValueError("Värdet är inte krypterat")
    return open_sealed(key, _b64d(value[len(PREFIX):])).decode()


def enc_json(key: bytes, obj) -> str:
    return enc(key, json.dumps(obj, ensure_ascii=False))


def dec_json(key: bytes, value: str):
    return json.loads(dec(key, value))


def kek_from_secret(secret: str, salt: bytes) -> bytes:
    with argon2_slot():
        return hash_secret_raw(secret.encode(), salt, hash_len=32, type=Type.ID, **KDF_PARAMS)


def key_from_token(token: str) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None,
                info=b"familjeliv-session-key").derive(token.encode())


def wrap(kek: bytes, dek: bytes) -> bytes:
    return seal(kek, dek)


def unwrap(kek: bytes, wrapped: bytes) -> bytes:
    return open_sealed(kek, wrapped)
