from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

import scripts.postgres_migration_safety as safety


RUNTIME_URL = (
    "postgresql+psycopg://formal_migrator:do-not-print@127.0.0.1:5432/"
    "rice_agent_platform"
)
DUMP_SHA256 = "d" * 64
FINGERPRINT = safety.EXPECTED_LEGACY_SCHEMA_FINGERPRINT
NOW = datetime(2026, 8, 10, 12, 0, tzinfo=UTC)


def _artifact(**overrides: object) -> dict[str, object]:
    artifact: dict[str, object] = {
        "artifact": safety.FORMAL_BACKUP_VERIFICATION_ARTIFACT,
        "backup_status": "PASS",
        "restore_verification_status": "PASS",
        "database": "rice_agent_platform",
        "host": "127.0.0.1",
        "port": 5432,
        "username": "formal_migrator",
        "dump_sha256": DUMP_SHA256,
        "backup_created_at_utc": (NOW - timedelta(hours=2)).isoformat(),
        "restore_verified_at_utc": (NOW - timedelta(hours=1)).isoformat(),
        "schema_fingerprint": FINGERPRINT,
    }
    artifact.update(overrides)
    return artifact


def _enable_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(safety, "_utc_now", lambda: NOW)
    monkeypatch.setenv(
        safety.FORMAL_PRODUCTION_AUTHORIZATION_ENV,
        f"{safety.FORMAL_PRODUCTION_AUTHORIZATION_PREFIX}:"
        f"rice_agent_platform:{DUMP_SHA256}",
    )


def _issue(monkeypatch: pytest.MonkeyPatch):
    _enable_environment(monkeypatch)
    return safety.issue_formal_production_migration_authorization(
        allow_protected_production_migration=True,
        configured_runtime_database_url=RUNTIME_URL,
        target_database_url=RUNTIME_URL,
        backup_verification_artifact=_artifact(),
        fresh_schema_fingerprint=FINGERPRINT,
    )


def test_factory_issues_opaque_dump_bound_authorization(monkeypatch: pytest.MonkeyPatch):
    authorization = _issue(monkeypatch)

    assert type(authorization) is safety.FormalProductionMigrationAuthorization
    assert authorization.database == "rice_agent_platform"
    assert authorization.dump_sha256 == DUMP_SHA256
    assert "do-not-print" not in repr(authorization)
    assert safety.validate_formal_production_migration_authorization(
        authorization,
        configured_runtime_database_url=RUNTIME_URL,
        target_database_url=RUNTIME_URL,
    ).database == "rice_agent_platform"
    with pytest.raises(AttributeError, match="immutable"):
        authorization._database = "other"  # type: ignore[misc]
    with pytest.raises(TypeError, match="FACTORY_REQUIRED"):
        safety.FormalProductionMigrationAuthorization()


def test_existing_isolated_target_guard_remains_strict_and_separate():
    runtime = make_url(RUNTIME_URL)
    with pytest.raises(ValueError, match="ABORT_REAL_DATABASE_TARGET"):
        safety.validate_isolated_migration_target(RUNTIME_URL, runtime)
    isolated = runtime.set(
        database="rice_agent_platform_migration_test_formal_gate"
    )
    assert safety.validate_isolated_migration_target(
        RUNTIME_URL, isolated
    ).database == isolated.database


@pytest.mark.parametrize("allow", [False, 1, "true", None])
def test_factory_requires_literal_boolean_true(
    monkeypatch: pytest.MonkeyPatch, allow: object
):
    _enable_environment(monkeypatch)
    with pytest.raises(ValueError, match="explicit allow flag"):
        safety.issue_formal_production_migration_authorization(
            allow_protected_production_migration=allow,  # type: ignore[arg-type]
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
            backup_verification_artifact=_artifact(),
            fresh_schema_fingerprint=FINGERPRINT,
        )


@pytest.mark.parametrize(
    "target",
    [
        "postgresql+psycopg://formal_migrator:x@192.0.2.1:5432/rice_agent_platform",
        "postgresql+psycopg://formal_migrator:x@localhost:5432/rice_agent_platform",
        "postgresql+psycopg://formal_migrator:x@127.0.0.1:5433/rice_agent_platform",
        "postgresql+psycopg://other:x@127.0.0.1:5432/rice_agent_platform",
        "postgresql+psycopg://formal_migrator:x@127.0.0.1:5432/other",
        "postgresql+psycopg://formal_migrator:x@127.0.0.1:5432/"
        "rice_agent_platform?host=remote.example",
    ],
)
def test_factory_requires_exact_loopback_configured_identity_without_query(
    monkeypatch: pytest.MonkeyPatch, target: str
):
    _enable_environment(monkeypatch)
    with pytest.raises(ValueError, match="FORMAL_PRODUCTION_TARGET_REFUSED"):
        safety.issue_formal_production_migration_authorization(
            allow_protected_production_migration=True,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=target,
            backup_verification_artifact=_artifact(),
            fresh_schema_fingerprint=FINGERPRINT,
        )


