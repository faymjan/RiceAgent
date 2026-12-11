from __future__ import annotations

import json
import os
from pathlib import Path
import shutil

import pytest
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import Session

from app.db.models import SourceAuthority
from app.services import phenology_parameter_authority_service as authority


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(authority.settings, "rice_agent_environment", "test")
    reference = json.loads(authority.REFERENCE.read_text(encoding="utf-8"))
    repository = Path(os.environ.get("PHENOLOGY_CANONICAL_REPOSITORY", Path(__file__).resolve().parents[3] / "rice-algorithms"))
    if not (repository / reference["request_ref"]).exists():
        pytest.skip("existing Canonical assets required; set PHENOLOGY_CANONICAL_REPOSITORY (never synthesize fixture)")
    root = tmp_path / "source"
    for relative in reference["files"]:
        dest = root / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repository / relative, dest)
    return root


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    SourceAuthority.__table__.create(engine)
    with Session(engine, info={"phenology_controlled_runtime": True}) as session:
        yield session
    engine.dispose()


def test_reuses_exact_fixture_without_retyping_or_promoting(source, db):
    recovered = authority.recover(source)
    payload = recovered["authority"]
    original = json.loads((source / payload["source_ref"]).read_text(encoding="utf-8"))
    assert [item["value"] for item in payload["ordered_parameters"]] == original["variety_params"]["params"]
    assert payload["variety_identity"] is None
    assert payload["scientific_confirmer"] is None
    assert payload["production_ready"] == "BLOCKED_PARAMETER_PROVENANCE"
    row = authority.register_existing(db, source)
    assert authority.register_existing(db, source).version == row.version
    assert db.scalar(select(func.count()).select_from(SourceAuthority)) == 1
    assert authority.resolve_request(db, source, row.version) == original
    with pytest.raises(authority.ParameterAuthorityError, match="BLOCKED_PARAMETER_PROVENANCE"):
        authority.resolve_request(db, source, row.version, purpose="production")


@pytest.mark.parametrize("relative", [
    "fixtures/external_api_examples/phenology_predict_request.json",
    "fixtures/algorithm_golden_cases/phenology/valid_request.json",
    "rice_phenology_algorithm/java_core/RiceDeve.java",
])
def test_source_changes_invalidate_durably_without_fallback(source, db, relative):
    row = authority.register_existing(db, source)
    with (source / relative).open("a", encoding="utf-8") as stream:
        stream.write(" ")
    with pytest.raises(authority.ParameterAuthorityError, match="AUTHORITY_INVALIDATED"):
        authority.resolve_request(db, source, row.version)
    db.refresh(row)
    assert row.active_key is None and row.invalidated_at
    assert row.invalidation_reason == "PHENOLOGY_SOURCE_OR_AUTHORITY_CHANGED"


def test_caller_cannot_promote_stored_fixture_to_confirmed(source, db):
    row = authority.register_existing(db, source)
    payload = json.loads(row.payload_json)
    payload["parameter_status"] = "confirmed"
    payload["production_ready"] = True
    row.payload_json = json.dumps(payload)
    db.commit()
    with pytest.raises(authority.ParameterAuthorityError, match="AUTHORITY_INVALIDATED"):
        authority.resolve_request(db, source, row.version)


def test_revocation_cannot_be_undone_by_reimport(source, db):
    row = authority.register_existing(db, source)
    authority.revoke(db, row.version)
    with pytest.raises(authority.ParameterAuthorityError, match="AUTHORITY_INACTIVE"):
        authority.register_existing(db, source)


def test_missing_fixture_does_not_use_native_defaults(source, db):
    row = authority.register_existing(db, source)
    (source / json.loads(row.payload_json)["source_ref"]).unlink()
    with pytest.raises(authority.ParameterAuthorityError, match="AUTHORITY_INVALIDATED"):
        authority.resolve_request(db, source, row.version)


def test_cannot_import_into_ordinary_app_session(source, db, monkeypatch):
    db.info.clear()
    with pytest.raises(authority.ParameterAuthorityError, match="ISOLATED_RUNTIME_SESSION_REQUIRED"):
        authority.register_existing(db, source)
    monkeypatch.setattr(authority.settings, "rice_agent_environment", "production")
    with pytest.raises(authority.ParameterAuthorityError, match="BLOCKED_PARAMETER_PROVENANCE"):
        authority.recover(source)


@pytest.mark.parametrize("mode", ["phenology_sync", "phenology_async"])
def test_production_qualification_rejects_complete_fixture_and_claimed_confirmation(source, db, monkeypatch, mode):
    from app.schemas.algorithm_submission import SubmissionEnvelope
    from app.services.auth_context_service import CurrentUserContext
    from app.services import production_submission_ports as ports

    engine = db.get_bind()
    monkeypatch.setattr(ports, "get_session_factory", lambda: lambda: Session(engine))
    request = authority.recover(source)["request"]
    request["metadata"]["parameter_status"] = "confirmed"
    envelope = SubmissionEnvelope(tool="phenology", mode=mode, request_id="controlled-proof",
        idempotency_key="controlled-proof", parameters=request, parameter_source_ref="explicit-user-input")
    user = CurrentUserContext(user_id="manager", org_id="isolated", role="farm_admin", source="test_header")
    qualified = ports.qualify(envelope, user)
    assert not qualified["ready"] and qualified["input_fingerprint"] is None
    assert "BLOCKED_PARAMETER_PROVENANCE" in qualified["reason_codes"]
