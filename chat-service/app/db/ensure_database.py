"""`python -m app.db.ensure_database` — creates the database of `DATABASE_URL` when missing.

Run by entrypoint.sh before the migrations. infra/scripts/init-multiple-dbs.sh only runs on the
first boot of an empty Postgres volume, so a developer who already has one would otherwise have
to create `chat_db` by hand.
"""
import asyncio

import asyncpg
from sqlalchemy.engine import make_url

from app.core.config import get_settings


async def ensure_database(database_url: str) -> bool:
    """True when the database was created, False when it was already there."""
    url = make_url(database_url)
    connection = await asyncpg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        if await connection.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database):
            return False
        quoted = '"' + (url.database or "").replace('"', '""') + '"'
        try:
            await connection.execute(f"CREATE DATABASE {quoted}")
        except asyncpg.DuplicateDatabaseError:
            return False
        return True
    finally:
        await connection.close()


if __name__ == "__main__":
    created = asyncio.run(ensure_database(get_settings().DATABASE_URL))
    print("chat database created" if created else "chat database already exists")
