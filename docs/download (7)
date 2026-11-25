"""HTTP surface of the worker: liveness/readiness only (Phase 2 adds the scheduler)."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse

from . import REQUIRED_SCHEMA_VERSION, __version__
from .config import Settings
from .errors import ReelflowError
from .supabase_rest import SupabaseRest, eq


def check_schema(db: SupabaseRest) -> int:
    """Return the database schema version, raising ReelflowError when unusable."""
    rows = db.select("app_meta", columns="value", filters={"key": eq("schema_version")}, limit=1)
    if not rows:
        raise ReelflowError("schema_version not found - run the migrations in supabase/migrations")
    try:
        return int(rows[0]["value"])
    except (KeyError, ValueError) as exc:
        raise ReelflowError("schema_version is not a number") from exc


def create_app(settings: Settings, db: SupabaseRest | None = None) -> FastAPI:
    client = db or SupabaseRest(
        settings.supabase_url,
        settings.supabase_service_role_key.get_secret_value(),
        timeout=settings.request_timeout_seconds,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> Any:
        yield
        if db is None:
            client.close()

    app = FastAPI(
        title="ReelFlow worker",
        version=__version__,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
    )

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    @app.get("/readyz")
    def readyz() -> JSONResponse:
        try:
            version = check_schema(client)
        except ReelflowError as exc:
            return JSONResponse({"status": "unavailable", "reason": str(exc)}, status_code=503)
        if version < REQUIRED_SCHEMA_VERSION:
            return JSONResponse(
                {
                    "status": "unavailable",
                    "reason": (
                        f"database schema v{version} is older than "
                        f"required v{REQUIRED_SCHEMA_VERSION}"
                    ),
                },
                status_code=503,
            )
        return JSONResponse({"status": "ready", "schema_version": version})

    return app
