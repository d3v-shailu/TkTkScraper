"""Tests for AES-256-GCM credential encryption, including the shared test vectors."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from reelflow_worker.crypto import Cipher, connection_aad, generate_key, key_id, parse_key
from reelflow_worker.errors import CryptoError

AAD = connection_aad("11111111-2222-4333-8444-555555555555")
VECTORS_PATH = Path(__file__).resolve().parents[2] / "test-vectors" / "crypto-v1.json"
VECTORS = json.loads(VECTORS_PATH.read_text(encoding="utf-8"))


def test_generate_key_is_valid() -> None:
    assert len(parse_key(generate_key())) == 32


def test_round_trip_with_random_nonce() -> None:
    cipher = Cipher(parse_key(generate_key()))
    token = cipher.encrypt("secret ✓", AAD)
    assert token.startswith("v1.")
    assert cipher.decrypt(token, AAD) == "secret ✓"


def test_each_encryption_uses_a_fresh_nonce() -> None:
    cipher = Cipher(parse_key(generate_key()))
    assert cipher.encrypt("x", AAD) != cipher.encrypt("x", AAD)


def test_wrong_row_aad_is_rejected() -> None:
    cipher = Cipher(parse_key(generate_key()))
    token = cipher.encrypt("x", AAD)
    with pytest.raises(CryptoError):
        cipher.decrypt(token, connection_aad("99999999-2222-4333-8444-555555555555"))


def test_tampering_is_rejected() -> None:
    cipher = Cipher(parse_key(generate_key()))
    token = cipher.encrypt("x", AAD)
    i = token.rindex(".") + 3
    flipped = token[:i] + ("B" if token[i] == "A" else "A") + token[i + 1 :]
    with pytest.raises(CryptoError):
        cipher.decrypt(flipped, AAD)


@pytest.mark.parametrize(
    "bad", ["", "v1", "v1.a.b", "v2.a.b.c", "v1.a.b.c.d", "not a token", "v1.k.n!c"]
)
def test_malformed_tokens_are_rejected(bad: str) -> None:
    cipher = Cipher(parse_key(generate_key()))
    with pytest.raises(CryptoError):
        cipher.decrypt(bad, AAD)


def test_parse_key_accepts_both_base64_alphabets() -> None:
    std = generate_key()
    urlsafe = std.replace("+", "-").replace("/", "_")
    assert parse_key(std) == parse_key(urlsafe)


@pytest.mark.parametrize(
    "bad", ["", "   ", "c2hvcnQ=", "!!!not base64!!!", "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBka"]
)
def test_parse_key_rejects_bad_input(bad: str) -> None:
    with pytest.raises(CryptoError):
        parse_key(bad)


def test_key_id_is_stable_and_short() -> None:
    key = parse_key(generate_key())
    assert key_id(key) == key_id(key)
    assert len(key_id(key)) == 8


def test_rotation_old_key_decrypts_only_when_listed() -> None:
    old = parse_key(generate_key())
    token = Cipher(old).encrypt("keep me", AAD)
    with pytest.raises(CryptoError, match="no matching encryption key"):
        Cipher(parse_key(generate_key())).decrypt(token, AAD)
    assert Cipher(parse_key(generate_key()), [old]).decrypt(token, AAD) == "keep me"


def test_oversized_plaintext_is_rejected() -> None:
    cipher = Cipher(parse_key(generate_key()))
    with pytest.raises(CryptoError, match="too large"):
        cipher._encrypt_with_nonce("x" * (64 * 1024 + 1), AAD, bytes(12))


@pytest.mark.parametrize("vector", VECTORS["vectors"], ids=lambda v: v["name"])
def test_matches_python_and_typescript_shared_vectors(vector: dict) -> None:
    cipher = Cipher(
        parse_key(VECTORS["key"]),
        [parse_key(VECTORS["previous_key"])],
    )
    aad = connection_aad(vector["connection_id"])
    assert cipher.decrypt(vector["token"], aad) == vector["plaintext"]
    assert cipher.decrypt(vector["token_old_key"], aad) == vector["plaintext"]
    assert (
        cipher._encrypt_with_nonce(vector["plaintext"], aad, bytes.fromhex(vector["nonce"]))
        == vector["token"]
    )
    assert vector["token"].split(".")[1] == key_id(parse_key(VECTORS["key"]))
