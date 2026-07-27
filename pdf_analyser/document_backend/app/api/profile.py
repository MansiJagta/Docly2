# app/api/profile.py
#
# Profile & Settings API Routes
#
# Provides read access to the active Local Profile metadata and settings.
# There is NO authentication, login, registration, or password handling here.
# Access is governed entirely by local_profile_service.

from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.local_profile_service import local_profile_service

router = APIRouter(prefix="/profile", tags=["Local Profile"])


class SettingsUpdateRequest(BaseModel):
    theme: Optional[str] = None
    default_persona: Optional[str] = None
    ai_model: Optional[str] = None
    custom_settings: Optional[str] = None


@router.get("/me")
def get_current_profile_info(db: Session = Depends(get_db)):
    """
    Returns metadata for the active Local Profile.
    """
    profile = local_profile_service.get_current_profile(db)
    return {
        "id": profile.id,
        "profile_uuid": profile.profile_uuid,
        "display_name": profile.display_name,
        "device_name": profile.device_name,
        "app_version": profile.app_version,
        "created_at": str(profile.created_at),
    }


@router.get("/settings")
def get_current_profile_settings(db: Session = Depends(get_db)):
    """
    Returns application settings for the active Local Profile.
    """
    settings = local_profile_service.get_profile_settings(db)
    return {
        "id": settings.id,
        "profile_id": settings.profile_id,
        "theme": settings.theme,
        "default_persona": settings.default_persona,
        "ai_model": settings.ai_model,
        "custom_settings": settings.custom_settings,
        "updated_at": str(settings.updated_at),
    }


@router.put("/settings")
def update_current_profile_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db)
):
    """
    Updates application settings for the active Local Profile.
    """
    settings = local_profile_service.update_profile_settings(
        db,
        theme=payload.theme,
        default_persona=payload.default_persona,
        ai_model=payload.ai_model,
        custom_settings=payload.custom_settings,
    )
    return {
        "message": "Settings updated successfully",
        "settings": {
            "id": settings.id,
            "profile_id": settings.profile_id,
            "theme": settings.theme,
            "default_persona": settings.default_persona,
            "ai_model": settings.ai_model,
            "custom_settings": settings.custom_settings,
        }
    }
