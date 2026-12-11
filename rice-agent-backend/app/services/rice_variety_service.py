from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Iterator

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import (
    RiceVariety,
    RiceVarietyAlias,
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyEvidenceLink,
    RiceVarietyImportBatch,
    RiceVarietyNameObservation,
    RiceVarietyRawRow,
    RiceVarietyRecordLink,
    RiceVarietyReviewDecision,
    RiceVarietySourceFile,
)
from app.db.session import get_session_factory


UNAPPROVED_WARNINGS = [
    "UNAPPROVED_VARIETY_PARAMETER",
    "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION",
]


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _iso(value: Any) -> str | None:
    return value.isoformat() if value is not None else None


def _get_variety(db: Session, variety_id: str, org_id: str) -> RiceVariety:
    item = db.scalar(
        select(RiceVariety).where(
            RiceVariety.variety_id == variety_id,
            RiceVariety.org_id == org_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="rice variety not found in current organization")
    return item


def _get_batch(db: Session, batch_id: str, org_id: str) -> RiceVarietyImportBatch:
    item = db.scalar(
        select(RiceVarietyImportBatch).where(
            RiceVarietyImportBatch.import_batch_id == batch_id,
            RiceVarietyImportBatch.org_id == org_id,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="rice variety import batch not found in current organization")
    return item


def _raw_values(details: dict[str, Any]) -> dict[str, Any]:
    return {key: value.get("raw_value") for key, value in details.items() if isinstance(value, dict)}


def _candidate_values(details: dict[str, Any]) -> dict[str, Any]:
    return {
        key: {
            field: value.get(field)
            for field in (
                "normalized_value", "min_value", "max_value", "unit", "parse_status",
                "parse_warnings", "conversion_formula", "qualifiers", "condition",
            )
            if field in value
        }
        for key, value in details.items()
        if isinstance(value, dict)
    }


def _version_value_envelope(version: Any) -> dict[str, Any]:
    details = _loads(version.value_details, {})
    approved = version.review_status == "APPROVED"
    return {
        "review_status": version.review_status,
        "candidate_values": _candidate_values(details),
        "approved_values": _candidate_values(details) if approved else {},
        "raw_values": _raw_values(details),
        "warnings": [] if approved else list(UNAPPROVED_WARNINGS),
        "not_for_automatic_numeric_recommendation": not approved,
    }


def list_varieties(
    db: Session,
    *,
    org_id: str,
    name: str | None = None,
    normalized_name: str | None = None,
    raw_name: str | None = None,
    alias_candidate: str | None = None,
    approval_number: str | None = None,
    production_trial_year: int | None = None,
    region: str | None = None,
    review_status: str | None = None,
    issue_type: str | None = None,
) -> dict[str, Any]:
    stmt = select(RiceVariety).where(RiceVariety.org_id == org_id)
    if name:
        stmt = stmt.where(RiceVariety.canonical_name.ilike(f"%{name}%"))
    if normalized_name:
        stmt = stmt.where(RiceVariety.normalized_name.ilike(f"%{normalized_name}%"))
    if review_status:
        stmt = stmt.where(RiceVariety.review_status == review_status)
    if raw_name:
        stmt = stmt.where(
            RiceVariety.variety_id.in_(
                select(RiceVarietyNameObservation.variety_id).where(
                    RiceVarietyNameObservation.raw_name.ilike(f"%{raw_name}%")
                )
            )
        )
    if alias_candidate:
        stmt = stmt.where(
            RiceVariety.variety_id.in_(
                select(RiceVarietyAlias.variety_id).where(
                    RiceVarietyAlias.alias_name.ilike(f"%{alias_candidate}%")
                )
            )
        )
    if approval_number:
        stmt = stmt.where(
            RiceVariety.variety_id.in_(
                select(RiceVarietyApproval.variety_id).where(
                    RiceVarietyApproval.approval_number.ilike(f"%{approval_number}%")
                )
            )
        )
    if production_trial_year is not None or region:
        cultivation = select(RiceVarietyCultivationParameterVersion.variety_id)
        if production_trial_year is not None:
            cultivation = cultivation.where(
                RiceVarietyCultivationParameterVersion.production_trial_year == production_trial_year
            )
        if region:
            cultivation = cultivation.where(
                or_(
                    RiceVarietyCultivationParameterVersion.region_raw.ilike(f"%{region}%"),
                    RiceVarietyCultivationParameterVersion.region_code_candidate.ilike(f"%{region}%"),
                )
            )
        stmt = stmt.where(RiceVariety.variety_id.in_(cultivation))
    if issue_type:
        stmt = stmt.where(
            RiceVariety.variety_id.in_(
                select(RiceVarietyDataIssue.variety_id).where(RiceVarietyDataIssue.issue_type == issue_type)
            )
        )
    items = list(db.scalars(stmt.order_by(RiceVariety.canonical_name)).all())
    return {
        "total": len(items),
        "items": [
            {
                "variety_id": item.variety_id,
                "canonical_name": item.canonical_name,
                "normalized_name": item.normalized_name,
                "variety_type": item.variety_type,
                "indica_japonica_type": item.indica_japonica_type,
                "hybrid_type": item.hybrid_type,
                "entity_status": item.entity_status,
                "review_status": item.review_status,
            }
            for item in items
        ],
    }


def get_variety_detail(db: Session, *, variety_id: str, org_id: str) -> dict[str, Any]:
    item = _get_variety(db, variety_id, org_id)
    observations = list(db.scalars(select(RiceVarietyNameObservation).where(RiceVarietyNameObservation.variety_id == variety_id)))
    aliases = list(db.scalars(select(RiceVarietyAlias).where(RiceVarietyAlias.variety_id == variety_id)))
    approvals = list(db.scalars(select(RiceVarietyApproval).where(RiceVarietyApproval.variety_id == variety_id)))
    return {
        "variety_id": item.variety_id,
        "canonical_name": item.canonical_name,
        "normalized_name": item.normalized_name,
        "variety_type": item.variety_type,
        "indica_japonica_type": item.indica_japonica_type,
        "hybrid_type": item.hybrid_type,
        "entity_status": item.entity_status,
        "review_status": item.review_status,
        "raw_name_observations": [
            {
                "raw_name": row.raw_name,
                "normalized_name": row.normalized_name,
                "match_status": row.match_status,
                "review_status": row.review_status,
            }
            for row in observations
        ],
        "alias_candidates": [
            {
                "alias_id": row.alias_id,
                "alias_name": row.alias_name,
                "alias_type": row.alias_type,
                "review_status": row.review_status,
                "source_raw_row_ids": _loads(row.source_raw_row_ids, []),
            }
            for row in aliases
        ],
        "approvals": [
            {
                "approval_id": row.approval_id,
                "approval_number": row.approval_number,
                "approval_year": row.approval_year,
                "approval_region": row.approval_region,
                "review_status": row.review_status,
                "source_raw_row_ids": _loads(row.source_raw_row_ids, []),
            }
            for row in approvals
        ],
    }


def get_characteristics(db: Session, *, variety_id: str, org_id: str) -> dict[str, Any]:
    _get_variety(db, variety_id, org_id)
    versions = list(db.scalars(select(RiceVarietyCharacteristicVersion).where(RiceVarietyCharacteristicVersion.variety_id == variety_id)))
    return {
        "variety_id": variety_id,
        "items": [
            {
                "characteristic_version_id": item.characteristic_version_id,
                "source_batch_id": item.source_batch_id,
                "quality_score": item.quality_score,
                "source_raw_row_ids": _loads(item.source_raw_row_ids, []),
                **_version_value_envelope(item),
            }
            for item in versions
        ],
    }


def get_cultivation_parameters(
    db: Session,
    *,
    variety_id: str,
    org_id: str,
    production_trial_year: int | None = None,
    region: str | None = None,
    review_status: str | None = None,
) -> dict[str, Any]:
    _get_variety(db, variety_id, org_id)
    stmt = select(RiceVarietyCultivationParameterVersion).where(
        RiceVarietyCultivationParameterVersion.variety_id == variety_id
    )
    if production_trial_year is not None:
        stmt = stmt.where(RiceVarietyCultivationParameterVersion.production_trial_year == production_trial_year)
    if region:
        stmt = stmt.where(RiceVarietyCultivationParameterVersion.region_raw.ilike(f"%{region}%"))
    if review_status:
        stmt = stmt.where(RiceVarietyCultivationParameterVersion.review_status == review_status)
    versions = list(db.scalars(stmt.order_by(RiceVarietyCultivationParameterVersion.production_trial_year)))
    return {
        "variety_id": variety_id,
        "items": [
            {
                "parameter_version_id": item.parameter_version_id,
                "source_batch_id": item.source_batch_id,
                "production_trial_year": item.production_trial_year,
                "region_raw": item.region_raw,
                "region_code_candidate": item.region_code_candidate,
                "quality_score": item.quality_score,
                "source_raw_row_ids": _loads(item.source_raw_row_ids, []),
                "condition_branches": _loads(item.condition_branches, []),
                **_version_value_envelope(item),
            }
            for item in versions
        ],
    }


def get_variety_history(db: Session, *, variety_id: str, org_id: str) -> dict[str, Any]:
    _get_variety(db, variety_id, org_id)
    events: list[dict[str, Any]] = []
    for model, event_type, id_name in (
        (RiceVarietyCharacteristicVersion, "CHARACTERISTIC_VERSION", "characteristic_version_id"),
        (RiceVarietyCultivationParameterVersion, "CULTIVATION_PARAMETER_VERSION", "parameter_version_id"),
        (RiceVarietyApproval, "APPROVAL_OBSERVATION", "approval_id"),
    ):
        for item in db.scalars(select(model).where(model.variety_id == variety_id)):
            events.append({
                "event_type": event_type,
                "record_id": getattr(item, id_name),
                "review_status": item.review_status,
                "created_at": _iso(item.created_at),
            })
    return {"variety_id": variety_id, "events": sorted(events, key=lambda row: row["created_at"] or "")}


def get_import_batch(db: Session, *, batch_id: str, org_id: str) -> dict[str, Any]:
    batch = _get_batch(db, batch_id, org_id)
    files = list(db.scalars(select(RiceVarietySourceFile).where(RiceVarietySourceFile.import_batch_id == batch_id)))
    return {
        "import_batch_id": batch.import_batch_id,
        "batch_code": batch.batch_code,
        "dataset_type": batch.dataset_type,
        "crop": batch.crop,
        "region": batch.region,
        "source_origin_status": batch.source_origin_status,
        "provenance_status": batch.provenance_status,
        "usage_rights": batch.usage_rights,
        "characteristics_file_sha256": batch.characteristics_file_sha256,
        "cultivation_file_sha256": batch.cultivation_file_sha256,
        "status": batch.status,
        "dry_run_summary": _loads(batch.dry_run_summary, {}),
        "import_summary": _loads(batch.import_summary, {}),
        "created_at": _iso(batch.created_at),
        "completed_at": _iso(batch.completed_at),
        "source_files": [
            {
                "source_file_id": item.source_file_id,
                "file_role": item.file_role,
                "original_file_name": item.original_file_name,
                "stored_reference": item.stored_reference,
                "file_sha256": item.file_sha256,
                "sheet_name": item.sheet_name,
                "row_count": item.row_count,
                "column_count": item.column_count,
                "header_snapshot": _loads(item.header_snapshot, []),
            }
            for item in files
        ],
    }


def list_batch_issues(
    db: Session,
    *,
    batch_id: str,
    org_id: str,
    issue_type: str | None = None,
    status: str | None = None,
) -> dict[str, Any]:
    _get_batch(db, batch_id, org_id)
    stmt = select(RiceVarietyDataIssue).where(RiceVarietyDataIssue.import_batch_id == batch_id)
    if issue_type:
        stmt = stmt.where(RiceVarietyDataIssue.issue_type == issue_type)
    if status:
        stmt = stmt.where(RiceVarietyDataIssue.status == status)
    items = list(db.scalars(stmt.order_by(RiceVarietyDataIssue.created_at, RiceVarietyDataIssue.issue_id)))
    return {
        "batch_id": batch_id,
        "total": len(items),
        "items": [
            {
                "issue_id": item.issue_id,
                "source_file_id": item.source_file_id,
                "source_raw_row_ids": _loads(item.source_raw_row_ids, []),
                "variety_id": item.variety_id,
                "issue_type": item.issue_type,
                "field_name": item.field_name,
                "raw_values": _loads(item.raw_values, []),
                "severity": item.severity,
                "status": item.status,
                "description": item.description,
                "recommended_action": item.recommended_action,
                "created_at": _iso(item.created_at),
                "resolved_at": _iso(item.resolved_at),
            }
            for item in items
        ],
    }


@contextmanager
def _session(existing: Session | None = None) -> Iterator[Session]:
    if existing is not None:
        yield existing
        return
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def build_variety_agent_context(
    *, variety_id: str, org_id: str, db: Session | None = None
) -> dict[str, Any]:
    with _session(db) as active_db:
        variety = _get_variety(active_db, variety_id, org_id)
        approvals = list(active_db.scalars(select(RiceVarietyApproval).where(RiceVarietyApproval.variety_id == variety_id)))
        characteristics = get_characteristics(active_db, variety_id=variety_id, org_id=org_id)
        cultivation = get_cultivation_parameters(active_db, variety_id=variety_id, org_id=org_id)
        from app.services.rice_variety_review_service import EVIDENCE_RANK, latest_decisions

        scoped = latest_decisions(active_db, variety_id=variety_id, org_id=org_id)
        approved = [item for item in scoped if item.decision == "APPROVED"]
        identity = next((item for item in approved if item.review_scope == "VARIETY_IDENTITY"), None)
        approval_decision = next(
            (item for item in approved if item.review_scope == "APPROVAL_METADATA"), None
        )
        approval_target = (
            active_db.get(RiceVarietyApproval, approval_decision.target_entity_id)
            if approval_decision
            else None
        )
        approval_revised = _loads(approval_decision.revised_value_json, {}) if approval_decision else {}
        approved_approval_number = (
            approval_revised.get("approval_number")
            or (approval_target.approval_number if approval_target else None)
        )
        descriptive_ids = {item.target_entity_id for item in approved if item.review_scope == "DESCRIPTIVE_CHARACTERISTICS"}
        numeric_ids = {item.target_entity_id for item in approved if item.review_scope == "AGRONOMIC_NUMERIC_QUERY"}
        default_ids = {item.target_entity_id for item in approved if item.review_scope == "CULTIVATION_ALGORITHM_DEFAULT" and EVIDENCE_RANK.get(item.evidence_status, -1) >= EVIDENCE_RANK["PAGE_VERIFIED"]}
        approved_descriptive = [item for item in characteristics["items"] if item["characteristic_version_id"] in descriptive_ids]
        approved_numeric = [item for item in cultivation["items"] if item["parameter_version_id"] in numeric_ids]
        algorithm_defaults = [item for item in approved_numeric if item["parameter_version_id"] in default_ids]
        linked_evidence = list(
            active_db.scalars(
                select(RiceVarietyEvidenceLink).where(
                    RiceVarietyEvidenceLink.variety_id == variety_id,
                    RiceVarietyEvidenceLink.org_id == org_id,
                )
            )
        )
        highest_evidence = max(
            (
                EVIDENCE_RANK.get(item.evidence_status, 0)
                for item in [*approved, *linked_evidence]
            ),
            default=0,
        )
        evidence_name = next((name for name, rank in EVIDENCE_RANK.items() if rank == highest_evidence), "NO_EVIDENCE")
        review_warnings = [] if algorithm_defaults else list(UNAPPROVED_WARNINGS)
        return {
            "variety_id": variety.variety_id,
            "canonical_name": variety.canonical_name,
            "approval_number": approved_approval_number,
            "candidate_approval_numbers": sorted({item.approval_number for item in approvals}),
            "candidate_characteristics": characteristics["items"],
            "candidate_cultivation_parameters": cultivation["items"],
            "review_status": "IDENTITY_APPROVED" if identity else variety.review_status,
            "source_batch_id": next(
                (
                    item["source_batch_id"]
                    for item in [*characteristics["items"], *cultivation["items"]]
                    if item.get("source_batch_id")
                ),
                None,
            ),
            "warnings": review_warnings,
            "approved_identity": ({"variety_id": variety.variety_id, "canonical_name": variety.canonical_name, "review_decision_id": identity.review_decision_id} if identity else None),
            "approved_approval_metadata": (
                {
                    "approval_id": approval_target.approval_id
                    if approval_target
                    else approval_decision.target_entity_id,
                    "approval_number": approved_approval_number,
                    "review_decision_id": approval_decision.review_decision_id,
                    "original_value": _loads(approval_decision.original_value_json, {}),
                    "revised_value": approval_revised,
                }
                if approval_decision
                else None
            ),
            "approved_descriptive_data": approved_descriptive,
            "candidate_numeric_parameters": cultivation["items"],
            "approved_numeric_parameters": approved_numeric,
            "algorithm_default_parameters": algorithm_defaults,
            "evidence_status": evidence_name,
            "review_warnings": review_warnings,
        }


def structured_variety_parameters_are_approved(payload: dict[str, Any]) -> bool:
    statuses: list[str] = []
    for key in ("varietyParameterReviewStatus", "variety_parameter_review_status"):
        if payload.get(key) is not None:
            statuses.append(str(payload[key]).upper())
    params = payload.get("varietyParams")
    if isinstance(params, dict):
        for key in ("review_status", "_review_status", "source_review_status"):
            if params.get(key) is not None:
                statuses.append(str(params[key]).upper())
    if not statuses:
        return True
    if not all(status == "APPROVED" for status in statuses):
        return False
    from app.services.rice_variety_review_service import algorithm_default_attestation_is_valid

    return algorithm_default_attestation_is_valid(payload)


def prepare_cultivation_variety_params(
    *, explicit_params: dict[str, Any] | None, structured_candidate: dict[str, Any] | None
) -> dict[str, Any] | None:
    """Explicit user input wins; only reviewed structured defaults may be consumed."""
    if explicit_params:
        return dict(explicit_params)
    if not structured_candidate:
        return None
    attestation = structured_candidate.get("review_attestation")
    if str(structured_candidate.get("review_status", "")).upper() != "APPROVED" or not isinstance(attestation, dict):
        return None
    from app.services.rice_variety_review_service import algorithm_default_attestation_is_valid

    if not algorithm_default_attestation_is_valid({"varietyParams": {"review_attestation": attestation}}):
        return None
    values = structured_candidate.get("approved_values")
    return dict(values) if isinstance(values, dict) else None
