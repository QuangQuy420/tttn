#!/bin/sh
# Creates chat_db when it is missing (an existing Postgres volume never re-runs
# infra/scripts/init-multiple-dbs.sh), runs the Alembic migrations, then starts the app.
set -e

python -m app.db.ensure_database
alembic upgrade head

exec "$@"
