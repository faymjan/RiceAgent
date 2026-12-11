# PostgreSQL Versioned Migration Guide

This repository uses Alembic as the sole owner of the formal PostgreSQL/PostGIS
relational schema. `Base.metadata.create_all()` remains available only for
disposable/offline SQLite databases and tests.

Current migration state:

- Alembic: `1.18.5`
- adoption baseline: `0001_legacy_pg7`
- expected single head: `0011_cultivation_sampling`
- PostgreSQL target: 17.x
- PostGIS prerequisite: 3.6.x installed in `public`
- business tables at head: 33
- `alembic_version` and PostGIS-owned `spatial_ref_sys` are not business tables

The present phase intentionally rejects any schema-changing command aimed at
`rice_agent_platform`. It proves the chain on isolated databases; it does not
perform production adoption or upgrade. There is no production-force option.

## Data-store boundaries

- PostgreSQL is the formal online relational database.
- SQLite is offline governance, test, and engineering-evaluation storage.
- Milvus remains the vector store.
- Alembic deploys relational schema only. It does not promote SQLite rows,
  import JSON registries, rebuild Milvus, or migrate PDF assets.

## Revision chain

| Revision | Purpose | Data precondition | Downgrade | Lock risk |
| --- | --- | --- | --- | --- |
| `0001_legacy_pg7` | migration-adoption baseline for the real 7-table schema | empty DB, or exact fingerprint before guarded stamp | empty tables only | HIGH |
| `0002_align_fields` | drop legacy server default; add field-code unique/index | no duplicate non-null `(farm_id, field_code)` | data preserving | MEDIUM |
| `0003_farms_geometry` | `farms.geom` Point→MultiPolygon declaration | every value must be NULL; otherwise abort | non-null geometry blocks downgrade | HIGH |
| `0004_runtime_scope` | assignments and fertilizer records | none; creates empty tables | empty tables only | LOW |
| `0005_knowledge` | document/version/page/chunk/ingestion tables | no data promotion | empty tables only | MEDIUM |
| `0006_agronomic_rules` | rule versions and evidence | knowledge schema present | empty tables only | MEDIUM |
| `0007_variety_ingest` | variety import lineage | no data promotion | empty tables only | LOW |
| `0008_variety_identity` | variety, aliases, approvals | lineage schema present | empty tables only | LOW |
| `0009_variety_facts` | characteristics, cultivation, issues, observations, links | identity schema present | empty tables only | MEDIUM |
| `0010_variety_review` | review batches, evidence, decisions | knowledge and variety schemas present | empty tables only | MEDIUM |
| `0011_cultivation_sampling` | explicit effective cultivation sample binding by field and season | no implicit/backfilled bindings | empty table only | MEDIUM |

Every revision carries a `REVISION_AUDIT` manifest. New-table downgrades refuse
to discard rows. The geometry revision refuses to convert, buffer, replace, or
fabricate any non-null Point.

## Mandatory preflight

The runtime preflight is read-only and writes a sanitized JSON report:

```powershell
cd rice-agent-backend
.\.venv-baseline\Scripts\python.exe scripts\postgres_migration_preflight.py `
  --runtime-read-only `
  --report ..\.runtime\postgres_migration_preflight.json
```

Possible results are:

- `READY_FOR_BASELINE_ADOPTION`
- `BLOCKED_SCHEMA_MISMATCH`
- `BLOCKED_DATA_PRECONDITION`
- `ALREADY_MIGRATED`
- `UNKNOWN`

Preflight verifies connection identity, PostgreSQL/PostGIS versions, the exact
legacy structural fingerprint, row counts, the field-code unique precondition,
farm geometry precondition, FK health, and migration state. It never stamps or
upgrades.

## Path A: empty isolated PostgreSQL to head

1. Create a new loopback database with the guarded bootstrap tool. Names must
   start with `rice_agent_platform_`, include one exact isolation class
   (`migration_dryrun`, `migration_test`, `migration_isolated`, or
   `schema_dryrun`), and include a suffix. The tool writes a database-level
   provenance marker and installs PostGIS as isolated bootstrap:

```powershell
.\.venv-baseline\Scripts\python.exe scripts\create_isolated_postgres_database.py `
  --database-name rice_agent_platform_migration_dryrun_example `
  --report ..\.runtime\empty_database_create.json
```

   PostGIS bootstrap is an operator/test responsibility, not a regular
   migration revision or application-runtime action.
2. Run the credential-safe wrapper; pass only the isolated database name:

```powershell
.\.venv-baseline\Scripts\python.exe scripts\run_isolated_alembic.py `
  --database-name rice_agent_platform_migration_dryrun_example `
  upgrade --revision head
```

3. Validate the schema and migration state:

```powershell
.\.venv-baseline\Scripts\python.exe scripts\validate_postgres_migration_schema.py `
  --database-name rice_agent_platform_migration_dryrun_example `
  --report ..\.runtime\empty_schema_validation.json

.\.venv-baseline\Scripts\python.exe scripts\check_database_migration_state.py `
  --database-name rice_agent_platform_migration_dryrun_example
