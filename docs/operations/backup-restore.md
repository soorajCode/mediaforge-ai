# Backup and restore (SQLite pilot)

## Backup

```bash
make backup          # or: uv run mediaforge backup --dest /path/to/external/disk
```

This uses SQLite's online backup API, so the API and worker can keep running. It writes
`var/backups/mediaforge-<UTC timestamp>.db`, runs `PRAGMA integrity_check` on the copy (the command fails
if the check fails) and writes `mediaforge-<timestamp>.assets.json`, a manifest of files under
`var/assets` with sizes and SHA-256 hashes. Increment 1 creates no media assets, so the manifest is empty.

Keep at least one copy off the laptop (an external disk or an encrypted cloud folder). Backups contain
token hashes but no secrets; secrets stay in the Keychain.

PostgreSQL deployments use `pg_dump` instead; the command refuses non-SQLite URLs.

## Restore

1. Stop `make dev` (API, worker and Studio).
2. Move the current `var/mediaforge.db` aside, and delete `var/mediaforge.db-wal` and
   `var/mediaforge.db-shm` if they exist.
3. Copy the backup to `var/mediaforge.db`.
4. Run `uv run mediaforge migrate`, which upgrades an older backup to the current schema.
5. Start `make dev`. Existing tokens keep working.

## Drill (19 Dec 2026)

A backup was taken of a demo database while the stack was running and restored into an empty data
directory. `migrate` succeeded, `PRAGMA integrity_check` returned `ok`, and the restored database had
1 brand, 3 destination accounts and 25 topics, the same as the source. The automated test
`tests/integration/test_migrations_and_backup.py::test_backup_is_consistent` repeats the consistency
check on every run.
