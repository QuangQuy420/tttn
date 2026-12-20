"""Erases chat text and preferences that are too old, at start-up and then every few hours."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone

from app.core.config import Settings
from app.repositories.chat_repository import IChatRepository

logger = logging.getLogger(__name__)

INTERVAL_SECONDS = 6 * 60 * 60


async def erase_old_data(settings: Settings, repository: IChatRepository) -> int:
    age = timedelta(days=settings.CHAT_RETENTION_DAYS)
    return await repository.erase_old(datetime.now(timezone.utc) - age)


async def run_forever(settings: Settings, repository: IChatRepository) -> None:
    while True:
        try:
            deleted = await erase_old_data(settings, repository)
            logger.info("Chat retention: erased %d old questions", deleted)
        except Exception:
            # A database that is down must not stop the next run.
            logger.exception("Chat retention failed")
        await asyncio.sleep(INTERVAL_SECONDS)
