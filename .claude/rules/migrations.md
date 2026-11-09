---
paths:
  - "eflips/model/migrations/**"
---
# Alembic migrations

- Generate from `eflips/model/` with `DATABASE_URL` pointing at a DB at the current head: `alembic revision --autogenerate -m "vX.Y.Z"`. The message is the new package version. Review the output, because autogenerate misses things such as PostGIS details and enums.
- Released migrations are never edited. Add a new one instead.
- Migrations up to `a1b2c3d4e5f6` (11.4.x) target PostgreSQL only. Since 11.5.0 `setup_database()` stamps the SQLite file it creates, and `845fb6813473` upgrades older SQLite files, so every newer migration also runs on SQLite: either make it work on both dialects (`op.batch_alter_table` for ALTERs SQLite lacks) or return early with `if op.get_bind().dialect.name != "postgresql": return` when the change is PostgreSQL-only.
- Hand-written revision IDs are fine, but `down_revision` must point at the current single head.
