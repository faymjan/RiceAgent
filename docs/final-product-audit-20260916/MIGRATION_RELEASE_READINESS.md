# MIGRATION RELEASE READINESS

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Version | Purpose | Dependency | Reversible | SQLite tested | Target PostgreSQL tested this audit | Production applied |
| --- | --- | --- | --- | --- | --- | --- |
| 0013_algorithm_submissions | Durable org/user request/idempotency reservations and uncertain outcomes | 0012_user_password_hash | Empty table only; nonempty audit preserved | PASS isolated upgrade/downgrade/uniqueness | NO | NO |
| 0014_source_authority | Versioned source confirmation and revoke history | 0013_algorithm_submissions | Empty table only; nonempty audit preserved | PASS isolated upgrade/downgrade/history index | NO | NO |
| Later revisions | None at audited source | — | — | — | — | NO |

The complete chain has 14 linear revisions and a single 0014 head. The prior runtime/drift checker incorrectly pinned 0012; both are corrected. Revision audit metadata is now present for 0013/0014, and the PostgreSQL integration expectations reflect 14 revisions / 35 modeled business tables. Those target-DB assertions have not been executed this round.

0013 has a primary reservation key and three unique constraints (org/user/idempotency, org/user/request, org/user/unresolved_fingerprint). 0014 has a primary version key, unique active_key, and org/kind/resource history index. CAS and concurrent confirmations/reservations are exercised on disposable SQLite. There are deliberately no SQL FKs from these new records into the existing file-backed task/result registry; resource/org authorization and referential validity are enforced in services. This is a documented storage boundary, not distributed atomicity.

SQLite testing directly creates the new governance tables and reverses them only when empty; governed fixtures also bootstrap disposable model schemas. Full 0001→0014 Alembic empty-database bootstrap is PostgreSQL/PostGIS-specific and was NOT run on SQLite or target PostgreSQL. Do not equate Base.metadata.create_all with a target migration rehearsal.

Production upgrade requires an isolated PostgreSQL/PostGIS rehearsal of empty bootstrap and restored 0012→0014 upgrade, full schema/index/constraint comparison, backup/restore proof, maintenance/single-writer plan, then a separately authorized target migration. Preserve nonempty authority/reservation tables on rollback; prefer forward fixes or a consistent backup restore. Never downgrade them to erase audit history.

MIGRATION_RELEASE_GATE = LOCAL_SQLITE_PASS_TARGET_DB_BLOCKED. No production database was connected, migrated, stamped or queried in this audit. Existing historical migration evidence does not substitute for the new 0013/0014 target rehearsal.
