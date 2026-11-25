from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.db import init_db
from app.routes import auth, clients, accounts, content, jobs, memberships, ai

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env == "development":
        await init_db()
    yield

app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[settings.web_origin], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth.router, prefix="/api/v1")
app.include_router(clients.router, prefix="/api/v1")
app.include_router(accounts.router, prefix="/api/v1")
app.include_router(content.router, prefix="/api/v1")
app.include_router(jobs.router, prefix="/api/v1")
app.include_router(memberships.router, prefix="/api/v1")
app.include_router(ai.router, prefix="/api/v1")

@app.get("/health")
async def health():
    return {"status": "ok", "service": settings.app_name, "environment": settings.app_env}
