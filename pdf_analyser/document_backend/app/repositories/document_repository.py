# app/repositories/document_repository.py
#
# Repository for Document data access. Encapsulates document queries,
# profile-scoped deduplication searches, and document updates.

from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import desc
from app.models.document_model import Document
from app.repositories.base_repository import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    def __init__(self):
        super().__init__(Document)

    def get_by_profile_and_id(self, db: Session, profile_id: int, doc_id: int) -> Optional[Document]:
        """Fetch document owned by profile_id with matching doc_id."""
        return db.query(Document).filter(Document.id == doc_id, Document.profile_id == profile_id).first()

    def get_by_profile_and_hash(self, db: Session, profile_id: int, file_hash: str) -> Optional[Document]:
        """Profile-scoped duplicate detection query."""
        return (
            db.query(Document)
            .filter(
                Document.profile_id == profile_id,
                Document.hash == file_hash,
            )
            .first()
        )

    def get_all_by_profile(self, db: Session, profile_id: int) -> List[Document]:
        """Fetch all documents belonging to a profile, ordered by upload time descending."""
        return (
            db.query(Document)
            .filter(Document.profile_id == profile_id)
            .order_by(desc(Document.upload_time))
            .all()
        )

    def count_unassigned(self, db: Session) -> int:
        """Count legacy records with NULL profile_id."""
        return db.query(Document).filter(Document.profile_id == None).count()


document_repository = DocumentRepository()
