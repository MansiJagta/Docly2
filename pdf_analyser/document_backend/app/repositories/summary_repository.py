# app/repositories/summary_repository.py
#
# Repository for Summary data access.
# Encapsulates persona summary caching by (profile_id, document_id, persona).

from typing import Optional
from sqlalchemy.orm import Session
from app.models.summary_model import Summary
from app.repositories.base_repository import BaseRepository


class SummaryRepository(BaseRepository[Summary]):
    def __init__(self):
        super().__init__(Summary)

    def get_cached_summary(self, db: Session, profile_id: int, document_id: int, persona: str) -> Optional[Summary]:
        """Fetch cached persona summary for (profile_id, document_id, persona)."""
        target_persona = (persona or "executive").lower()
        return (
            db.query(Summary)
            .filter(
                Summary.profile_id == profile_id,
                Summary.document_id == document_id,
                Summary.persona == target_persona,
            )
            .first()
        )

    def save_persona_summary(self, db: Session, profile_id: int, document_id: int, persona: str, content: str) -> Summary:
        """Create or update cached persona summary record."""
        target_persona = (persona or "executive").lower()
        summary = self.get_cached_summary(db, profile_id, document_id, target_persona)
        if summary:
            summary.content = content
        else:
            summary = Summary(
                profile_id=profile_id,
                document_id=document_id,
                persona=target_persona,
                content=content,
            )
            db.add(summary)

        db.commit()
        db.refresh(summary)
        return summary


summary_repository = SummaryRepository()
