"""Fail-closed identity checks shared by PostgreSQL migration commands.

This phase intentionally has no production override.  Any schema-changing
command must target a loopback-only, clearly isolated database whose name is
different from the configured runtime database.
"""

from __future__ import annotations

import os
import re
import weakref
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Mapping

from sqlalchemy import text
from sqlalchemy.engine import Connection, URL, make_url

from app.core.config import settings


MIGRATION_URL_ENV = "RICE_AGENT_MIGRATION_DATABASE_URL"
LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
ISOLATION_MARKERS = ("migration_dryrun", "migration_test", "migration_isolated", "schema_dryrun")
PROTECTED_DATABASE_NAMES = {"rice_agent_platform"}
ISOLATED_DATABASE_NAME = re.compile(
    r"^rice_agent_platform_(?:migration_dryrun|migration_test|migration_isolated|schema_dryrun)"
    r"_[a-z0-9][a-z0-9_]{2,62}$"
)
ISOLATED_DATABASE_PROVENANCE = "rice-agent-migration-isolated:v1"

# The protected production path is deliberately separate from the isolated
# target validator below.  It is available only to in-process Alembic callers
# that present a short-lived, backup-bound authorization issued by the factory
# in this module.
FORMAL_PRODUCTION_DATABASE = "rice_agent_platform"
FORMAL_PRODUCTION_SCHEMA = "public"
FORMAL_PRODUCTION_AUTHORIZATION_ATTRIBUTE = "formal_production_authorization"
FORMAL_PRODUCTION_AUTHORIZATION_ENV = (
    "RICE_AGENT_FORMAL_PRODUCTION_MIGRATION_AUTHORIZATION"
)
FORMAL_PRODUCTION_AUTHORIZATION_PREFIX = (
    "rice-agent-formal-production-migration:v1"
)
FORMAL_BACKUP_VERIFICATION_ARTIFACT = (
    "fresh-backup-restore-verification:v1"
)
EXPECTED_LEGACY_SCHEMA_FINGERPRINT = (
    "a4daef58cdcdc834204f35ea20118ea550dcfec5d31dc4d4ae426f05d0fc3510"
)
FORMAL_BACKUP_MAX_AGE = timedelta(hours=4)
FORMAL_AUTHORIZATION_CLOCK_SKEW = timedelta(minutes=5)
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_FORMAL_AUTHORIZATION_SEAL = object()


@dataclass(frozen=True)
class SanitizedConnectionIdentity:
    driver: str
    host_class: str
    port: int | None
    database: str | None
    username_present: bool
    password_present: bool

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class FormalProductionMigrationAuthorization:
    """Opaque, immutable capability for one exact formal production target.

    Instances cannot be constructed through the class.  The only supported
    issuer is :func:`issue_formal_production_migration_authorization`, and
    validation also checks the module-local issuance registry and seal.  The
    object intentionally exposes no URL or password.
    """

    __slots__ = (
        "_driver",
        "_host",
        "_port",
        "_database",
        "_username",
        "_dump_sha256",
        "_schema_fingerprint",
        "_backup_created_at",
        "_restore_verified_at",
        "_seal",
        "__weakref__",
    )

    def __new__(cls, *args: object, **kwargs: object):
        del args, kwargs
        raise TypeError(
            "FORMAL_PRODUCTION_AUTHORIZATION_FACTORY_REQUIRED: "
            "use issue_formal_production_migration_authorization()"
        )

    def __setattr__(self, name: str, value: object) -> None:
        del name, value
        raise AttributeError("FormalProductionMigrationAuthorization is immutable")

    def __repr__(self) -> str:
        return (
            "FormalProductionMigrationAuthorization("
            f"database={self._database!r}, host={self._host!r}, "
            f"port={self._port!r}, dump_sha256={self._dump_sha256!r}, "
            f"schema_fingerprint={self._schema_fingerprint!r})"
        )

    @property
    def database(self) -> str:
        return self._database

    @property
    def dump_sha256(self) -> str:
        return self._dump_sha256

    @property
    def schema_fingerprint(self) -> str:
        return self._schema_fingerprint


_ISSUED_FORMAL_AUTHORIZATIONS: weakref.WeakSet[
    FormalProductionMigrationAuthorization
] = weakref.WeakSet()


