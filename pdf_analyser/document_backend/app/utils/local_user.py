# app/utils/local_user.py
#
# Backward-compatibility shim.
#
# Legacy code calls get_or_create_local_user(db) — this thin wrapper
# delegates to LocalProfileService so the upload route and any other
# callers continue to work without modification.
#
# Business logic should prefer importing local_profile_service directly.

from sqlalchemy.orm import Session
from app.services.local_profile_service import local_profile_service


def get_or_create_local_user(db: Session):
    """
    Returns the active LocalProfile.

    This is a backward-compatible shim for legacy callers.
    New code should call local_profile_service.get_current_profile(db) directly.
    """
    return local_profile_service.get_current_profile(db)