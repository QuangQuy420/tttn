"""Persistence for `ModelSetting` rows (the face-shape model chosen on the admin page) —
interface + SQLAlchemy async implementation."""
import uuid
from typing import Protocol

from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ModelSetting
from app.db.session import get_db_session, get_sessionmaker

ACTIVE_MODEL_VERSION_KEY = "active_model_version"


class IModelSettingsRepository(Protocol):
    async def get_active_model_version(self) -> ModelSetting | None:
        """Return the `active_model_version` row, or `None` if it was never set."""

    async def set_active_model_version(
        self, version: str, updated_by: uuid.UUID
    ) -> ModelSetting:
        """Insert or update the `active_model_version` row and return it."""


class SqlAlchemyModelSettingsRepository:
    """`IModelSettingsRepository` implementation backed by an injected `AsyncSession`."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_active_model_version(self) -> ModelSetting | None:
        result = await self._session.execute(
            select(ModelSetting).where(ModelSetting.key == ACTIVE_MODEL_VERSION_KEY)
        )
        return result.scalar_one_or_none()

    async def set_active_model_version(
        self, version: str, updated_by: uuid.UUID
    ) -> ModelSetting:
        statement = (
            insert(ModelSetting)
            .values(key=ACTIVE_MODEL_VERSION_KEY, value=version, updated_by=updated_by)
            .on_conflict_do_update(
                index_elements=[ModelSetting.key],
                set_={"value": version, "updated_by": updated_by, "updated_at": func.now()},
            )
            .returning(ModelSetting)
            .execution_options(populate_existing=True)
        )
        result = await self._session.execute(statement)
        row = result.scalar_one()
        await self._session.commit()
        return row


async def read_active_model_version() -> str | None:
    """Stored version outside a request (service startup) — opens and closes its own session."""
    async with get_sessionmaker()() as session:
        row = await SqlAlchemyModelSettingsRepository(session).get_active_model_version()
        return row.value if row is not None else None


def get_model_settings_repository(
    session: AsyncSession = Depends(get_db_session),
) -> SqlAlchemyModelSettingsRepository:
    """FastAPI `Depends` provider — one repository per request, bound to that request's session."""
    return SqlAlchemyModelSettingsRepository(session)
