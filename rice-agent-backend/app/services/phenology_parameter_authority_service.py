"""Reuse the historical fixture as a controlled authority, never a cultivar catalog.

No numeric parameter defaults live here. Production provenance is deliberately
unconfirmed; the only importer is the explicitly isolated runtime harness.
"""
from __future__ import annotations

import hashlib
import json
import math
import uuid
from pathlib import Path

from sqlalchemy import select

from app.core.config import settings
from app.db.models import SourceAuthority
from app.services import source_authority_service as authorities

REFERENCE = Path(__file__).resolve().parents[3] / "fixtures/phenology_existing_parameter_reference.json"
KIND = "phenology_controlled"
ORG = "isolated-phenology-runtime"
PRODUCTION_BLOCKER = "BLOCKED_PARAMETER_PROVENANCE"
PARAMETER_STATUS = "needs_parameter_confirmation"
SEMANTICS = (
    ("SDEPTH", "播种深度 cm"), ("LAT", "纬度 °"),
    ("To", "最适基点温度 OT ℃"), ("ts", "温度敏感性 TS"),
    ("PS", "光周期敏感性；Java 内部乘 0.01"), ("IE", "基本早熟性"),
    ("FD", "基本灌浆期因子 FDF"), ("ElongationInternodeNumber", "伸长节间数"),
    ("HeatFactor", "花期热胁迫系数"), ("YizaiGDD", "移栽 GDD"),
    ("YizaiPDT", "移栽 PDT"),
)


class ParameterAuthorityError(ValueError):
    pass


def _controlled_only(purpose: str) -> None:
    if purpose != "controlled_test" or settings.rice_agent_environment == "production":
        raise ParameterAuthorityError(PRODUCTION_BLOCKER)


def recover(repository: Path, *, purpose: str = "controlled_test") -> dict:
    """Read and verify existing assets; source absence/drift has no fallback."""
    _controlled_only(purpose)
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    repository = repository.resolve()
    contents = {}
    for relative, expected in reference["files"].items():
        path = (repository / relative).resolve()
        if not path.is_relative_to(repository):
            raise ParameterAuthorityError("PHENOLOGY_SOURCE_OUTSIDE_REPOSITORY")
        try:
            contents[relative] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise ParameterAuthorityError("PHENOLOGY_EXISTING_SOURCE_MISSING") from exc
        actual = hashlib.sha256(contents[relative].encode("utf-8")).hexdigest()
        if actual != expected:
            raise ParameterAuthorityError("PHENOLOGY_EXISTING_SOURCE_CHANGED")
    request = json.loads(contents[reference["request_ref"]])
    golden = json.loads(contents[reference["golden_ref"]])
    if request != golden:
        raise ParameterAuthorityError("PHENOLOGY_GOLDEN_FIXTURE_MISMATCH")
    values = request.get("variety_params", {}).get("params")
    if (not isinstance(values, list) or len(values) != len(SEMANTICS)
            or any(type(v) not in (float, int) or not math.isfinite(v) for v in values)):
        raise ParameterAuthorityError("PHENOLOGY_ORDERED_VALUES_INVALID")
    if request.get("metadata", {}).get("parameter_status") != PARAMETER_STATUS:
        raise ParameterAuthorityError("PHENOLOGY_PARAMETER_STATUS_CHANGED")
    ordered = [{"index": i, "name": name, "meaning": meaning, "value": values[i]}
               for i, (name, meaning) in enumerate(SEMANTICS)]
    model = {"algorithm_id": "rice-phenology", "service_version": reference["service_version"],
             "source_commit": reference["source_commit"],
             "java_sha256": reference["files"]["rice_phenology_algorithm/java_core/RiceDeve.java"],
             "scientific_version": "UNCONFIRMED"}
    parameter_set_id = authorities.digest({"ordered_parameters": ordered, "model": model})
    payload = {
        "parameter_set_id": parameter_set_id,
        "classification": "B_EXISTING_CONTROLLED_TEST_SET",
        "variety_identity": None,
        "ordered_parameters": ordered,
        "model": model,
        "mapping_version": "ricedeve-11-existing-order-v1",
        "source_ref": reference["request_ref"],
        "source_version": reference["source_commit"],
        "source_hashes": reference["files"],
        "historical_runtime_ref": reference["history_ref"],
        "applicability": {"purpose": "controlled_test", "scope": "exact_existing_fixture_only",
                          "metadata": request["metadata"], "request_hash": authorities.digest(request)},
        "parameter_status": PARAMETER_STATUS,
        "confirmation_status": PARAMETER_STATUS,
        "scientific_confirmer": None,
        "scientific_confirmed_at": None,
        "production_ready": PRODUCTION_BLOCKER,
        "source_status": "EXECUTION_EVIDENCED_PRODUCTION_PROVENANCE_UNCONFIRMED",
        "label": "待确认/非生产参数；仅限既有 fixture 受控运行",
    }
    payload["content_hash"] = authorities.digest(payload)
    return {"authority": payload, "request": request}