```

The result must be 33 business tables, PostGIS present, current=head, and zero
actionable schema differences. Re-running `upgrade head` must be a no-op.

## Path B: existing legacy database adoption

`0001_legacy_pg7` is an adoption baseline, not fabricated migration history.
Never run `upgrade head` directly on a non-empty unversioned database: it would
otherwise try to create existing tables. The Alembic environment rejects that
state.

The safe isolated-clone sequence is:

1. Take a full `pg_dump` and schema dump using a read-only source connection.
2. Record dump SHA-256, source fingerprint, creation time, and table counts.
3. Restore into a newly created guarded database. The checked-in restore helper
   accepts only a dump under `.runtime/postgres_migration_chain_20260810/private`,
   requires the previously captured SHA-256 before it creates a database,
   verifies the hash again after restore, and accepts only a version-matched
   PostgreSQL `pg_restore` from a complete installed toolchain:

```powershell
.\.venv-baseline\Scripts\python.exe scripts\restore_isolated_postgres_snapshot.py `
  --database-name rice_agent_platform_migration_dryrun_clone_example `
  --dump ..\.runtime\postgres_migration_chain_20260810\private\snapshot.dump `
  --pg-restore G:\DB-SW\PostgreSQL\17\bin\pg_restore.exe `
  --expected-dump-sha256 <captured-64-hex-sha256> `
  --report ..\.runtime\clone_restore.json
```
4. Run `postgres_migration_preflight.py --database-name ...`.
5. Only when the result is `READY_FOR_BASELINE_ADOPTION`, run:

```powershell
.\.venv-baseline\Scripts\python.exe scripts\adopt_legacy_pg7_baseline.py `
  --database-name rice_agent_platform_migration_dryrun_clone `
  --report ..\.runtime\clone_adoption.json
```

This performs the logical equivalent of `alembic stamp 0001_legacy_pg7`, but
only after the exact fingerprint and data gates pass. Direct stamp of a nonempty
unversioned database is rejected. Then run the isolated wrapper to upgrade to
head and validate again.

Production adoption is not enabled in this phase. The next authorized phase
must repeat the backup gate, review the dry-run evidence, and add a separately
audited production apply path. Do not weaken or bypass the current guard.

## Geometry policy

The captured legacy column is `farms.geom geometry(Point,4326)`, while the ORM
expects `MultiPolygon(4326)`. The one real farm row has `geom IS NULL`; its
Point business semantics therefore remain unknown. Revision 0003 changes the
type only after proving that all values are NULL. Any non-null value causes
`BUSINESS_SCHEMA_DECISION_REQUIRED` before DDL. No Polygon or MultiPolygon is
invented.

## Validation and row preservation

Use `postgres_legacy_data_fingerprint.py` before and after a clone upgrade. It
records only counts and SHA-256 digests. PKs are sorted deterministically and
geometry is represented with `ST_AsEWKB`; no row value, email, farm data, or
coordinate is written to the report.

PostgreSQL integration tests are opt-in and create/drop random guarded databases:

```powershell
.\.venv-baseline\Scripts\python.exe -m pytest -q -p no:cacheprovider `
  --run-postgres-migrations tests\test_postgres_migration_integration.py
```

Without the option those tests are deselected, not silently routed to SQLite.

## Backup gate before any future real apply

The following artifacts must be captured and verified before production stamp
or upgrade:

- full custom-format PostgreSQL dump and schema-only dump;
- PostgreSQL/PostGIS extension list and schema fingerprint;
- all business-table row counts, PK-set hashes, and deterministic content hashes;
- SQLite file SHA-256 backups;
- JSON registry backup and counts;
- PDF asset hashes;
- Milvus collection identity/count no-write snapshot;
- tested restore target and measured restore time;
- reviewed lock window and an explicit operator checkpoint.

No backup means no upgrade.

## Rollback

The primary rollback is restore from the verified full `pg_dump`, not blind
Alembic downgrade. In an isolated environment the supported exercise is:

1. restore snapshot;
2. fingerprint and guarded baseline adoption;
3. upgrade to head and validate;
4. optionally downgrade to `0001_legacy_pg7` when new tables remain empty;
5. discard the upgraded clone and restore the original dump again;
6. verify the legacy fingerprint and data hashes.

Downgrades that would discard rows abort with `IRREVERSIBLE_WITH_GUARD`.

## Schema ownership and legacy tools

- FastAPI startup does not call `create_all` and never auto-upgrades.
- PostgreSQL `init_db()` fails closed with `RUNTIME_SCHEMA_MANAGED_BY_ALEMBIC`.
- Field/soil operational imports perform a read-only current=head gate before
  business writes; they never create or alter PostgreSQL schema.
- GIS schema checks and PostGIS reports issue SELECT only.
- The two historical `ensure_*_records_table.py` helpers are also SQLite-only;
  PostgreSQL fails closed before inspection or DDL.
- `migrate_pdf_knowledge_base.py`,
  `migrate_rice_variety_structured_data.py`, and
  `migrate_rice_variety_scoped_review.py` remain available only as offline
  SQLite tools. Their PostgreSQL schema role is replaced by Alembic.
- `dry_run_database_migration.py` is a disposable expected-schema reference,
  not a formal upgrade path.

## Forbidden shortcuts

- Do not run `Base.metadata.create_all()` against an existing PostgreSQL DB.
- Do not direct-stamp an unknown or merely similar legacy schema.
- Do not upgrade without a verified backup and restore exercise.
- Do not create PostGIS from a business service at runtime.
- Do not fabricate farm boundaries to make a schema diff disappear.
- Do not use the SQLite feature migration scripts against PostgreSQL.
- Do not treat deployed empty schema as promoted data.
- Do not place credentials in `alembic.ini`, commands, reports, or Git.
- Do not direct-stamp even an empty database; only the locked, exact-fingerprint
  adoption tool may stamp `0001_legacy_pg7`.
- Do not drop a marker-named database that lacks the migration provenance
  comment. The drop helper enforces both strict naming and provenance.
