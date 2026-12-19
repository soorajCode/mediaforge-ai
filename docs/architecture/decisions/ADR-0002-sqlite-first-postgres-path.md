# ADR-0002: SQLite (WAL) first, Postgres-ready

- **Status:** Proposed · 2026-12-19
- **Context:** BR §8 prefers SQLite with migrations and a PostgreSQL path. Two local processes write concurrently at low volume.
- **Decision:** SQLAlchemy 2.x ORM/Core + Alembic migrations. SQLite in WAL mode with `busy_timeout`, `foreign_keys=ON`, and `BEGIN IMMEDIATE` for write transactions that must serialize (budget reservation, job claiming, publication invariant). Money stored as integer minor units. IDs are ULIDs (sortable, no coordination). JSON columns only for genuinely schemaless data (provider params, capability specs). CI runs the integration suite against both SQLite and Postgres from Increment 1.
- **Consequences:** + Zero-ops, single-file backups (`.backup`). + Portability proven continuously, so Stage 2 is a migration, not a rewrite. − No row-level locking; acceptable because writes serialize in milliseconds at this volume. − Avoid SQLite-only SQL; avoid Postgres-only features until Stage 2.
