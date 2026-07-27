# app/services/local_profile_service.py
#
# LocalProfileService — the single source of truth for all profile operations.
#
# Design Principles:
#   - NO other module queries the local_profiles table directly.
#   - Every module that needs the current profile MUST call this service.
#   - Version 1 enforces exactly ONE profile; the business logic never
#     assumes this — it always asks the service for the active profile.
#   - Future versions can support multiple profiles by changing ONLY this
#     service without touching any business logic, database schema, or routes.
#
# This is NOT authentication. There is no login, username, email, or password.

import uuid
import platform
import logging
from typing import Optional

from sqlalchemy.orm import Session

from app.models.profile_model import LocalProfile
from app.repositories.profile_repository import profile_repository

logger = logging.getLogger(__name__)


class LocalProfileService:
    """
    Manages the lifecycle of Local Profiles.

    Version 1 Invariant: Exactly one LocalProfile exists on the device.
    The service auto-creates it on first launch and caches the ID in memory
    so subsequent calls are zero-cost DB round-trips.
    """

    # ------------------------------------------------------------------ #
    # Internal cache — avoids a DB query on every request.               #
    # Set during initialize_profile() which is called once at startup.   #
    # ------------------------------------------------------------------ #
    _cached_profile_id: Optional[int] = None
    _cached_profile: Optional[LocalProfile] = None

    # ------------------------------------------------------------------ #
    # Public API                                                          #
    # ------------------------------------------------------------------ #

    def initialize_profile(self, db: Session) -> LocalProfile:
        """
        Called ONCE during application startup (FastAPI lifespan).

        Checks whether a LocalProfile exists:
          - If YES  → load and cache it.
          - If NO   → auto-create one and cache it.

        The user is never asked for any input.
        """
        profile = profile_repository.get_first_profile(db)

        if profile is None:
            logger.info("🆕 No Local Profile found — creating the first profile automatically.")
            profile = self.create_profile(db)
        else:
            logger.info(
                f"✅ Local Profile loaded — UUID: {profile.profile_uuid} "
                f"| Created: {profile.created_at}"
            )

        # Cache for zero-latency access on subsequent requests
        LocalProfileService._cached_profile_id = profile.id
        LocalProfileService._cached_profile    = profile

        return profile

    def create_profile(self, db: Session) -> LocalProfile:
        """
        Creates a brand-new LocalProfile with a fresh UUID.

        Generates:
          - UUID (universally unique identifier)
          - Creation timestamp (handled by the DB server_default)
          - Application version
          - Device name (hostname — informational only, never used for auth)

        No user interaction is required or performed.
        """
        new_profile = LocalProfile(
            profile_uuid=str(uuid.uuid4()),
            app_version=self._get_app_version(),
            device_name=self._get_device_name(),
            display_name=None,  # V1: no display name needed
        )
        new_profile = profile_repository.add(db, new_profile)

        # Ensure default ProfileSettings exist for the new profile
        try:
            profile_repository.create_settings(db, new_profile.id)
        except Exception as exc:
            db.rollback()
            logger.warning(f"Failed to create default settings for profile {new_profile.id}: {exc}")

        logger.info(
            f"✅ Local Profile created — UUID: {new_profile.profile_uuid} "
            f"| Device: {new_profile.device_name} "
            f"| App Version: {new_profile.app_version}"
        )
        return new_profile

    def get_current_profile(self, db: Session) -> LocalProfile:
        """
        Returns the active LocalProfile.

        Uses the in-memory cache if available (set during startup).
        Falls back to a DB query if the cache is cold (e.g. in tests).

        Business logic must NEVER query local_profiles directly —
        always call this method.
        """
        if LocalProfileService._cached_profile is not None:
            return LocalProfileService._cached_profile

        # Cold-path: cache miss (e.g. first call before initialize_profile)
        profile = profile_repository.get_first_profile(db)
        if profile is None:
            logger.warning(
                "⚠️  get_current_profile() called before initialize_profile(). "
                "Auto-creating profile."
            )
            profile = self.create_profile(db)

        LocalProfileService._cached_profile_id = profile.id
        LocalProfileService._cached_profile    = profile
        return profile

    def get_current_profile_id(self, db: Session) -> int:
        """
        Returns the integer PK of the active LocalProfile.

        This is the most frequently called method — used by every route
        that needs to stamp a profile_id onto a DB record.

        Uses in-memory cache; falls back to get_current_profile() if cold.
        """
        if LocalProfileService._cached_profile_id is not None:
            return LocalProfileService._cached_profile_id

        return self.get_current_profile(db).id

    def get_profile_settings(self, db: Session, profile_id: Optional[int] = None):
        """
        Returns the settings object associated with the specified profile_id (or current active profile).
        If settings do not exist, creates default settings automatically.
        """
        target_pid = profile_id or self.get_current_profile_id(db)

        settings = profile_repository.get_settings(db, target_pid)
        if settings is None:
            settings = profile_repository.create_settings(db, target_pid)

        return settings

    def update_profile_settings(self, db: Session, theme: Optional[str] = None, default_persona: Optional[str] = None, ai_model: Optional[str] = None, custom_settings: Optional[str] = None, profile_id: Optional[int] = None):
        """
        Updates the settings object for the target profile.
        """
        settings = self.get_profile_settings(db, profile_id)
        if theme is not None:
            settings.theme = theme
        if default_persona is not None:
            settings.default_persona = default_persona
        if ai_model is not None:
            settings.ai_model = ai_model
        if custom_settings is not None:
            settings.custom_settings = custom_settings

        db.commit()
        db.refresh(settings)
        return settings

    def backfill_legacy_rows(self, db: Session, profile: "LocalProfile") -> None:
        """
        Assigns profile_id to existing rows that pre-date this schema version.

        For databases created before profile ownership was introduced,
        document / summary / qa rows will have profile_id = NULL.
        This method assigns them all to the first (and only) Local Profile so
        that existing users never lose access to their data.

        Safe to call on every startup — the WHERE profile_id IS NULL clause
        makes this a no-op when all rows are already assigned.
        """
        from sqlalchemy import text

        tables = ["document", "summary", "qa"]
        for table in tables:
            try:
                result = db.execute(
                    text(
                        f"UPDATE {table} "
                        f"SET profile_id = :pid "
                        f"WHERE profile_id IS NULL"
                    ),
                    {"pid": profile.id},
                )
                db.commit()
                if result.rowcount:
                    logger.info(
                        "  Backfilled %d legacy row(s) in '%s' -> profile_id=%d",
                        result.rowcount,
                        table,
                        profile.id,
                    )
            except Exception as exc:
                # Table may not yet have the column on a very old DB —
                # the column migration in db_init runs first, so this is
                # only a safety net for edge cases.
                logger.debug("Backfill skipped for '%s': %s", table, exc)
                db.rollback()

    # ------------------------------------------------------------------ #
    # Private helpers                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _get_app_version() -> str:
        """
        Reads the application version.
        Defaults to "1.0.0" if not configured via environment variable.
        """
        import os
        return os.getenv("APP_VERSION", "1.0.0")

    @staticmethod
    def _get_device_name() -> Optional[str]:
        """
        Returns the OS hostname as an informational device identifier.
        This is NEVER used for authentication — it is purely cosmetic.
        """
        try:
            return platform.node() or None
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Module-level singleton
#
# Import this instance everywhere:
#   from app.services.local_profile_service import local_profile_service
#
# Business logic must never instantiate LocalProfileService directly.
# ---------------------------------------------------------------------------
local_profile_service = LocalProfileService()
