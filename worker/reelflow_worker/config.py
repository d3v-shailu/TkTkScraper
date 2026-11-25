"""Environment configuration, validated at startup with readable errors."""

from __future__ import annotations

import socket
from functools import cached_property
from typing import Literal

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .crypto import Cipher, parse_key
from .errors import ConfigError, CryptoError


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    supabase_url: str
    supabase_service_role_key: SecretStr
    encryption_key: SecretStr
    # Comma-separated old keys, kept only so existing ciphertexts stay readable after rotation.
    encryption_key_previous: SecretStr | None = None

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    health_host: str = "0.0.0.0"  # noqa: S104 - container-internal health endpoint
    health_port: int = 8080
    worker_id: str = ""
    request_timeout_seconds: float = 30.0

    @field_validator("supabase_url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        url = value.strip().rstrip("/")
        if url.endswith("/rest/v1"):
            url = url[: -len("/rest/v1")]
        if not url.startswith(("http://", "https://")) or len(url) < 10:
            raise ValueError("must be a full URL such as https://abcdxyz.supabase.co")
        return url

    @field_validator("supabase_service_role_key")
    @classmethod
    def _check_service_key(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value().strip()) < 20:
            raise ValueError(
                "looks too short; use the service_role key from Supabase > API settings"
            )
        return SecretStr(value.get_secret_value().strip())

    @field_validator("encryption_key")
    @classmethod
    def _check_key(cls, value: SecretStr) -> SecretStr:
        try:
            parse_key(value.get_secret_value())
        except CryptoError as exc:
            raise ValueError(str(exc)) from exc
        return value

    @field_validator("encryption_key_previous")
    @classmethod
    def _check_previous(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None or not value.get_secret_value().strip():
            return None
        try:
            for part in value.get_secret_value().split(","):
                parse_key(part)
        except CryptoError as exc:
            raise ValueError(str(exc)) from exc
        return value

    @field_validator("health_port")
    @classmethod
    def _check_port(cls, value: int) -> int:
        if not 1 <= value <= 65535:
            raise ValueError("must be between 1 and 65535")
        return value

    @field_validator("request_timeout_seconds")
    @classmethod
    def _check_timeout(cls, value: float) -> float:
        if not 1 <= value <= 300:
            raise ValueError("must be between 1 and 300 seconds")
        return value

    @cached_property
    def resolved_worker_id(self) -> str:
        return self.worker_id.strip() or socket.gethostname()

    def build_cipher(self) -> Cipher:
        previous: list[bytes] = []
        if self.encryption_key_previous is not None:
            previous = [
                parse_key(p) for p in self.encryption_key_previous.get_secret_value().split(",")
            ]
        return Cipher(parse_key(self.encryption_key.get_secret_value()), previous)

    def secret_values(self) -> list[str]:
        """Literal secrets, used by the log redaction filter."""
        values = [
            self.supabase_service_role_key.get_secret_value(),
            self.encryption_key.get_secret_value(),
        ]
        if self.encryption_key_previous is not None:
            values.extend(
                p.strip() for p in self.encryption_key_previous.get_secret_value().split(",")
            )
        return [v for v in values if v]


def load_settings(**overrides: object) -> Settings:
    """Load settings; raise ConfigError listing every problem in plain language."""
    try:
        return Settings(**overrides)  # type: ignore[arg-type]
    except ValidationError as exc:
        lines = []
        for err in exc.errors():
            name = ".".join(str(p) for p in err["loc"]).upper() or "settings"
            msg = (
                "is required but not set"
                if err["type"] == "missing"
                else err["msg"].removeprefix("Value error, ")
            )
            lines.append(f"  - {name}: {msg}")
        raise ConfigError("Invalid configuration:\n" + "\n".join(lines)) from None