def _canonical_host(host: str | None) -> str:
    normalized = (host or "").casefold()
    return "loopback" if normalized in LOOPBACK_HOSTS else normalized


def sanitized_identity(value: str | URL) -> SanitizedConnectionIdentity:
    url = make_url(value) if isinstance(value, str) else value
    return SanitizedConnectionIdentity(
        driver=url.drivername,
        host_class=_canonical_host(url.host),
        port=url.port,
        database=url.database,
        username_present=bool(url.username),
        password_present=bool(url.password),
    )


def _formal_production_url_pair(
    configured_runtime_database_url: str | URL,
    target_database_url: str | URL,
) -> tuple[URL, URL]:
    configured = (
        make_url(configured_runtime_database_url)
        if isinstance(configured_runtime_database_url, str)
        else configured_runtime_database_url
    )
    target = (
        make_url(target_database_url)
        if isinstance(target_database_url, str)
        else target_database_url
    )
    if not configured.drivername.startswith("postgresql") or (
        target.drivername != configured.drivername
    ):
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: exact configured PostgreSQL driver required"
        )
    if configured.query or target.query:
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: URL query parameters are forbidden"
        )
    if configured.database != FORMAL_PRODUCTION_DATABASE or (
        target.database != FORMAL_PRODUCTION_DATABASE
    ):
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: configured and target database must be "
            f"exactly {FORMAL_PRODUCTION_DATABASE}"
        )
    configured_host = (configured.host or "").casefold()
    target_host = (target.host or "").casefold()
    if configured_host not in LOOPBACK_HOSTS or target_host not in LOOPBACK_HOSTS:
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: configured and target hosts must be loopback"
        )
    if configured_host != target_host:
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: target host differs from configured host"
        )
    configured_port = configured.port or 5432
    target_port = target.port or 5432
    if configured_port != target_port:
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: target port differs from configured port"
        )
    if not configured.username or target.username != configured.username:
        raise ValueError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: exact configured username required"
        )
    return configured, target


def _normalized_sha256(value: object, *, field: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: {field} must be SHA-256")
    normalized = value.strip().casefold()
    if not _SHA256.fullmatch(normalized):
        raise ValueError(f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: {field} must be SHA-256")
    return normalized


def _artifact_text(
    artifact: Mapping[str, object], key: str, *, expected: str | None = None
) -> str:
    value = artifact.get(key)
    if not isinstance(value, str) or not value:
        raise ValueError(
            f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: backup artifact {key} is required"
        )
    if expected is not None and value != expected:
        raise ValueError(
            f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: backup artifact {key} mismatch"
        )
    return value


def _artifact_timestamp(artifact: Mapping[str, object], key: str) -> datetime:
    raw = _artifact_text(artifact, key)
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(
            f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: backup artifact {key} is invalid"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(
            f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: backup artifact {key} must be timezone-aware"
        )
    return parsed.astimezone(UTC)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _verify_backup_freshness(
    backup_created_at: datetime,
    restore_verified_at: datetime,
    *,
    now: datetime | None = None,
) -> None:
    checked_at = now or _utc_now()
    if restore_verified_at < backup_created_at:
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: restore predates backup"
        )
    for label, timestamp in (
        ("backup", backup_created_at),
        ("restore verification", restore_verified_at),
    ):
        if timestamp > checked_at + FORMAL_AUTHORIZATION_CLOCK_SKEW:
            raise ValueError(
                f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: {label} timestamp is in the future"
            )
        if checked_at - timestamp > FORMAL_BACKUP_MAX_AGE:
            raise ValueError(
                f"FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: {label} artifact is stale"
            )


def _expected_environment_authorization(database: str, dump_sha256: str) -> str:
    return f"{FORMAL_PRODUCTION_AUTHORIZATION_PREFIX}:{database}:{dump_sha256}"


def _verify_formal_environment_authorization(database: str, dump_sha256: str) -> None:
    supplied = os.environ.get(FORMAL_PRODUCTION_AUTHORIZATION_ENV)
    expected = _expected_environment_authorization(database, dump_sha256)
    if supplied != expected:
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: explicit environment authorization "
            "must match the database and dump SHA-256"
        )


