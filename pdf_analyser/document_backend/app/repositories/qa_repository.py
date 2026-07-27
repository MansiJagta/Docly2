# app/repositories/qa_repository.py
#
# Repository for QA (Chat History) data access.
# Encapsulates chat history queries and Q&A persistence under profile_id.

from typing import List, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from app.models.qa_model import QA
from app.repositories.base_repository import BaseRepository


class QARepository(BaseRepository[QA]):
    def __init__(self):
        super().__init__(QA)

    def get_history(self, db: Session, profile_id: int, document_id: int) -> List[QA]:
        """Fetch chat history records for target profile and document."""
        return (
            db.query(QA)
            .filter(QA.profile_id == profile_id, QA.document_id == document_id)
            .order_by(QA.asked_at.asc())
            .all()
        )

    def save_qa(self, db: Session, profile_id: int, document_id: int, question: str, answer: str, persona: str = "executive") -> QA:
        """Persist a new Q&A record with profile ownership."""
        qa = QA(
            profile_id=profile_id,
            document_id=document_id,
            persona=(persona or "executive").lower(),
            question=question,
            answer=answer,
            asked_at=datetime.utcnow(),
        )
        db.add(qa)
        db.commit()
        db.refresh(qa)
        return qa


qa_repository = QARepository()
