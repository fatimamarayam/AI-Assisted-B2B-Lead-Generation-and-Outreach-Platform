"""TenantRepository: every query is filtered by workspace_id automatically (SDD 4.1)."""
from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

T = TypeVar("T")


class TenantRepository(Generic[T]):
    model: type[T]

    def __init__(self, db: Session, workspace_id: str):
        self.db = db
        self.workspace_id = workspace_id

    def _q(self):
        return select(self.model).where(self.model.workspace_id == self.workspace_id)

    def get(self, obj_id: str) -> T | None:
        return self.db.scalar(self._q().where(self.model.id == obj_id))

    def list(self, offset: int = 0, limit: int = 50) -> list[T]:
        return list(self.db.scalars(self._q().offset(offset).limit(limit)))

    def add(self, obj: T) -> T:
        obj.workspace_id = self.workspace_id
        self.db.add(obj)
        self.db.commit()
        self.db.refresh(obj)
        return obj

    def delete(self, obj: T) -> None:
        self.db.delete(obj)
        self.db.commit()
