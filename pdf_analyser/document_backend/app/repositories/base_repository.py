# app/repositories/base_repository.py
#
# Clean Architecture — Repository Pattern Base Layer
# Provides standard CRUD operations and session lifecycle encapsulation.

from typing import Generic, TypeVar, Type, Optional, List
from sqlalchemy.orm import Session
from app.models.base import Base

T = TypeVar("T", bound=Base)


class BaseRepository(Generic[T]):
    """
    Abstract base repository for all database entities.
    Enforces Single Responsibility Principle (SRP) for data access.
    """

    def __init__(self, model: Type[T]):
        self.model = model

    def get_by_id(self, db: Session, entity_id: int) -> Optional[T]:
        """Fetch entity by primary key integer ID."""
        return db.query(self.model).filter(self.model.id == entity_id).first()

    def get_all(self, db: Session) -> List[T]:
        """Fetch all records for this entity."""
        return db.query(self.model).all()

    def add(self, db: Session, entity: T) -> T:
        """Add new entity to database session and commit."""
        db.add(entity)
        db.commit()
        db.refresh(entity)
        return entity

    def delete(self, db: Session, entity: T) -> None:
        """Delete entity from database session."""
        db.delete(entity)
        db.commit()