def issue_formal_production_migration_authorization(
    *,
    allow_protected_production_migration: bool,
    configured_runtime_database_url: str | URL,
    target_database_url: str | URL,
    backup_verification_artifact: Mapping[str, object],
    fresh_schema_fingerprint: str,
) -> FormalProductionMigrationAuthorization:
    """Issue a fail-closed, backup-bound authorization without connecting.

    ``backup_verification_artifact`` must contain these exact evidence fields:
    ``artifact``, ``backup_status``, ``restore_verification_status``,
    ``database``, ``host``, ``port``, ``username``, ``dump_sha256``,
    ``backup_created_at_utc``, ``restore_verified_at_utc`` and
    ``schema_fingerprint``.  Extra report fields are permitted but do not
    participate in authorization.
    """

    if allow_protected_production_migration is not True:
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: explicit allow flag must be boolean true"
        )
    if not isinstance(backup_verification_artifact, Mapping):
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: verified backup artifact mapping required"
        )

    configured, target = _formal_production_url_pair(
        configured_runtime_database_url, target_database_url
    )
    artifact = backup_verification_artifact
    _artifact_text(
        artifact, "artifact", expected=FORMAL_BACKUP_VERIFICATION_ARTIFACT
    )
    _artifact_text(artifact, "backup_status", expected="PASS")
    _artifact_text(artifact, "restore_verification_status", expected="PASS")
    _artifact_text(artifact, "database", expected=FORMAL_PRODUCTION_DATABASE)
    _artifact_text(artifact, "host", expected=target.host)
    _artifact_text(artifact, "username", expected=target.username)
    artifact_port = artifact.get("port")
    if isinstance(artifact_port, bool) or artifact_port != (target.port or 5432):
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: backup artifact port mismatch"
        )

    dump_sha256 = _normalized_sha256(
        artifact.get("dump_sha256"), field="backup artifact dump_sha256"
    )
    artifact_fingerprint = _normalized_sha256(
        artifact.get("schema_fingerprint"),
        field="backup artifact schema_fingerprint",
    )
    fresh_fingerprint = _normalized_sha256(
        fresh_schema_fingerprint, field="fresh_schema_fingerprint"
    )
    if artifact_fingerprint != EXPECTED_LEGACY_SCHEMA_FINGERPRINT or (
        fresh_fingerprint != EXPECTED_LEGACY_SCHEMA_FINGERPRINT
    ):
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: exact legacy schema fingerprint required"
        )
    backup_created_at = _artifact_timestamp(artifact, "backup_created_at_utc")
    restore_verified_at = _artifact_timestamp(artifact, "restore_verified_at_utc")
    _verify_backup_freshness(backup_created_at, restore_verified_at)
    _verify_formal_environment_authorization(FORMAL_PRODUCTION_DATABASE, dump_sha256)

    authorization = object.__new__(FormalProductionMigrationAuthorization)
    for name, value in (
        ("_driver", target.drivername),
        ("_host", (target.host or "").casefold()),
        ("_port", target.port or 5432),
        ("_database", FORMAL_PRODUCTION_DATABASE),
        ("_username", target.username),
        ("_dump_sha256", dump_sha256),
        ("_schema_fingerprint", fresh_fingerprint),
        ("_backup_created_at", backup_created_at),
        ("_restore_verified_at", restore_verified_at),
        ("_seal", _FORMAL_AUTHORIZATION_SEAL),
    ):
        object.__setattr__(authorization, name, value)
    _ISSUED_FORMAL_AUTHORIZATIONS.add(authorization)
    return authorization