def test_factory_requires_dump_bound_environment_and_fresh_exact_evidence(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(safety, "_utc_now", lambda: NOW)
    monkeypatch.delenv(safety.FORMAL_PRODUCTION_AUTHORIZATION_ENV, raising=False)
    with pytest.raises(ValueError, match="environment authorization"):
        safety.issue_formal_production_migration_authorization(
            allow_protected_production_migration=True,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
            backup_verification_artifact=_artifact(),
            fresh_schema_fingerprint=FINGERPRINT,
        )

    _enable_environment(monkeypatch)
    invalid_artifacts = [
        _artifact(restore_verification_status="FAIL"),
        _artifact(schema_fingerprint="a" * 64),
        _artifact(
            backup_created_at_utc=(NOW - timedelta(hours=6)).isoformat(),
            restore_verified_at_utc=(NOW - timedelta(hours=5)).isoformat(),
        ),
        _artifact(port=True),
    ]
    for artifact in invalid_artifacts:
        with pytest.raises(ValueError, match="FORMAL_PRODUCTION_AUTHORIZATION_REFUSED"):
            safety.issue_formal_production_migration_authorization(
                allow_protected_production_migration=True,
                configured_runtime_database_url=RUNTIME_URL,
                target_database_url=RUNTIME_URL,
                backup_verification_artifact=artifact,
                fresh_schema_fingerprint=FINGERPRINT,
            )
    with pytest.raises(ValueError, match="exact legacy schema fingerprint"):
        safety.issue_formal_production_migration_authorization(
            allow_protected_production_migration=True,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
            backup_verification_artifact=_artifact(),
            fresh_schema_fingerprint="b" * 64,
        )


@pytest.mark.parametrize("malformed", [True, False, "authorized", object()])
def test_validator_rejects_boolean_string_and_untyped_authorization(malformed: object):
    with pytest.raises(TypeError, match="factory-issued typed object"):
        safety.validate_formal_production_migration_authorization(
            malformed,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
        )


def test_validator_rejects_unissued_typed_object_and_changed_environment(
    monkeypatch: pytest.MonkeyPatch,
):
    malformed = object.__new__(safety.FormalProductionMigrationAuthorization)
    with pytest.raises(TypeError, match="malformed or unissued"):
        safety.validate_formal_production_migration_authorization(
            malformed,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
        )

    authorization = _issue(monkeypatch)
    monkeypatch.setenv(
        safety.FORMAL_PRODUCTION_AUTHORIZATION_ENV,
        f"{safety.FORMAL_PRODUCTION_AUTHORIZATION_PREFIX}:"
        f"rice_agent_platform:{'e' * 64}",
    )
    with pytest.raises(ValueError, match="environment authorization"):
        safety.validate_formal_production_migration_authorization(
            authorization,
            configured_runtime_database_url=RUNTIME_URL,
            target_database_url=RUNTIME_URL,
        )


class _FakeResult:
    def __init__(self, row: tuple[object, ...]):
        self._row = row

    def one(self) -> tuple[object, ...]:
        return self._row


class _FakeConnection:
    def __init__(self, row: tuple[object, ...]):
        self.row = row

    def execute(self, _statement: object) -> _FakeResult:
        return _FakeResult(self.row)


def test_connected_production_verifier_requires_exact_public_writable_postgis(
    monkeypatch: pytest.MonkeyPatch,
):
    authorization = _issue(monkeypatch)
    target = make_url(RUNTIME_URL)
    valid = (
        "rice_agent_platform",
        "formal_migrator",
        "public",
        "17.4",
        "off",
        "127.0.0.1",
        5432,
        False,
        True,
        True,
        "3.6.2",
    )
    report = safety.verify_connected_formal_production_target(
        _FakeConnection(valid),  # type: ignore[arg-type]
        target,
        authorization,
        configured_runtime_database_url=RUNTIME_URL,
    )
    assert report["actual_database"] == "rice_agent_platform"
    assert report["actual_schema"] == "public"
    assert report["transaction_read_only"] == "off"
    assert report["postgis_version"] == "3.6.2"
    assert report["server_address_class"] == "loopback"

    nat_row = (*valid[:5], "172.18.0.2", *valid[6:])
    nat_report = safety.verify_connected_formal_production_target(
        _FakeConnection(nat_row),  # type: ignore[arg-type]
        target,
        authorization,
        configured_runtime_database_url=RUNTIME_URL,
    )
    assert nat_report["server_address_class"] == "forwarded_or_nat"

    invalid_rows = [
        (*valid[:1], "other", *valid[2:]),
        (*valid[:2], "private", *valid[3:]),
        (*valid[:4], "on", *valid[5:]),
        (*valid[:5], None, *valid[6:]),
        (*valid[:6], 5433, *valid[7:]),
        (*valid[:10], None),
    ]
    for row in invalid_rows:
        with pytest.raises(RuntimeError):
            safety.verify_connected_formal_production_target(
                _FakeConnection(row),  # type: ignore[arg-type]
                target,
                authorization,
                configured_runtime_database_url=RUNTIME_URL,
            )


def test_alembic_env_has_online_only_typed_production_branch():
    source = (
        Path(__file__).resolve().parents[1] / "migrations" / "env.py"
    ).read_text(encoding="utf-8")
    compile(source, "migrations/env.py", "exec")
    assert "_guarded_url(online=False)" in source
    assert "FORMAL_PRODUCTION_AUTHORIZATION_ONLINE_ONLY" in source
    assert "validate_formal_production_migration_authorization(" in source
    assert "verify_connected_formal_production_target(" in source
    assert "verify_connected_migration_target(connection, url)" in source
