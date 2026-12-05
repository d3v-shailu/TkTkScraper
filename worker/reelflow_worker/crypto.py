"""AES-256-GCM encryption for stored credentials.

Token format (also implemented in web/src/lib/crypto.ts; shared vectors in test-vectors/):

    v1.<key id>.<nonce>.<ciphertext+tag>

* key id      first 8 hex chars of sha256("reelflow-key-id:" + key); selects the key on decrypt
* nonce       12 random bytes, base64url without padding
* ciphertext  AES-256-GCM output with the 16-byte tag appended, base64url without padding
* AAD         "reelflow:v1:connection:<connection uuid>" binds a ciphertext to its database row,
              so a ciphertext copied to another row (or user) fails to decrypt.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
from collections.abc import Sequence

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .errors import CryptoError

VERSION = "v1"
NONCE_LEN = 12
KEY_LEN = 32
MAX_PLAINTEXT_BYTES = 64 * 1024


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _strict_b64decode(text: str) -> bytes:
    """Decode base64 in either alphabet, rejecting stray characters (unlike urlsafe_b64decode)."""
    normalized = text.replace("-", "+").replace("_", "/")
    normalized += "=" * (-len(normalized) % 4)
    return base64.b64decode(normalized.encode("ascii"), validate=True)


def _b64url_decode(text: str) -> bytes:
    try:
        return _strict_b64decode(text)
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise CryptoError("malformed encrypted value") from exc


def parse_key(raw: str) -> bytes:
    """Decode a base64 (standard or URL-safe) encryption key; it must be exactly 32 bytes."""
    text = raw.strip()
    if not text:
        raise CryptoError("encryption key is empty")
    try:
        key = _strict_b64decode(text)
    except (binascii.Error, UnicodeEncodeError) as exc:
        raise CryptoError("encryption key is not valid base64") from exc
    if len(key) != KEY_LEN:
        raise CryptoError(
            f"encryption key must decode to {KEY_LEN} bytes (got {len(key)}); "
            "generate one with: openssl rand -base64 32"
        )
    return key


def key_id(key: bytes) -> str:
    return hashlib.sha256(b"reelflow-key-id:" + key).hexdigest()[:8]


def connection_aad(connection_id: str) -> bytes:
    return f"reelflow:{VERSION}:connection:{connection_id.strip().lower()}".encode()


def generate_key() -> str:
    return base64.b64encode(os.urandom(KEY_LEN)).decode("ascii")


class Cipher:
    """Encrypts with the active key; decrypts with the active key or any previous key."""

    def __init__(self, active_key: bytes, previous_keys: Sequence[bytes] = ()) -> None:
        for key in (active_key, *previous_keys):
            if len(key) != KEY_LEN:
                raise CryptoError(f"encryption key must be {KEY_LEN} bytes")
        self._active = active_key
        self._keys = {key_id(k): k for k in (*previous_keys, active_key)}

    @property
    def has_previous_keys(self) -> bool:
        """True when older keys are configured (i.e. a rotation is in progress)."""
        return len(self._keys) > 1

    @property
    def active_key_id(self) -> str:
        return key_id(self._active)

    def encrypt(self, plaintext: str, aad: bytes) -> str:
        return self._encrypt_with_nonce(plaintext, aad, os.urandom(NONCE_LEN))

    def _encrypt_with_nonce(self, plaintext: str, aad: bytes, nonce: bytes) -> str:
        """Deterministic variant, used for test vectors only. Never reuse a nonce with a key."""
        data = plaintext.encode("utf-8")
        if len(data) > MAX_PLAINTEXT_BYTES:
            raise CryptoError("value too large to encrypt")
        sealed = AESGCM(self._active).encrypt(nonce, data, aad)
        return ".".join(
            (VERSION, self.active_key_id, _b64url_encode(nonce), _b64url_encode(sealed))
        )

    def decrypt(self, token: str, aad: bytes) -> str:
        parts = token.split(".")
        if len(parts) != 4 or parts[0] != VERSION:
            raise CryptoError("unsupported or malformed encrypted value")
        _, kid, nonce_b64, sealed_b64 = parts
        key = self._keys.get(kid)
        if key is None:
            raise CryptoError(
                "no matching encryption key (was ENCRYPTION_KEY changed without "
                "ENCRYPTION_KEY_PREVIOUS?)"
            )
        nonce = _b64url_decode(nonce_b64)
        if len(nonce) != NONCE_LEN:
            raise CryptoError("malformed encrypted value")
        try:
            return AESGCM(key).decrypt(nonce, _b64url_decode(sealed_b64), aad).decode("utf-8")
        except (InvalidTag, UnicodeDecodeError) as exc:
            raise CryptoError("decryption failed (wrong key, tampered data or wrong row)") from exc