def validate_formal_production_migration_authorization(
    authorization: object,
    *,
    configured_runtime_database_url: str | URL,
    target_database_url: str | URL,
) -> URL:
    """Revalidate a factory-issued authorization and return its exact URL."""

    if type(authorization) is not FormalProductionMigrationAuthorization:
        raise TypeError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REQUIRED: factory-issued typed object required"
        )
    if (
        getattr(authorization, "_seal", None) is not _FORMAL_AUTHORIZATION_SEAL
        or authorization not in _ISSUED_FORMAL_AUTHORIZATIONS
    ):
        raise TypeError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REQUIRED: authorization is malformed or unissued"
        )
    _, target = _formal_production_url_pair(
        configured_runtime_database_url, target_database_url
    )
    expected_identity = (
        target.drivername,
        (target.host or "").casefold(),
        target.port or 5432,
        target.database,
        target.username,
    )
    authorized_identity = (
        authorization._driver,
        authorization._host,
        authorization._port,
        authorization._database,
        authorization._username,
    )
    if expected_identity != authorized_identity:
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: target identity changed after issuance"
        )
    if authorization._schema_fingerprint != EXPECTED_LEGACY_SCHEMA_FINGERPRINT:
        raise ValueError(
            "FORMAL_PRODUCTION_AUTHORIZATION_REFUSED: authorization fingerprint mismatch"
        )
    _verify_backup_freshness(
        authorization._backup_created_at, authorization._restore_verified_at
    )
    _verify_formal_environment_authorization(
        authorization._database, authorization._dump_sha256
    )
    return target


def verify_connected_formal_production_target(
    connection: Connection,
    expected_url: URL,
    authorization: object,
    *,
    configured_runtime_database_url: str | URL,
) -> dict[str, object]:
    """Verify the connected protected target immediately before Alembic DDL."""

    validated_url = validate_formal_production_migration_authorization(
        authorization,
        configured_runtime_database_url=configured_runtime_database_url,
        target_database_url=expected_url,
    )
    row = connection.execute(
        text(
            "SELECT current_database(), current_user, current_schema(), "
            "current_setting('server_version'), "
            "current_setting('transaction_read_only'), "
            "inet_server_addr()::text, inet_server_port(), pg_is_in_recovery(), "
            "has_schema_privilege(current_user, 'public', 'USAGE'), "
            "has_schema_privilege(current_user, 'public', 'CREATE'), "
            "(SELECT extversion FROM pg_extension WHERE extname = 'postgis')"
        )
    ).one()
    if row[0] != validated_url.database:
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: connected database differs from authorized target"
        )
    if row[1] != validated_url.username:
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: connected user differs from authorized target"
        )
    if row[2] != FORMAL_PRODUCTION_SCHEMA:
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: current schema must be public"
        )
    if row[4] != "off" or bool(row[7]):
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_NOT_WRITABLE: transaction or server is read-only"
        )
    if row[8] is not True or row[9] is not True:
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_NOT_WRITABLE: current user lacks public schema privileges"
        )
    if row[10] is None:
        raise RuntimeError(
            "POSTGIS_PRECONDITION_FAILED: install PostGIS before migrations"
        )
    if row[6] is None or int(row[6]) != (validated_url.port or 5432):
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: connected port differs from authorized target"
        )
    # The guarded client URL is already required to match the configured
    # loopback host exactly.  PostgreSQL reports the address on its side of
    # the socket; Docker/NAT forwarding can therefore expose a non-loopback
    # bridge address here without changing the client-visible target.
    actual_address = (row[5] or "").casefold()
    if actual_address in {"127.0.0.1", "::1"}:
        server_address_class = "loopback"
    elif actual_address:
        server_address_class = "forwarded_or_nat"
    else:
        raise RuntimeError(
            "FORMAL_PRODUCTION_TARGET_REFUSED: connected server address is unavailable"
        )
    return {
        "connection": sanitized_identity(validated_url).as_dict(),
        "actual_database": row[0],
        "actual_schema": row[2],
        "postgres_version": row[3],
        "transaction_read_only": row[4],
        "server_address_class": server_address_class,
        "actual_port": row[6],
        "postgis_version": row[10],
        "authorization_dump_sha256": authorization.dump_sha256,
        "authorization_schema_fingerprint": authorization.schema_fingerprint,
    }


