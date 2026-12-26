"""Repository interfaces for Muse data access.

Keeps Muse business logic decoupled from SQLAlchemy/PostgreSQL so tests can
swap fakes and future Vistaro platform migrations stay contained.
"""
from __future__ import annotations

from typing import Protocol

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.core_engine import ContentItem
from app.models.muse_foundation import DomainEvent, MuseJob, SocialConnection


class ContentRepository(Protocol):
    def get_by_id(self, workspace_id: str, item_id: str) -> ContentItem | None: ...
    def list_by_workspace(self, workspace_id: str, *, limit: int = 100) -> list[ContentItem]: ...
    def get_by_approval_id(self, workspace_id: str, approval_id: str) -> ContentItem | None: ...


class JobRepository(Protocol):
    def get_by_id(self, workspace_id: str, job_id: str) -> MuseJob | None: ...
    def list_recent(self, workspace_id: str, *, limit: int = 50) -> list[MuseJob]: ...


class EventRepository(Protocol):
    def list_recent(self, workspace_id: str, *, limit: int = 50) -> list[DomainEvent]: ...


class SocialConnectionRepository(Protocol):
    def list_by_workspace(self, workspace_id: str) -> list[SocialConnection]: ...


class SqlAlchemyContentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: str, item_id: str) -> ContentItem | None:
        return (
            self.db.query(ContentItem)
            .filter(ContentItem.workspace_id == workspace_id, ContentItem.id == item_id)
            .first()
        )

    def list_by_workspace(self, workspace_id: str, *, limit: int = 100) -> list[ContentItem]:
        return (
            self.db.query(ContentItem)
            .filter(ContentItem.workspace_id == workspace_id)
            .order_by(desc(ContentItem.updated_at))
            .limit(limit)
            .all()
        )

    def get_by_approval_id(self, workspace_id: str, approval_id: str) -> ContentItem | None:
        return (
            self.db.query(ContentItem)
            .filter(ContentItem.workspace_id == workspace_id, ContentItem.approval_id == approval_id)
            .first()
        )


class SqlAlchemyJobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: str, job_id: str) -> MuseJob | None:
        return (
            self.db.query(MuseJob)
            .filter(MuseJob.workspace_id == workspace_id, MuseJob.id == job_id)
            .first()
        )

    def list_recent(self, workspace_id: str, *, limit: int = 50) -> list[MuseJob]:
        return (
            self.db.query(MuseJob)
            .filter(MuseJob.workspace_id == workspace_id)
            .order_by(desc(MuseJob.created_at))
            .limit(limit)
            .all()
        )


class SqlAlchemyEventRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_recent(self, workspace_id: str, *, limit: int = 50) -> list[DomainEvent]:
        return (
            self.db.query(DomainEvent)
            .filter(DomainEvent.workspace_id == workspace_id)
            .order_by(desc(DomainEvent.created_at))
            .limit(limit)
            .all()
        )


class SqlAlchemySocialConnectionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_by_workspace(self, workspace_id: str) -> list[SocialConnection]:
        return (
            self.db.query(SocialConnection)
            .filter(SocialConnection.workspace_id == workspace_id)
            .order_by(desc(SocialConnection.updated_at))
            .all()
        )
