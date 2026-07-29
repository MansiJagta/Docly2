# app/db_init.py
#
# Database initialisation and safe column migrations.
#
# Called once inside the FastAPI lifespan (main.py), AFTER table creation
# and BEFORE LocalProfileService.initialize_profile().
#
# Migration strategy:
#   • Base.metadata.create_all() creates any missing tables (including
#     local_profiles if it did not exist before).
#   • _apply_column_migrations() uses ALTER TABLE … ADD COLUMN which SQLite
#     silently ignores if the column already exists (we catch the exception).
#   • backfill_profile_ids() is called by LocalProfileService after the
#     first profile is created, so NULL profile_id rows get assigned.

from sqlalchemy import text
from app.db.session import engine   # same engine used by every API route
from app.models.base import Base

# Import ALL models so SQLAlchemy registers their tables before create_all().
from app.models.profile_model import LocalProfile   # ← correct class name
from app.models.document_model import Document
from app.models.summary_model import Summary
from app.models.qa_model import QA
from app.models.embedding_model import Embedding
from app.models.settings_model import ProfileSettings


# ---------------------------------------------------------------------------
# Column migrations
#
# Each entry is (table_name, column_name, column_definition).
# ALTER TABLE … ADD COLUMN is safe to retry — we catch the error when the
# column already exists so the migration is idempotent.
# ---------------------------------------------------------------------------
_COLUMN_MIGRATIONS = [
    # Legacy columns that pre-date this schema version
    ("document", "workspace_id",    "VARCHAR"),
    ("document", "content_summary", "TEXT"),
    ("document", "error_message",   "TEXT"),

    # Local Profile ownership columns
    # nullable=True for backward compat — existing rows get backfilled later
    ("document", "profile_id", "INTEGER REFERENCES local_profiles(id)"),
    ("summary",  "profile_id", "INTEGER REFERENCES local_profiles(id)"),
    ("summary",  "persona",    "VARCHAR DEFAULT 'executive'"),
    ("qa",       "profile_id", "INTEGER REFERENCES local_profiles(id)"),
    ("qa",       "persona",    "VARCHAR DEFAULT 'executive'"),
]


def _apply_column_migrations() -> None:
    """Add columns that may be missing in databases created before this schema."""
    with engine.connect() as conn:
        for table, column, col_def in _COLUMN_MIGRATIONS:
            try:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {col_def}"))
                conn.commit()
                print(f"  ✅ Migration applied: {table}.{column}")
            except Exception:
                # Column already exists — safe to ignore.
                pass


def init_db() -> None:
    """
    Full database initialisation.

    Step 1: create_all() — creates any missing tables.
    Step 2: column migrations — adds missing columns to existing tables.

    After this returns, LocalProfileService.initialize_profile() must be
    called to ensure at least one LocalProfile row exists and to backfill
    profile_id for any legacy rows.
    """
    print("  [DB] Creating database tables (if not exist)...")
    Base.metadata.create_all(bind=engine)
    print("  [DB] Applying column migrations...")
    _apply_column_migrations()
    
    # Safely apply composite unique index on summary (document_id, persona)
    print("  [DB] Enforcing unique index on summary(document_id, persona)...")
    with engine.connect() as conn:
        try:
            conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ux_summary_document_persona ON summary (document_id, persona)"))
            conn.commit()
            print("  ✅ Composite unique index enforced.")
        except Exception as exc:
            print(f"  ⚠️ Failed to enforce unique index: {exc}")

    print("  [DB] Database ready.")
