# app/repositories/__init__.py

from app.repositories.base_repository import BaseRepository
from app.repositories.profile_repository import profile_repository, ProfileRepository
from app.repositories.document_repository import document_repository, DocumentRepository
from app.repositories.summary_repository import summary_repository, SummaryRepository
from app.repositories.qa_repository import qa_repository, QARepository

__all__ = [
    "BaseRepository",
    "profile_repository",
    "ProfileRepository",
    "document_repository",
    "DocumentRepository",
    "summary_repository",
    "SummaryRepository",
    "qa_repository",
    "QARepository",
]