def validate_isolated_migration_target(runtime_database_url: str, target_database_url: str | URL) -> URL:
    target = make_url(target_database_url) if isinstance(target_database_url, str) else target_database_url
    runtime = make_url(runtime_database_url)
    if not target.drivername.startswith("postgresql"):
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target must use PostgreSQL")
    # libpq accepts identity-changing query parameters such as ``host``,
    # ``port``, ``dbname`` and ``service``.  SQLAlchemy's URL attributes do not
    # reflect those overrides, so validating the authority while preserving a
    # query string would be bypassable.  Dry-run tooling does not need URL
    # options; reject all of them fail-closed.
    if target.query:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target URL query parameters are forbidden")
    target_host = (target.host or "").casefold()
    if target_host not in LOOPBACK_HOSTS:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: migration target must be loopback-only")
    target_database = (target.database or "").casefold()
    if not target_database or target_database in PROTECTED_DATABASE_NAMES:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: protected runtime database name")
    if len(target_database.encode("utf-8")) > 63 or not ISOLATED_DATABASE_NAME.fullmatch(
        target_database
    ):
        raise ValueError("ABORT_REAL_DATABASE_TARGET: database name is not a strict isolated target")

    runtime_identity = (_canonical_host(runtime.host), runtime.port or 5432, (runtime.database or "").casefold())
    target_identity = (_canonical_host(target.host), target.port or 5432, target_database)
    if runtime_identity == target_identity:
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target equals configured runtime database")
    if target_database == (runtime.database or "").casefold():
        raise ValueError("ABORT_REAL_DATABASE_TARGET: target database name matches runtime")
    return target


def migration_target_url() -> URL:
    raw = os.environ.get(MIGRATION_URL_ENV, "").strip()
    if not raw:
        raise RuntimeError(f"MIGRATION_TARGET_REQUIRED: set {MIGRATION_URL_ENV}")
    return validate_isolated_migration_target(settings.rice_agent_database_url, raw)


def verify_isolated_database_provenance(connection: Connection, database_name: str) -> None:
    provenance = connection.execute(
        text(
            "SELECT shobj_description(oid, 'pg_database') "
            "FROM pg_database WHERE datname=:database_name"
        ),
        {"database_name": database_name},
    ).scalar_one_or_none()
    if provenance != ISOLATED_DATABASE_PROVENANCE:
        raise RuntimeError("ISOLATED_DATABASE_PROVENANCE_REQUIRED")


def mark_isolated_database_provenance(connection: Connection, database_name: str) -> None:
    quoted = connection.dialect.identifier_preparer.quote(database_name)
    connection.exec_driver_sql(
        f"COMMENT ON DATABASE {quoted} IS '{ISOLATED_DATABASE_PROVENANCE}'"
    )


def verify_connected_migration_target(
    connection: Connection,
    expected_url: URL,
    *,
    require_provenance: bool = True,
) -> dict[str, object]:
    row = connection.execute(
        text(
            "SELECT current_database(), current_user, "
            "current_setting('server_version'), current_setting('transaction_read_only'), "
            "inet_server_addr()::text, inet_server_port()"
        )
    ).one()
    expected_database = expected_url.database
    if row[0] != expected_database:
        raise RuntimeError("ABORT_REAL_DATABASE_TARGET: connected database differs from guarded target")
    if (row[0] or "").casefold() in PROTECTED_DATABASE_NAMES:
        raise RuntimeError("ABORT_REAL_DATABASE_TARGET: connected to protected runtime database")
    if row[3] == "on":
        raise RuntimeError("MIGRATION_TARGET_READ_ONLY: isolated target cannot execute DDL")
    expected_port = expected_url.port or 5432
    if row[5] is not None and int(row[5]) != expected_port:
        raise RuntimeError("ABORT_REAL_DATABASE_TARGET: connected port differs from guarded target")
    # ``inet_server_addr()`` reports the server-side socket address.  A target
    # reached through a loopback-only Docker/NAT port forward can therefore
    # legitimately report a bridge address here.  The client-visible URL is
    # still required to be loopback-only above; retain the server-side result
    # as audit metadata instead of treating NAT as proof of a remote target.
    actual_address = (row[4] or "").casefold()
    if actual_address in {"127.0.0.1", "::1"}:
        server_address_class = "loopback"
    elif actual_address:
        server_address_class = "forwarded_or_nat"
    else:
        server_address_class = "unix_or_unknown"
    if require_provenance:
        verify_isolated_database_provenance(connection, row[0])
    return {
        "connection": sanitized_identity(expected_url).as_dict(),
        "actual_database": row[0],
        "current_user_present": bool(row[1]),
        "postgres_version": row[2],
        "transaction_read_only": row[3],
        "server_address_class": server_address_class,
        "actual_port": row[5],
    }
