"""Reading encrypted credentials (API keys, OAuth tokens) and tracking their health."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID

from pydantic import SecretStr

from ..crypto import Cipher, connection_aad
from ..errors import CryptoError
from ..models import ConnectionKind, ConnectionSecret
from ..supabase_rest import SupabaseRest, eq, is_null

log = logging.getLogger(__name__)

_COLUMNS = "id,user_id,account_id,kind,label,priority,secret_ciphertext,metadata,status"


class ConnectionRepository:
    def __init__(self, db: SupabaseRest, cipher: Cipher) -> None:
        self._db = db
        self._cipher = cipher

    def list_secrets(
        self,
        user_id: UUID,
        kind: ConnectionKind,
        *,
        account_id: UUID | None = None,
        only_connected: bool = True,
    ) -> list[ConnectionSecret]:
        """All matching credentials, best first (priority desc, oldest first).

        Account-wide kinds (apify, openrouter, nvidia, telegram) use account_id=None.
        Credentials that cannot be decrypted are marked 'error' and skipped, so one bad
        row never stops the worker.
        """
        filters = {
            "user_id": eq(user_id),
            "kind": eq(kind),
            "account_id": is_null() if account_id is None else eq(account_id),
        }
        if only_connected:
            filters["status"] = eq("connected")
        rows = self._db.select(
            "connections", columns=_COLUMNS, filters=filters, order="priority.desc,created_at.asc"
        )
        secrets: list[ConnectionSecret] = []
        for row in rows:
            if row.get("kind") != kind:  # defence in depth against filter mistakes
                continue
            try:
                plaintext = self._cipher.decrypt(
                    row["secret_ciphertext"], connection_aad(row["id"])
                )
            except CryptoError as exc:
                log.warning("connection %s (%s) could not be decrypted: %s", row["id"], kind, exc)
                self.mark_status(
                    UUID(row["id"]), "error", f"cannot decrypt stored credential: {exc}"
                )
                continue
            secrets.append(
                ConnectionSecret(
                    id=UUID(row["id"]),
                    kind=row["kind"],
                    label=row["label"],
                    account_id=UUID(row["account_id"]) if row.get("account_id") else None,
                    metadata=row.get("metadata") or {},
                    value=SecretStr(plaintext),
                )
            )
        return secrets

    def first_secret(
        self, user_id: UUID, kind: ConnectionKind, *, account_id: UUID | None = None
    ) -> ConnectionSecret | None:
        found = self.list_secrets(user_id, kind, account_id=account_id)
        return found[0] if found else None

    def mark_status(self, connection_id: UUID, status: str, message: str | None = None) -> None:
        self._db.update(
            "connections",
            {
                "status": status,
                "status_message": message,
                "last_checked_at": datetime.now(UTC).isoformat(),
            },
            filters={"id": eq(connection_id)},
        )
