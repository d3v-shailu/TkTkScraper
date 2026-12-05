"""Tests for environment configuration."""

from __future__ import annotations

import socket

import pytest

from reelflow_worker.config import load_settings
from reelflow_worker.crypto import parse_key
from reelflow_worker.errors import ConfigError

KEY = "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="


def test_valid_settings_load_with_normalized_url(make_settings) -> None:
    s = make_settings(supabase_url="https://abcdxyz.supabase.co/rest/v1/")
    assert s.supabase_url == "https://abcdxyz.supabase.co"
    assert s.log_level == "INFO"
    assert s.health_port == 8080


def test_missing_fields_list_every_problem_without_echoing() -> None:
    with pytest.raises(ConfigError) as exc:
        load_settings()
    text = str(exc.value)
    assert "SUPABASE_URL: is required but not set" in text
    assert "SUPABASE_SERVICE_ROLE_KEY: is required but not set" in text
    assert "ENCRYPTION_KEY: is required but not set" in text
    assert "x" * 24 not in text  # values are never echoed


def test_url_must_be_full_url(make_settings) -> None:
    with pytest.raises(ConfigError, match="full URL"):
        make_settings(supabase_url="abcdxyz")


def test_service_key_too_short(make_settings) -> None:
    with pytest.raises(ConfigError, match="service_role key"):
        make_settings(supabase_service_role_key="short")


def test_encryption_key_must_decode_to_32_bytes(make_settings) -> None:
    with pytest.raises(ConfigError, match="32 bytes"):
        make_settings(encryption_key="c2hvcnQ=")


def test_previous_keys_validated_individually(make_settings) -> None:
    with pytest.raises(ConfigError, match="ENCRYPTION_KEY_PREVIOUS"):
        make_settings(encryption_key_previous=f"{KEY},nonsense!")


def test_blank_previous_key_becomes_none(make_settings) -> None:
    s = make_settings(encryption_key_previous="   ")
    assert s.encryption_key_previous is None
    assert s.secret_values()  # still holds the two main secrets


def test_health_port_bounds(make_settings) -> None:
    with pytest.raises(ConfigError, match="between 1 and 65535"):
        make_settings(health_port=0)
    with pytest.raises(ConfigError, match="between 1 and 65535"):
        make_settings(health_port=70000)


def test_request_timeout_bounds(make_settings) -> None:
    with pytest.raises(ConfigError, match="between 1 and 300"):
        make_settings(request_timeout_seconds=0.5)


def test_resolved_worker_id_defaults_to_hostname(make_settings) -> None:
    s = make_settings(worker_id="")
    assert s.resolved_worker_id == socket.gethostname()
    assert make_settings(worker_id="  worker-7  ").resolved_worker_id == "worker-7"


def test_build_cipher_round_trip_and_rotation(make_settings) -> None:
    old = "Hx4dHBsaGRgXFhUUExIREA8ODQwLCgkIBwYFBAMCAQA="
    s = make_settings(encryption_key_previous=old)
    cipher = s.build_cipher()
    token = cipher.encrypt("secret", b"aad")
    assert cipher.decrypt(token, b"aad") == "secret"
    from reelflow_worker.crypto import Cipher

    old_cipher = Cipher(parse_key(old))
    old_token = old_cipher.encrypt("legacy", b"aad")
    assert cipher.decrypt(old_token, b"aad") == "legacy"  # rotated key still reads old tokens


def test_secret_values_lists_all_secrets(make_settings) -> None:
    old = "Hx4dHBsaGRgXFhUUExIREA8ODQwLCgkIBwYFBAMCAQA="
    s = make_settings(encryption_key_previous=f"{old}, {KEY}")
    values = s.secret_values()
    assert s.supabase_service_role_key.get_secret_value() in values
    assert s.encryption_key.get_secret_value() in values
    assert old in values and KEY in values
