"""`model_settings` table access — interface + SQLAlchemy async implementation.

Holds the admin-chosen preference model (`ACTIVE_MODEL_VERSION_KEY`). The repository never
commits; `model_settings_repository_scope` is its own unit of work (used by the app lifespan
and by `activate`, outside any request session).
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Protocol
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ModelSetting
from app.db.session import get_sessionmaker

ACTIVE_MODEL_VERSION_KEY = "active_model_version"


class IModelSettingsRepository(Protocol):
    async def get(self, key: str) -> ModelSetting | None:
        """The row of `key`, or None when it was never set."""

    async def upsert(self, key: str, value: str, updated_by: UUID | None) -> None:
        """Insert or overwrite `key` (sets `updated_at` to now)."""


class SqlAlchemyModelSettingsRepository:
    """`AsyncSession`-backed `IModelSettingsRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, key: str) -> ModelSetting | None:
        return await self._session.scalar(select(ModelSetting).where(ModelSetting.key == key))

    async def upsert(self, key: str, value: str, updated_by: UUID | None) -> None:
        statement = insert(ModelSetting).values(key=key, value=value, updated_by=updated_by)
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[ModelSetting.key],
                set_={"value": value, "updated_by": updated_by, "updated_at": func.now()},
            )
        )


@asynccontextmanager
async def model_settings_repository_scope() -> AsyncIterator[IModelSettingsRepository]:
    """One session per use, committed on success and rolled back (by the session context) if
    the body raises."""
    async with get_sessionmaker()() as session:
        yield SqlAlchemyModelSettingsRepository(session)
        await session.commit()
