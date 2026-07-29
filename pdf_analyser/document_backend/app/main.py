# app/main.py
#
# Application entry point — FastAPI + Lifespan
#
# Startup sequence (order matters):
#   1. start_ollama_engine()                    — ensure the AI engine is running
#   2. init_db()                                — create / migrate SQLite tables
#   3. LocalProfileService.initialize_profile() — auto-create or load the profile
#   4. warm up LangGraph app                    — wire the workflow graph
#
# No authentication, login, or user interaction occurs at any point.

import os
import sys

# ---------------------------------------------------------------------------
# Windows cp1252 terminals cannot encode emoji characters (🚀 ✅ 👤 etc.)
# which are used throughout the codebase in print() and logger calls.
# Reconfiguring stdout/stderr to UTF-8 here — once, at application entry —
# prevents UnicodeEncodeError from crashing the server at startup or during
# background processing.  This is a no-op on Linux/macOS which are already
# UTF-8 by default.
# ---------------------------------------------------------------------------
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from app.api import documents
from app.api import profile as profile_api
from app.db_init import init_db
from app.db.session import engine, SessionLocal
from app.models.base import Base

# Register all ORM models so Base.metadata knows about every table
import app.models.document_model       # noqa: F401
import app.models.qa_model             # noqa: F401
import app.models.summary_model        # noqa: F401
import app.models.embedding_model      # noqa: F401
import app.models.profile_model        # noqa: F401  (LocalProfile)
import app.models.settings_model       # noqa: F401  (ProfileSettings)

from app.core.engine_manager import start_ollama_engine
from app.ai.manager import app as langgraph_app
from app.services.local_profile_service import local_profile_service

# Create tables eagerly (also called inside init_db; this is a safety belt
# for any import-time table references before lifespan runs).
Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ------------------------------------------------------------------ #
    # STARTUP                                                             #
    # ------------------------------------------------------------------ #
    print("\n" + "=" * 50)
    print("🚀 OFFLINE PDF ANALYSER — STARTING UP")
    print("=" * 50)

    # 1. Ensure the Ollama AI engine is running (or start it silently)
    start_ollama_engine()

    # 2. Initialise SQLite — create tables + run idempotent migrations
    init_db()

    # 2b. Vector store migration — ensure document_id column exists in document_chunks.
    #     Idempotent: safe to call every startup; does nothing if column already exists.
    from app.ai.embeddings import migrate_add_document_id
    migrate_add_document_id()

    # 3. Initialise the Local Profile
    #    - Checks local_profiles table
    #    - If empty  → auto-creates ONE profile (UUID + timestamp + app version)
    #    - If exists → loads and caches the existing profile
    #    No user interaction is ever required.
    db = SessionLocal()
    try:
        profile = local_profile_service.initialize_profile(db)
        # Backfill profile_id for any legacy rows that pre-date this schema version.
        # This is a safe no-op if all rows already have profile_id set.
        local_profile_service.backfill_legacy_rows(db, profile)
        print(
            f"👤 Local Profile ready — UUID: {profile.profile_uuid} "
            f"| ID: {profile.id}"
        )
    finally:
        db.close()

    # 4. Eager import of LangGraph app to wire the workflow graph at startup
    _ = langgraph_app

    print("✅ Backend is ready. Access Swagger at http://127.0.0.1:8000/docs\n")
    yield

    # ------------------------------------------------------------------ #
    # SHUTDOWN                                                            #
    # ------------------------------------------------------------------ #
    print("\n--- 🛑 BACKEND SHUTTING DOWN ---")


# ---------------------------------------------------------------------------
# FastAPI Application
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Offline AI PDF Analyser",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# OpenAPI schema patch — fixes binary upload fields in Swagger UI
# ---------------------------------------------------------------------------
def _patch_binary_schema(node):
    if isinstance(node, dict):
        if node.get("type") == "string" and "contentMediaType" in node:
            node.pop("contentMediaType", None)
            node["format"] = "binary"
        for value in node.values():
            _patch_binary_schema(value)
    elif isinstance(node, list):
        for item in node:
            _patch_binary_schema(item)


def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        routes=app.routes,
        description=app.description,
    )
    openapi_schema["openapi"] = "3.0.3"
    _patch_binary_schema(openapi_schema)
    app.openapi_schema = openapi_schema
    return app.openapi_schema


app.openapi = custom_openapi

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
app.include_router(documents.router)
app.include_router(profile_api.router)


@app.get("/")
def health_check():
    return {"status": "ok", "engine": "running"}