def _isolated_session(db) -> None:
    _controlled_only("controlled_test")
    if db.get_bind().dialect.name != "sqlite" or db.info.get("phenology_controlled_runtime") is not True:
        raise ParameterAuthorityError("PHENOLOGY_ISOLATED_RUNTIME_SESSION_REQUIRED")


def register_existing(db, repository: Path) -> SourceAuthority:
    """Record import lineage in the existing table; this is not expert confirmation."""
    _isolated_session(db)
    payload = recover(repository)["authority"]
    resource_id = payload["parameter_set_id"]
    # Revoked/invalidated content cannot silently become active on another import.
    existing = db.scalar(select(SourceAuthority).where(
        SourceAuthority.org_id == ORG, SourceAuthority.kind == KIND,
        SourceAuthority.resource_id == resource_id))
    if existing:
        resolve_request(db, repository, existing.version)
        return existing
    row = SourceAuthority(
        version=uuid.uuid4().hex, org_id=ORG, kind=KIND, resource_id=resource_id,
        active_key=authorities.digest([ORG, KIND, resource_id]),
        source_fingerprint=payload["content_hash"], source_ref=payload["source_ref"],
        source_version=payload["source_version"], payload_json=json.dumps(payload, ensure_ascii=False),
        confirmed_by="system:existing-fixture-recovery", confirmer_role="controlled_test_import",
    )
    db.add(row)
    db.commit()
    return row


def resolve_request(db, repository: Path, version: str, *, purpose: str = "controlled_test") -> dict:
    """Revalidate before dispatch; callers receive the original request without overrides."""
    _controlled_only(purpose)
    _isolated_session(db)
    row = db.get(SourceAuthority, version)
    if not row or row.kind != KIND or row.org_id != ORG or not row.active_key or row.invalidated_at:
        raise ParameterAuthorityError("PHENOLOGY_AUTHORITY_INACTIVE")
    try:
        recovered = recover(repository)
        payload = recovered["authority"]
        if (json.loads(row.payload_json) != payload or row.source_fingerprint != payload["content_hash"]
                or row.resource_id != payload["parameter_set_id"]
                or row.source_ref != payload["source_ref"] or row.source_version != payload["source_version"]
                or row.active_key != authorities.digest([ORG, KIND, row.resource_id])
                or row.confirmed_by != "system:existing-fixture-recovery"
                or row.confirmer_role != "controlled_test_import"):
            raise ParameterAuthorityError("PHENOLOGY_AUTHORITY_CONTENT_CHANGED")
    except (ParameterAuthorityError, ValueError) as exc:
        authorities._invalidate(db, row, "PHENOLOGY_SOURCE_OR_AUTHORITY_CHANGED", "system:source_revalidation")
        db.commit()
        raise ParameterAuthorityError("PHENOLOGY_AUTHORITY_INVALIDATED") from exc
    return recovered["request"]


def revoke(db, version: str) -> None:
    _isolated_session(db)
    row = db.get(SourceAuthority, version)
    if not row or row.org_id != ORG or row.kind != KIND or not row.active_key:
        raise ParameterAuthorityError("PHENOLOGY_AUTHORITY_INACTIVE")
    authorities._invalidate(db, row, "CONTROLLED_TEST_REVOKED", "system:controlled-runtime")
    db.commit()
