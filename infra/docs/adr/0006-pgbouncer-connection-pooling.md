# ADR 0006: PgBouncer Connection Pooling (Session Mode) in Front of Postgres

## Status

Accepted

## Context

Six services keep their data in one Postgres server, one database each (database-per-service,
`infra/scripts/init-multiple-dbs.sh`). Before this decision every service opened its **own pool
straight to `postgres:5432`**:

| Service | Database | Driver / pool | Max connections |
|---|---|---|---|
| `user-service`, `order-service` | `auth_db`, `order_db` | JDBC + HikariCP (defaults) | 10 each |
| `product-service`, `payment-service` | `product_db`, `payment_db` | TypeORM + `pg` (defaults) | 10 each |
| `face-processing-service`, `recommendation-service` | `face_processing_db`, `recommendation_db` | SQLAlchemy async + asyncpg (5 + 10 overflow) | 15 each |

Each service also runs its migrations at startup on the same `DATABASE_URL` (Flyway, TypeORM
migrations from `entrypoint.sh`, Alembic from `entrypoint.sh`), which adds one short-lived
connection. Postgres runs with its default `max_connections` (100), and all six databases are
owned by the single superuser `POSTGRES_USER`.

There was no single place to see how many connections each database uses, and the project had no
hands-on example of a connection pooler — the usual piece in front of Postgres when the number of
app instances grows. Requirements: no logic change in any service, every session feature the
services use today keeps working, local `docker compose` only, CI unchanged.

## Decision

1. **Add a `pgbouncer` container between the six services and Postgres.** Image
   `edoburu/pgbouncer:v1.26.1-p0` (PgBouncer 1.26.1), pinned like the other infra images. It
   listens on `6432` (also published on the host for the admin console) and forwards to
   `postgres:5432`. The `postgres` service is unchanged and keeps `5432:5432` on the host, so
   admin and seed commands still connect directly.
2. **Session mode.** `pool_mode = session` (env `PGBOUNCER_POOL_MODE`, default `session`): a
   client keeps the same server connection until it disconnects, so prepared statements,
   `SET`, advisory locks and every other session feature behave exactly as with a direct
   connection.
3. **Wildcard routing, one pool per `(user, database)`.** `DB_NAME` is not set, so the image
   routes every database name to the same Postgres host; PgBouncer keeps one pool per
   `(user, database)` pair — today six pools, all for user `app` (`SHOW POOLS` also lists the
   virtual `pgbouncer` admin database).
4. **Sizing.** `default_pool_size = 20` (env `PGBOUNCER_DEFAULT_POOL_SIZE`) server connections per
   pool: above the per-database peak of 16 (15 from SQLAlchemy + 1 migration connection at
   startup). `max_client_conn = 200` (env `PGBOUNCER_MAX_CLIENT_CONN`). Worst case is about 70
   server connections in total, under Postgres' 100.
5. **Authentication: `auth_type = scram-sha-256`**, the same method Postgres 16 uses by default.
   The image builds `userlist.txt` from `POSTGRES_USER` / `POSTGRES_PASSWORD` passed as env (a
   plain-text entry, which PgBouncer accepts for SCRAM); no userlist file is committed.
   `admin_users` is `POSTGRES_USER`, which opens the `pgbouncer` admin console.
6. **Migrations go through the pooler.** Services keep one `DATABASE_URL`
   (`...@pgbouncer:6432/<db>`, explicit port — the Java services build the JDBC URL from it). In
   session mode Flyway, TypeORM and Alembic run unchanged, so no second "direct" URL is needed.
7. **Config is set at container creation.** The image writes `pgbouncer.ini` from env only when
   the container is created; a change in `infra/.env` needs
   `docker compose up -d --force-recreate pgbouncer`, not `restart`.

## Alternatives considered

- **No pooler (keep direct connections).** Simplest, and with one replica per service it works
  well. But there is no central view of connections per database, and nothing to learn from;
  adding replicas later would multiply connections directly on Postgres.
- **Transaction mode.** The real connection saving: a server connection is held only for one
  transaction. But session features stop working (session `SET`, session advisory locks,
  `LISTEN`), and prepared statements from asyncpg and the PostgreSQL JDBC driver depend on
  PgBouncer's prepared-statement tracking (`max_prepared_statements`, default 200 in 1.26), which
  must be checked against each driver's statement cache. That needs its own plan and test pass,
  so it is out of scope here.
- **A managed proxy such as Amazon RDS Proxy.** The AWS equivalent of this setup, but the project
  is local only; PgBouncer gives the same idea inside `docker compose`.

## Consequences

- **Little connection saving today.** With one replica per service and session mode, each client
  connection still pins one server connection; the gain is observability and a ready place for
  pooling, not fewer connections.
- **Hikari pins 10 connections per Java service.** HikariCP keeps `minimum-idle` equal to its max
  pool size, so `user-service` and `order-service` each hold 10 server connections all the time.
  Expected in session mode.
- **Observability.** `SHOW POOLS`, `SHOW STATS` and `SHOW CONFIG` on the admin console
  (`psql -p 6432 ... pgbouncer`) show pools, traffic and the active settings per database; in
  `pg_stat_activity` the service connections now come from the `pgbouncer` container address.
- **One more container and dependency.** Compose runs 13 containers; the six DB-backed services
  now `depends_on` a healthy `pgbouncer` (which itself waits for a healthy `postgres`).
- **Untracked `.env` files.** Each developer must change `DATABASE_URL` in their own service
  `.env` files to `pgbouncer:6432`; a service left on `postgres:5432` still works but skips the
  pooler.
- **Direct paths stay.** Admin commands, seed resets and CI still connect to Postgres directly.
  CI has no PgBouncer.
- **Path to transaction mode.** Set `PGBOUNCER_POOL_MODE=transaction`, check
  `max_prepared_statements` (default 200) against the drivers' statement caches, check every
  service for session-level features, and recreate the container — as a separate, tested change.
