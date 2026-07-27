# app/repositories/profile_repository.py
#
# Repository for LocalProfile and ProfileSettings data access.

from typing import Optional
from sqlalchemy.orm import Session
from app.models.profile_model import LocalProfile
from app.models.settings_model import ProfileSettings
from app.repositories.base_repository import BaseRepository


class ProfileRepository(BaseRepository[LocalProfile]):
    def __init__(self):
        super().__init__(LocalProfile)

    def get_first_profile(self, db: Session) -> Optional[LocalProfile]:
        """Returns the primary LocalProfile record."""
        return db.query(LocalProfile).first()

    def get_by_uuid(self, db: Session, profile_uuid: str) -> Optional[LocalProfile]:
        """Fetch profile by unique UUID string."""
        return db.query(LocalProfile).filter(LocalProfile.profile_uuid == profile_uuid).first()

    def count(self, db: Session) -> int:
        """Returns count of local profiles."""
        return db.query(LocalProfile).count()

    # --- Profile Settings Operations ---

    def get_settings(self, db: Session, profile_id: int) -> Optional[ProfileSettings]:
        """Fetch settings for target profile_id."""
        return db.query(ProfileSettings).filter(ProfileSettings.profile_id == profile_id).first()

    def create_settings(self, db: Session, profile_id: int, theme: str = "dark", default_persona: str = "executive", ai_model: str = "qwen2.5:1.5b") -> ProfileSettings:
        """Create default ProfileSettings record."""
        settings = ProfileSettings(
            profile_id=profile_id,
            theme=theme,
            default_persona=default_persona,
            ai_model=ai_model,
        )
        db.add(settings)
        db.commit()
        db.refresh(settings)
        return settings


profile_repository = ProfileRepository()
