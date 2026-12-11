from __future__ import annotations

import hashlib
import json
import re
import uuid
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    AgronomicRuleVersion,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgePage,
    RiceVariety,
    RiceVarietyAlias,
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyEvidenceLink,
    RiceVarietyImportBatch,
    RiceVarietyRawRow,
    RiceVarietyReviewBatch,
    RiceVarietyReviewDecision,
    User,
    utc_now,
)
from app.schemas.rice_variety_review import (
    RiceVarietyEvidenceStatus,
    RiceVarietyReviewDecisionCreate,
    RiceVarietyReviewScope,
)
from app.services.authorization_service import GOVERNANCE_ROLES


REVIEWER_ROLES = GOVERNANCE_ROLES
FIXTURE_MARKERS = {
    "ENGINEERING_REVIEW_FIXTURE",
    "NOT_REAL_VARIETY_APPROVAL",
    "NOT_PRODUCTION_DATA",
}
EVIDENCE_RANK = {
    "NO_EVIDENCE": 0,
    "EXCEL_ONLY": 1,
    "DOCUMENT_LINKED": 2,
    "PAGE_VERIFIED": 3,
    "EXPERT_CONFIRMED": 4,
}
EVIDENCE_STRENGTHS = {
    "DIRECT_EXPLICIT",
    "DIRECT_NUMERIC",
    "CONTEXTUAL_SUPPORT",
    "CONFLICTING_VALUE",
    "MULTIPLE_CONTEXT_VALUES",
}
EVIDENCE_AGGREGATION_TYPES = {
    "NARRATIVE_SUMMARY",
    "SINGLE_YEAR_TRIAL",
    "MULTI_YEAR_AVERAGE",
    "PRODUCTION_TRIAL",
    "UNKNOWN",
}
BLOCKING_ISSUES = {
    "CONFLICTING_SOURCE_ROWS",
    "SAME_NAME_MULTIPLE_APPROVAL_NUMBERS",
    "PLACEHOLDER_34",
    "YEAR_MISSING_NEEDS_REVIEW",
    "OCR_SUSPECTED_DAMAGED_TEXT",
}


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _get_variety(db: Session, variety_id: str, org_id: str) -> RiceVariety:
    variety = db.scalar(select(RiceVariety).where(RiceVariety.variety_id == variety_id, RiceVariety.org_id == org_id))
    if variety is None:
        raise HTTPException(status_code=404, detail="rice variety not found in current organization")
    return variety


def _target(db: Session, *, variety_id: str, org_id: str, target_type: str, target_id: str) -> Any:
    mapping = {
        "RICE_VARIETY": RiceVariety,
        "RICE_VARIETY_ALIAS": RiceVarietyAlias,
        "RICE_VARIETY_APPROVAL": RiceVarietyApproval,
        "RICE_VARIETY_CHARACTERISTIC_VERSION": RiceVarietyCharacteristicVersion,
        "RICE_VARIETY_CULTIVATION_PARAMETER_VERSION": RiceVarietyCultivationParameterVersion,
        "AGRONOMIC_RULE_VERSION": AgronomicRuleVersion,
    }
    model = mapping.get(target_type.upper())
    if model is None:
        raise HTTPException(status_code=422, detail="unsupported review target entity type")
    target = db.get(model, target_id)
    if target is None:
        raise HTTPException(status_code=404, detail="review target not found")
    if hasattr(target, "variety_id") and target.variety_id != variety_id:
        raise HTTPException(status_code=422, detail="review target does not belong to variety")
    if hasattr(target, "org_id") and target.org_id != org_id:
        raise HTTPException(status_code=404, detail="review target not found in current organization")
    if model is RiceVariety and target.variety_id != variety_id:
        raise HTTPException(status_code=422, detail="variety target mismatch")
    return target


def _validate_target_scope(target_type: str, scope: str) -> None:
    allowed = {
        "VARIETY_IDENTITY": {"RICE_VARIETY"},
        "VARIETY_ALIAS": {"RICE_VARIETY_ALIAS"},
        "APPROVAL_METADATA": {"RICE_VARIETY_APPROVAL"},
        "DESCRIPTIVE_CHARACTERISTICS": {"RICE_VARIETY_CHARACTERISTIC_VERSION"},
        "AGRONOMIC_NUMERIC_QUERY": {"RICE_VARIETY_CULTIVATION_PARAMETER_VERSION"},
        "CULTIVATION_ALGORITHM_DEFAULT": {"RICE_VARIETY_CULTIVATION_PARAMETER_VERSION"},
        "CONFLICT_RULE_INPUT": {"AGRONOMIC_RULE_VERSION"},
    }
    if target_type.upper() not in allowed[scope]:
        raise HTTPException(status_code=422, detail=f"target entity is invalid for {scope}")


def _validate_evidence(db: Session, *, org_id: str, payload: RiceVarietyReviewDecisionCreate) -> None:
    status = payload.evidence_status.value
    has_doc = bool(payload.source_document_id and payload.source_document_version_id)
    has_pages = payload.source_page_start is not None and payload.source_page_end is not None
    if status in {"DOCUMENT_LINKED", "PAGE_VERIFIED", "EXPERT_CONFIRMED"} and not has_doc:
        raise HTTPException(status_code=422, detail="document-linked evidence requires document and version")
    if status in {"PAGE_VERIFIED", "EXPERT_CONFIRMED"} and not has_pages:
        raise HTTPException(status_code=422, detail="page-verified evidence requires page range")
    if not has_doc:
        if any((payload.source_page_start, payload.source_page_end, payload.source_chunk_ids, payload.file_sha256)):
            raise HTTPException(status_code=422, detail="page, chunk and SHA evidence cannot exist without a document")
        return
    document = db.get(KnowledgeDocument, payload.source_document_id)
    version = db.get(KnowledgeDocumentVersion, payload.source_document_version_id)
    if not document or document.org_id != org_id:
        raise HTTPException(status_code=422, detail="source document is not valid for organization")
    if not version or version.document_id != document.document_id or version.org_id != org_id:
        raise HTTPException(status_code=422, detail="source document version does not match document")
    if payload.file_sha256 and payload.file_sha256.lower() != version.file_sha256.lower():
        raise HTTPException(status_code=422, detail="source file SHA does not match document version")
    if has_pages:
        if payload.source_page_start > payload.source_page_end:
            raise HTTPException(status_code=422, detail="source page range is reversed")
        page_numbers = set(db.scalars(select(KnowledgePage.page_number).where(
            KnowledgePage.document_version_id == version.version_id,
            KnowledgePage.page_number >= payload.source_page_start,
            KnowledgePage.page_number <= payload.source_page_end,
        )))
        expected = set(range(payload.source_page_start, payload.source_page_end + 1))
        if page_numbers != expected:
            raise HTTPException(status_code=422, detail="source page range is not present in document version")
    if payload.source_chunk_ids:
        chunks = list(db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.chunk_id.in_(payload.source_chunk_ids))))
        if len(chunks) != len(set(payload.source_chunk_ids)) or any(
            chunk.document_version_id != version.version_id
            or (has_pages and (chunk.page_start < payload.source_page_start or chunk.page_end > payload.source_page_end))
            for chunk in chunks
        ):
            raise HTTPException(status_code=422, detail="source chunks do not match the verified page evidence")


def _open_blockers(db: Session, variety_id: str) -> list[str]:
    return sorted(set(db.scalars(select(RiceVarietyDataIssue.issue_type).where(
        RiceVarietyDataIssue.variety_id == variety_id,
        RiceVarietyDataIssue.status != "RESOLVED",
        RiceVarietyDataIssue.issue_type.in_(BLOCKING_ISSUES),
    ))))


def latest_decisions(db: Session, *, variety_id: str, org_id: str) -> list[RiceVarietyReviewDecision]:
    rows = list(db.scalars(select(RiceVarietyReviewDecision).where(
        RiceVarietyReviewDecision.variety_id == variety_id,
        RiceVarietyReviewDecision.org_id == org_id,
        RiceVarietyReviewDecision.is_engineering_fixture.is_(False),
    ).order_by(RiceVarietyReviewDecision.created_at.desc(), RiceVarietyReviewDecision.review_decision_id.desc())))
    latest: dict[tuple[str, str, str], RiceVarietyReviewDecision] = {}
    for row in rows:
        latest.setdefault((row.target_entity_type, row.target_entity_id, row.review_scope), row)
    return list(latest.values())


def _latest_for_target(db: Session, *, org_id: str, target_type: str, target_id: str, scope: str) -> RiceVarietyReviewDecision | None:
    return db.scalar(select(RiceVarietyReviewDecision).where(
        RiceVarietyReviewDecision.org_id == org_id,
        RiceVarietyReviewDecision.target_entity_type == target_type,
        RiceVarietyReviewDecision.target_entity_id == target_id,
        RiceVarietyReviewDecision.review_scope == scope,
    ).order_by(RiceVarietyReviewDecision.created_at.desc(), RiceVarietyReviewDecision.review_decision_id.desc()))


def _validate_approval_gate(
    db: Session,
    *,
    org_id: str,
    variety_id: str,
    target: Any,
    payload: RiceVarietyReviewDecisionCreate,
) -> None:
    if payload.decision.value != "APPROVED":
        return
    scope = payload.review_scope.value
    blockers = _open_blockers(db, variety_id)
    if scope == "APPROVAL_METADATA":
        if not target.approval_number:
            raise HTTPException(status_code=422, detail="approval metadata requires approval number")
        if not _loads(target.source_raw_row_ids, []):
            raise HTTPException(status_code=422, detail="approval metadata requires original-row evidence")
        if "SAME_NAME_MULTIPLE_APPROVAL_NUMBERS" in blockers:
            raise HTTPException(status_code=409, detail="same-name multiple-approval ambiguity requires explicit resolution")
    elif scope == "DESCRIPTIVE_CHARACTERISTICS" and "OCR_SUSPECTED_DAMAGED_TEXT" in blockers:
        raise HTTPException(status_code=409, detail="OCR-suspected descriptive text cannot be approved")
    elif scope == "AGRONOMIC_NUMERIC_QUERY":
        if not _loads(target.source_raw_row_ids, []):
            raise HTTPException(status_code=422, detail="numeric query approval requires original-row evidence")
        if target.production_trial_year is None or not target.region_raw:
            raise HTTPException(status_code=422, detail="numeric query approval requires year and region")
        if blockers:
            raise HTTPException(status_code=409, detail=f"unresolved data issues block numeric approval: {','.join(blockers)}")
        if not payload.review_metadata.get("unit"):
            raise HTTPException(status_code=422, detail="numeric query approval requires an explicit unit")
    elif scope == "CULTIVATION_ALGORITHM_DEFAULT":
        if EVIDENCE_RANK[payload.evidence_status.value] < EVIDENCE_RANK["PAGE_VERIFIED"]:
            raise HTTPException(status_code=422, detail="Excel-only or document-only evidence cannot approve algorithm defaults")
        numeric = _latest_for_target(
            db,
            org_id=org_id,
            target_type="RICE_VARIETY_CULTIVATION_PARAMETER_VERSION",
            target_id=target.parameter_version_id,
            scope="AGRONOMIC_NUMERIC_QUERY",
        )
        if not numeric or numeric.decision != "APPROVED":
            raise HTTPException(status_code=409, detail="algorithm default requires prior numeric-query approval")
        if target.production_trial_year is None or not target.region_raw:
            raise HTTPException(status_code=422, detail="algorithm default requires explicit year and region")
        missing = [key for key in ("unit", "rate_basis", "planting_mode") if not payload.review_metadata.get(key)]
        if missing:
            raise HTTPException(status_code=422, detail=f"algorithm default metadata missing: {','.join(missing)}")
        if blockers:
            raise HTTPException(status_code=409, detail=f"unresolved conflicts/issues block algorithm defaults: {','.join(blockers)}")
        if payload.is_engineering_fixture:
            rule_id = payload.review_metadata.get("agronomic_rule_version_id")
            rule = db.get(AgronomicRuleVersion, rule_id) if rule_id else None
            if not rule or rule.org_id != org_id or rule.review_status != "APPROVED" or not rule.source_document_id or not rule.source_page_start:
                raise HTTPException(status_code=422, detail="engineering fixture algorithm default requires an approved evidence-backed agronomic rule")
    elif scope == "CONFLICT_RULE_INPUT":
        if target.review_status != "APPROVED" or not target.source_document_id or not target.source_page_start:
            raise HTTPException(status_code=422, detail="conflict input requires an approved versioned rule with page evidence")


def create_review_decision(
    db: Session,
    *,
    variety_id: str,
    org_id: str,
    reviewer_id: str,
    reviewer_role: str,
    payload: RiceVarietyReviewDecisionCreate,
) -> dict[str, Any]:
    if reviewer_role not in REVIEWER_ROLES:
        raise HTTPException(status_code=403, detail="scoped variety review requires organization administrator")
    if payload.actor_type.upper() != "HUMAN" or reviewer_id.lower().startswith(("llm", "agent", "model")):
        raise HTTPException(status_code=403, detail="LLM or automated actors cannot approve variety data")
    if payload.is_engineering_fixture and not FIXTURE_MARKERS.issubset(set(payload.engineering_fixture_markers)):
        raise HTTPException(status_code=422, detail="engineering fixture requires all non-production markers")
    _get_variety(db, variety_id, org_id)
    scope = payload.review_scope.value
    target_type = payload.target_entity_type.upper()
    _validate_target_scope(target_type, scope)
    target = _target(db, variety_id=variety_id, org_id=org_id, target_type=target_type, target_id=payload.target_entity_id)
    if payload.review_batch_id:
        batch = db.get(RiceVarietyReviewBatch, payload.review_batch_id)
        if not batch or batch.org_id != org_id:
            raise HTTPException(status_code=422, detail="review batch is not valid for organization")
    _validate_evidence(db, org_id=org_id, payload=payload)
    _validate_approval_gate(db, org_id=org_id, variety_id=variety_id, target=target, payload=payload)
    previous = _latest_for_target(db, org_id=org_id, target_type=target_type, target_id=payload.target_entity_id, scope=scope)
    inferred_source_rows = _loads(getattr(target, "source_raw_row_ids", "[]"), [])
    source_raw_row_ids = payload.source_raw_row_ids or inferred_source_rows
    link = RiceVarietyEvidenceLink(
        evidence_link_id=_new_id("rv_evidence"), org_id=org_id, variety_id=variety_id,
        target_entity_type=target_type, target_entity_id=payload.target_entity_id,
        review_scope=scope,
        evidence_status=payload.evidence_status.value, source_raw_row_ids=_dump(source_raw_row_ids),
        source_document_id=payload.source_document_id, source_document_version_id=payload.source_document_version_id,
        source_page_start=payload.source_page_start, source_page_end=payload.source_page_end,
        source_chunk_ids=_dump(payload.source_chunk_ids), file_sha256=payload.file_sha256,
        citation_label=payload.citation_label, evidence_details_json="[]", created_by=reviewer_id,
    )
    decision = RiceVarietyReviewDecision(
        review_decision_id=_new_id("rv_review"), org_id=org_id, review_batch_id=payload.review_batch_id,
        variety_id=variety_id, target_entity_type=target_type, target_entity_id=payload.target_entity_id,
        review_scope=scope, decision=payload.decision.value, reviewer_id=reviewer_id, reviewed_at=utc_now(),
        review_comment=payload.review_comment, evidence_status=payload.evidence_status.value,
        evidence_link_id=link.evidence_link_id, source_document_id=payload.source_document_id,
        source_document_version_id=payload.source_document_version_id, source_page_start=payload.source_page_start,
        source_page_end=payload.source_page_end, source_chunk_ids=_dump(payload.source_chunk_ids),
        effective_from=payload.effective_from, effective_to=payload.effective_to,
        original_value_json=_dump(payload.original_value), revised_value_json=_dump(payload.revised_value),
        revised_unit=payload.revised_unit, review_metadata_json=_dump(payload.review_metadata),
        supersedes_review_decision_id=previous.review_decision_id if previous else None,
        is_engineering_fixture=payload.is_engineering_fixture,
    )
    db.add_all([link, decision])
    db.commit()
    return serialize_decision(decision)


def serialize_decision(item: RiceVarietyReviewDecision) -> dict[str, Any]:
    return {
        "review_decision_id": item.review_decision_id, "review_batch_id": item.review_batch_id,
        "variety_id": item.variety_id,
        "target_entity_type": item.target_entity_type, "target_entity_id": item.target_entity_id,
        "review_scope": item.review_scope, "decision": item.decision, "reviewer_id": item.reviewer_id,
        "reviewed_at": item.reviewed_at.isoformat(), "review_comment": item.review_comment,
        "evidence_status": item.evidence_status, "evidence_link_id": item.evidence_link_id,
        "source_document_id": item.source_document_id,
        "source_document_version_id": item.source_document_version_id,
        "source_page_start": item.source_page_start,
        "source_page_end": item.source_page_end,
        "source_chunk_ids": _loads(item.source_chunk_ids, []),
        "original_value": _loads(item.original_value_json, {}),
        "revised_value": _loads(item.revised_value_json, {}),
        "review_metadata": _loads(item.review_metadata_json, {}),
        "supersedes_review_decision_id": item.supersedes_review_decision_id,
        "is_engineering_fixture": item.is_engineering_fixture,
    }


def list_review_batches(db: Session, *, org_id: str) -> dict[str, Any]:
    items = list(db.scalars(select(RiceVarietyReviewBatch).where(RiceVarietyReviewBatch.org_id == org_id).order_by(RiceVarietyReviewBatch.created_at.desc())))
    return {"items": [serialize_batch(item) for item in items], "total": len(items)}


def serialize_batch(item: RiceVarietyReviewBatch) -> dict[str, Any]:
    return {
        "review_batch_id": item.review_batch_id, "import_batch_id": item.import_batch_id,
        "batch_code": item.batch_code, "title": item.title, "status": item.status,
        "selection_policy": _loads(item.selection_policy_json, {}), "shortlist": _loads(item.shortlist_json, []),
        "excluded_high_risk": _loads(item.excluded_high_risk_json, []), "statistics": _loads(item.statistics_json, {}),
        "created_by": item.created_by, "created_at": item.created_at.isoformat(),
        "completed_at": item.completed_at.isoformat() if item.completed_at else None,
    }


def get_review_batch(db: Session, *, batch_id: str, org_id: str) -> dict[str, Any]:
    item = db.scalar(select(RiceVarietyReviewBatch).where(RiceVarietyReviewBatch.review_batch_id == batch_id, RiceVarietyReviewBatch.org_id == org_id))
    if item is None:
        raise HTTPException(status_code=404, detail="rice variety review batch not found")
    return serialize_batch(item)


def get_review_status(db: Session, *, variety_id: str, org_id: str) -> dict[str, Any]:
    variety = _get_variety(db, variety_id, org_id)
    decisions = latest_decisions(db, variety_id=variety_id, org_id=org_id)
    by_scope = {scope.value: {"decision": "PENDING", "evidence_status": "NO_EVIDENCE"} for scope in RiceVarietyReviewScope}
    for item in decisions:
        by_scope[item.review_scope] = serialize_decision(item)
    approved = [item for item in decisions if item.decision == "APPROVED"]
    identity = next((item for item in approved if item.review_scope == "VARIETY_IDENTITY"), None)
    approval_decision = next((item for item in approved if item.review_scope == "APPROVAL_METADATA"), None)
    approval_target = db.get(RiceVarietyApproval, approval_decision.target_entity_id) if approval_decision else None
    approval_revised = _loads(approval_decision.revised_value_json, {}) if approval_decision else {}
    characteristics = list(
        db.scalars(
            select(RiceVarietyCharacteristicVersion).where(
                RiceVarietyCharacteristicVersion.variety_id == variety_id
            )
        )
    )
    cultivation = list(
        db.scalars(
            select(RiceVarietyCultivationParameterVersion).where(
                RiceVarietyCultivationParameterVersion.variety_id == variety_id
            )
        )
    )
    open_issues = list(
        db.scalars(
            select(RiceVarietyDataIssue).where(
                RiceVarietyDataIssue.variety_id == variety_id,
                RiceVarietyDataIssue.status != "RESOLVED",
            )
        )
    )
    evidence_links = list(
        db.scalars(
            select(RiceVarietyEvidenceLink).where(
                RiceVarietyEvidenceLink.variety_id == variety_id,
                RiceVarietyEvidenceLink.org_id == org_id,
            )
        )
    )
    multiple_contexts: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for link in evidence_links:
        for detail in _loads(link.evidence_details_json, []):
            if str(detail.get("evidence_strength", "")).upper() != "MULTIPLE_CONTEXT_VALUES":
                continue
            field_name = str(detail.get("field_name") or "")
            if not field_name:
                continue
            multiple_contexts[field_name].append(
                {
                    key: detail.get(key)
                    for key in ("value_context", "year", "source_section", "aggregation_type", "page_number", "chunk_id")
                    if detail.get(key) not in (None, "")
                }
            )
    conflicting_fields = [
        {
            "field_name": issue.field_name,
            "issue_type": issue.issue_type,
            "status": issue.status,
            "raw_values": _loads(issue.raw_values, []),
        }
        for issue in open_issues
        if issue.issue_type == "CONFLICTING_SOURCE_ROWS"
    ]
    descriptive_ids = sorted(
        item.target_entity_id for item in approved if item.review_scope == "DESCRIPTIVE_CHARACTERISTICS"
    )
    numeric_ids = sorted(
        item.target_entity_id for item in approved if item.review_scope == "AGRONOMIC_NUMERIC_QUERY"
    )
    default_ids = sorted(
        item.target_entity_id for item in approved if item.review_scope == "CULTIVATION_ALGORITHM_DEFAULT"
    )
    return {
        "variety_id": variety.variety_id,
        "canonical_name": variety.canonical_name,
        "review_scopes": by_scope,
        "blockers": _open_blockers(db, variety_id),
        "approved_identity": (
            {
                "variety_id": variety.variety_id,
                "canonical_name": variety.canonical_name,
                "review_decision_id": identity.review_decision_id,
            }
            if identity
            else None
        ),
        "approved_approval_metadata": (
            {
                "approval_id": approval_target.approval_id if approval_target else approval_decision.target_entity_id,
                "approval_number": approval_revised.get("approval_number")
                or (approval_target.approval_number if approval_target else None),
                "review_decision_id": approval_decision.review_decision_id,
                "original_value": _loads(approval_decision.original_value_json, {}),
                "revised_value": approval_revised,
            }
            if approval_decision
            else None
        ),
        "approved_descriptive_fields": descriptive_ids,
        "approved_numeric_fields": numeric_ids,
        "candidate_fields": {
            "descriptive": [
                {
                    "characteristic_version_id": item.characteristic_version_id,
                    "review_status": item.review_status,
                }
                for item in characteristics
            ],
            "numeric": [
                {
                    "parameter_version_id": item.parameter_version_id,
                    "review_status": item.review_status,
                }
                for item in cultivation
            ],
        },
        "conflicting_fields": conflicting_fields,
        "multiple_context_fields": [
            {
                "field_name": field_name,
                "status": "SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS",
                "contexts": contexts,
            }
            for field_name, contexts in sorted(multiple_contexts.items())
        ],
        "needs_more_evidence": [
            {"field_name": item["field_name"], "status": "NEEDS_MORE_EVIDENCE"}
            for item in conflicting_fields
        ],
        "algorithm_default_parameters": default_ids,
    }


def get_evidence(db: Session, *, variety_id: str, org_id: str) -> dict[str, Any]:
    _get_variety(db, variety_id, org_id)
    items = list(db.scalars(select(RiceVarietyEvidenceLink).where(RiceVarietyEvidenceLink.variety_id == variety_id, RiceVarietyEvidenceLink.org_id == org_id).order_by(RiceVarietyEvidenceLink.created_at.desc())))
    return {"variety_id": variety_id, "items": [serialize_evidence_link(item) for item in items], "total": len(items)}


def serialize_evidence_link(item: RiceVarietyEvidenceLink) -> dict[str, Any]:
    return {
        "evidence_link_id": item.evidence_link_id,
        "target_entity_type": item.target_entity_type,
        "target_entity_id": item.target_entity_id,
        "review_scope": item.review_scope,
        "evidence_status": item.evidence_status,
        "source_raw_row_ids": _loads(item.source_raw_row_ids, []),
        "source_document_id": item.source_document_id,
        "source_document_version_id": item.source_document_version_id,
        "source_page_start": item.source_page_start,
        "source_page_end": item.source_page_end,
        "source_chunk_ids": _loads(item.source_chunk_ids, []),
        "file_sha256": item.file_sha256,
        "citation_label": item.citation_label,
        "evidence_details": _loads(item.evidence_details_json, []),
        "created_by": item.created_by,
    }


def register_page_verified_evidence_link(
    db: Session,
    *,
    org_id: str,
    variety_id: str,
    target_entity_type: str,
    target_entity_id: str,
    review_scope: str,
    source_document_id: str,
    source_document_version_id: str,
    file_sha256: str,
    evidence_details: list[dict[str, Any]],
    created_by: str,
    source_raw_row_ids: list[str] | None = None,
) -> dict[str, Any]:
    """Register page evidence without creating or implying a review decision."""

    _get_variety(db, variety_id, org_id)
    target_type = target_entity_type.upper()
    scope = review_scope.upper()
    if scope not in {item.value for item in RiceVarietyReviewScope}:
        raise HTTPException(status_code=422, detail="unsupported review scope")
    _validate_target_scope(target_type, scope)
    target = _target(
        db,
        variety_id=variety_id,
        org_id=org_id,
        target_type=target_type,
        target_id=target_entity_id,
    )
    document = db.get(KnowledgeDocument, source_document_id)
    version = db.get(KnowledgeDocumentVersion, source_document_version_id)
    if not document or document.org_id != org_id:
        raise HTTPException(status_code=422, detail="source document is not valid for organization")
    if not version or version.document_id != document.document_id or version.org_id != org_id:
        raise HTTPException(status_code=422, detail="source document version does not match document")
    if file_sha256.lower() != version.file_sha256.lower():
        raise HTTPException(status_code=422, detail="source file SHA does not match document version")
    if not evidence_details:
        raise HTTPException(status_code=422, detail="page-verified evidence requires evidence details")

    pages: set[int] = set()
    chunk_ids: set[str] = set()
    normalized_details: list[dict[str, Any]] = []
    requested_pages = {int(detail.get("page_number") or 0) for detail in evidence_details}
    requested_chunk_ids = {str(detail.get("chunk_id") or "") for detail in evidence_details}
    page_by_number = {
        page.page_number: page
        for page in db.scalars(
            select(KnowledgePage).where(
                KnowledgePage.document_version_id == source_document_version_id,
                KnowledgePage.page_number.in_(requested_pages),
            )
        )
    }
    chunk_by_id = {
        chunk.chunk_id: chunk
        for chunk in db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.chunk_id.in_(requested_chunk_ids)))
    }
    for detail in evidence_details:
        detail_document_id = str(detail.get("document_id") or "")
        detail_version_id = str(detail.get("document_version_id") or "")
        chunk_id = str(detail.get("chunk_id") or "")
        page_number = int(detail.get("page_number") or 0)
        supporting_hash = str(detail.get("supporting_text_hash") or "").lower()
        strength = str(detail.get("evidence_strength") or "").upper()
        citation_label = str(detail.get("citation_label") or "")
        if detail_document_id != source_document_id or detail_version_id != source_document_version_id:
            raise HTTPException(status_code=422, detail="evidence detail document/version mismatch")
        if page_number < 1 or not re.fullmatch(r"[0-9a-f]{64}", supporting_hash):
            raise HTTPException(status_code=422, detail="evidence detail page/hash is invalid")
        if strength not in EVIDENCE_STRENGTHS:
            raise HTTPException(status_code=422, detail="unsupported evidence strength")
        if not citation_label or re.search(r"(?:[A-Za-z]:\\\\|/home/|/tmp/)", citation_label):
            raise HTTPException(status_code=422, detail="citation label is missing or exposes a local path")
        page = page_by_number.get(page_number)
        chunk = chunk_by_id.get(chunk_id)
        if not page or not chunk or chunk.document_version_id != source_document_version_id:
            raise HTTPException(status_code=422, detail="evidence detail page/chunk is not retained")
        if not (chunk.page_start <= page_number <= chunk.page_end):
            raise HTTPException(status_code=422, detail="evidence detail chunk does not cover page")
        pages.add(page_number)
        chunk_ids.add(chunk_id)
        aggregation_type = str(detail.get("aggregation_type") or "").upper()
        if aggregation_type and aggregation_type not in EVIDENCE_AGGREGATION_TYPES:
            raise HTTPException(status_code=422, detail="unsupported evidence aggregation type")
        normalized_detail = {
                "document_id": source_document_id,
                "document_version_id": source_document_version_id,
                "page_number": page_number,
                "chunk_id": chunk_id,
                "citation_label": citation_label,
                "supporting_text_hash": supporting_hash,
                "evidence_strength": strength,
                "field_name": str(detail.get("field_name") or ""),
            }
        for optional_key in (
            "value_context",
            "year",
            "source_section",
            "comparison_status",
            "manual_review_required",
            "difference",
            "conditions",
            "rate_basis",
        ):
            optional_value = detail.get(optional_key)
            if optional_value not in (None, ""):
                normalized_detail[optional_key] = optional_value
        if aggregation_type:
            normalized_detail["aggregation_type"] = aggregation_type
        normalized_details.append(normalized_detail)

    stable_material = "|".join(
        [org_id, variety_id, target_type, target_entity_id, scope, source_document_version_id]
    )
    evidence_link_id = f"rv_evidence_{hashlib.sha256(stable_material.encode('utf-8')).hexdigest()[:32]}"
    item = db.get(RiceVarietyEvidenceLink, evidence_link_id)
    if item is None:
        item = RiceVarietyEvidenceLink(
            evidence_link_id=evidence_link_id,
            org_id=org_id,
            variety_id=variety_id,
            target_entity_type=target_type,
            target_entity_id=target_entity_id,
            created_by=created_by,
        )
        db.add(item)
    inferred_rows = _loads(getattr(target, "source_raw_row_ids", "[]"), [])
    item.review_scope = scope
    item.evidence_status = "PAGE_VERIFIED"
    item.source_raw_row_ids = _dump(source_raw_row_ids if source_raw_row_ids is not None else inferred_rows)
    item.source_document_id = source_document_id
    item.source_document_version_id = source_document_version_id
    item.source_page_start = min(pages)
    item.source_page_end = max(pages)
    item.source_chunk_ids = _dump(sorted(chunk_ids))
    item.file_sha256 = file_sha256.lower()
    labels = list(dict.fromkeys(detail["citation_label"] for detail in normalized_details))
    item.citation_label = "；".join(labels)[:500]
    item.evidence_details_json = _dump(normalized_details)
    db.commit()
    db.refresh(item)
    return serialize_evidence_link(item)


def review_statistics(db: Session, *, org_id: str) -> dict[str, int]:
    total = db.scalar(select(func.count()).select_from(RiceVariety).where(RiceVariety.org_id == org_id)) or 0
    scope_sets: dict[str, set[str]] = defaultdict(set)
    rejected: set[str] = set()
    needs: set[str] = set()
    for item in list(db.scalars(select(RiceVarietyReviewDecision).where(
        RiceVarietyReviewDecision.org_id == org_id, RiceVarietyReviewDecision.is_engineering_fixture.is_(False)
    ))):
        if item.decision == "APPROVED": scope_sets[item.review_scope].add(item.variety_id)
        elif item.decision == "REJECTED": rejected.add(item.variety_id)
        elif item.decision == "NEEDS_MORE_EVIDENCE": needs.add(item.variety_id)
    reviewed = set().union(*scope_sets.values(), rejected, needs)
    conflict_blocked = db.scalar(select(func.count(func.distinct(RiceVarietyDataIssue.variety_id))).join(
        RiceVariety, RiceVariety.variety_id == RiceVarietyDataIssue.variety_id
    ).where(
        RiceVariety.org_id == org_id, RiceVarietyDataIssue.issue_type == "CONFLICTING_SOURCE_ROWS", RiceVarietyDataIssue.status != "RESOLVED"
    )) or 0
    return {
        "total_varieties": total,
        "identity_reviewed": len(scope_sets["VARIETY_IDENTITY"]),
        "approval_metadata_reviewed": len(scope_sets["APPROVAL_METADATA"]),
        "descriptive_reviewed": len(scope_sets["DESCRIPTIVE_CHARACTERISTICS"]),
        "numeric_query_approved": len(scope_sets["AGRONOMIC_NUMERIC_QUERY"]),
        "algorithm_default_approved": len(scope_sets["CULTIVATION_ALGORITHM_DEFAULT"]),
        "needs_more_evidence": len(needs), "rejected": len(rejected),
        "conflict_blocked": conflict_blocked, "unreviewed": max(0, total - len(reviewed)),
    }


def algorithm_default_attestation_is_valid(payload: dict[str, Any]) -> bool:
    params = payload.get("varietyParams") if isinstance(payload.get("varietyParams"), dict) else {}
    attestation = payload.get("varietyReviewAttestation") or params.get("review_attestation")
    if not isinstance(attestation, dict):
        return False
    return (
        attestation.get("review_scope") == "CULTIVATION_ALGORITHM_DEFAULT"
        and attestation.get("decision") == "APPROVED"
        and EVIDENCE_RANK.get(str(attestation.get("evidence_status")), -1) >= EVIDENCE_RANK["PAGE_VERIFIED"]
        and bool(attestation.get("review_decision_id"))
        and int(attestation.get("unresolved_conflict_count", 1)) == 0
        and all(attestation.get(key) not in (None, "") for key in ("production_trial_year", "region", "unit", "rate_basis", "planting_mode"))
    )


def structured_review_decision_id(payload: dict[str, Any]) -> str | None:
    params = payload.get("varietyParams") if isinstance(payload.get("varietyParams"), dict) else {}
    attestation = payload.get("varietyReviewAttestation") or params.get("review_attestation")
    return str(attestation.get("review_decision_id")) if isinstance(attestation, dict) and attestation.get("review_decision_id") else None


def validate_persisted_algorithm_default(db: Session, *, org_id: str, decision_id: str) -> bool:
    item = db.get(RiceVarietyReviewDecision, decision_id)
    return bool(item and item.org_id == org_id and not item.is_engineering_fixture and item.review_scope == "CULTIVATION_ALGORITHM_DEFAULT" and item.decision == "APPROVED" and EVIDENCE_RANK.get(item.evidence_status, -1) >= EVIDENCE_RANK["PAGE_VERIFIED"])


def _dry_run_legacy_review_workbook(db: Session, *, workbook_path: str | Path, org_id: str) -> dict[str, Any]:
    from openpyxl import load_workbook

    path = Path(workbook_path)
    wb = load_workbook(path, read_only=True, data_only=False)
    if "审核决策录入" not in wb.sheetnames:
        return {"status": "INVALID", "errors": ["missing 审核决策录入 sheet"], "validated_decisions": 0, "expected_writes": 0}
    ws = wb["审核决策录入"]
    headers = {str(cell.value).strip(): idx for idx, cell in enumerate(ws[4], 1) if cell.value is not None}
    required = {"variety_id", "reviewer_id", "review_evidence_status", "identity_decision", "algorithm_default_decision"}
    errors = [] if required.issubset(headers) else [f"missing columns: {','.join(sorted(required - set(headers)))}"]
    scope_columns = {
        "identity_decision": "VARIETY_IDENTITY", "approval_metadata_decision": "APPROVAL_METADATA",
        "descriptive_characteristics_decision": "DESCRIPTIVE_CHARACTERISTICS",
        "numeric_query_decision": "AGRONOMIC_NUMERIC_QUERY", "algorithm_default_decision": "CULTIVATION_ALGORITHM_DEFAULT",
    }
    valid_decisions = {"PENDING", "APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE", "SUPERSEDED"}
    target_columns = {
        "VARIETY_IDENTITY": ("RICE_VARIETY", "variety_id"),
        "APPROVAL_METADATA": ("RICE_VARIETY_APPROVAL", "approval_id"),
        "DESCRIPTIVE_CHARACTERISTICS": ("RICE_VARIETY_CHARACTERISTIC_VERSION", "characteristic_version_id"),
        "AGRONOMIC_NUMERIC_QUERY": ("RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", "cultivation_parameter_version_id"),
        "CULTIVATION_ALGORITHM_DEFAULT": ("RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", "cultivation_parameter_version_id"),
    }
    pdf_evidence: dict[str, dict[str, Any]] = {}
    if "PDF来源待关联" in wb.sheetnames:
        pdf_ws = wb["PDF来源待关联"]
        pdf_headers = {str(cell.value).strip(): idx for idx, cell in enumerate(pdf_ws[4]) if cell.value is not None}
        for pdf_row in pdf_ws.iter_rows(min_row=5, values_only=True):
            def pdf_value(name: str) -> Any:
                index = pdf_headers.get(name, -1)
                return pdf_row[index] if 0 <= index < len(pdf_row) else None
            if pdf_value("variety_id"):
                pdf_evidence[str(pdf_value("variety_id"))] = {
                    "source_document_id": pdf_value("source_document_id"),
                    "source_document_version_id": pdf_value("source_document_version_id"),
                    "source_page_start": pdf_value("source_page_start"),
                    "source_page_end": pdf_value("source_page_end"),
                    "source_chunk_ids": [value.strip() for value in str(pdf_value("source_chunk_ids") or "").split(",") if value.strip()],
                    "file_sha256": pdf_value("file_sha256"),
                    "citation_label": pdf_value("citation_label"),
                }
    seen: set[tuple[str, str]] = set()
    validated = 0
    planned = []
    if not errors:
        for row_number, row in enumerate(ws.iter_rows(min_row=5, values_only=True), 5):
            def cell_value(column_name: str) -> Any:
                index = headers[column_name] - 1
                return row[index] if index < len(row) else None

            variety_id = cell_value("variety_id")
            if not variety_id:
                continue
            if db.scalar(select(RiceVariety.variety_id).where(RiceVariety.variety_id == str(variety_id), RiceVariety.org_id == org_id)) is None:
                errors.append(f"row {row_number}: unknown variety_id")
                continue
            for column, scope in scope_columns.items():
                if column not in headers:
                    continue
                raw_decision = cell_value(column)
                if raw_decision in (None, ""):
                    continue
                decision = str(raw_decision).strip().upper()
                reviewer = cell_value("reviewer_id")
                evidence = cell_value("review_evidence_status")
                if decision not in valid_decisions:
                    errors.append(f"row {row_number}: invalid decision for {scope}")
                if not reviewer:
                    errors.append(f"row {row_number}: reviewer_id is required")
                elif db.scalar(select(User.id).where(User.id == str(reviewer), User.org_id == org_id)) is None:
                    errors.append(f"row {row_number}: reviewer is not in organization")
                if evidence not in {item.value for item in RiceVarietyEvidenceStatus}:
                    errors.append(f"row {row_number}: invalid evidence status")
                if (str(variety_id), scope) in seen:
                    errors.append(f"row {row_number}: duplicate scope decision")
                seen.add((str(variety_id), scope))
                target_type, target_column = target_columns[scope]
                target_id = cell_value(target_column)
                if not target_id:
                    errors.append(f"row {row_number}: {target_column} is required for {scope}")
                elif decision in valid_decisions and evidence in {item.value for item in RiceVarietyEvidenceStatus}:
                    source = pdf_evidence.get(str(variety_id), {})
                    revised: dict[str, Any] = {}
                    if cell_value("corrected_canonical_name") not in (None, ""):
                        revised["canonical_name"] = cell_value("corrected_canonical_name")
                    if cell_value("corrected_value") not in (None, ""):
                        revised["value"] = cell_value("corrected_value")
                    metadata = {"unit": cell_value("corrected_unit")}
                    try:
                        candidate = RiceVarietyReviewDecisionCreate(
                            target_entity_type=target_type, target_entity_id=str(target_id), review_scope=scope,
                            decision=decision, review_comment=cell_value("review_comment"), evidence_status=str(evidence),
                            source_document_id=source.get("source_document_id"),
                            source_document_version_id=source.get("source_document_version_id"),
                            source_page_start=source.get("source_page_start"), source_page_end=source.get("source_page_end"),
                            source_chunk_ids=source.get("source_chunk_ids", []), file_sha256=source.get("file_sha256"),
                            citation_label=source.get("citation_label"), revised_value=revised,
                            revised_unit=cell_value("corrected_unit"), review_metadata=metadata,
                        )
                        target = _target(db, variety_id=str(variety_id), org_id=org_id, target_type=target_type, target_id=str(target_id))
                        _validate_target_scope(target_type, scope)
                        _validate_evidence(db, org_id=org_id, payload=candidate)
                        _validate_approval_gate(db, org_id=org_id, variety_id=str(variety_id), target=target, payload=candidate)
                    except Exception as exc:
                        detail = getattr(exc, "detail", str(exc))
                        errors.append(f"row {row_number}: {detail}")
                validated += 1
                planned.append({"row": row_number, "variety_id": str(variety_id), "target_entity_type": target_type, "target_entity_id": str(target_id or ""), "scope": scope, "decision": decision, "source_rows_unchanged": True, "creates_new_version": True})
    return {
        "status": "READY" if validated and not errors else ("NO_DECISIONS" if not validated and not errors else "INVALID"),
        "workbook": path.name, "validated_decisions": validated,
        "expected_writes": validated * 2 if not errors else 0, "errors": errors, "planned_versions": planned,
        "raw_rows_overwritten": 0, "algorithm_default_approved": sum(1 for p in planned if p["scope"] == "CULTIVATION_ALGORITHM_DEFAULT" and p["decision"] == "APPROVED") if not errors else 0,
    }


MANUAL_REVIEW_SHEET = "人工决策录入"
MANUAL_REVIEW_HEADERS = {
    "review_scope",
    "target_entity_type",
    "target_entity_id",
    "evidence_status",
    "current_decision",
    "人工决策（空白待填）",
    "人工审核人（空白待填）",
    "人工审核意见（空白待填）",
}
IMPORT_ALLOWED_SCOPES = {"VARIETY_IDENTITY", "APPROVAL_METADATA"}
IMPORT_ALLOWED_DECISIONS = {"APPROVED", "REJECTED", "NEEDS_MORE_EVIDENCE", "SUPERSEDED"}
MANUAL_REVIEW_STRUCTURE_VERSION = "RICE_VARIETY_EVIDENCE_REVIEW_V1"
DECISION_EQUIVALENTS = {
    "批准": "APPROVED",
    "通过": "APPROVED",
    "拒绝": "REJECTED",
    "驳回": "REJECTED",
    "需要更多证据": "NEEDS_MORE_EVIDENCE",
    "需补充证据": "NEEDS_MORE_EVIDENCE",
    "已取代": "SUPERSEDED",
    "被取代": "SUPERSEDED",
}


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _stable_id(prefix: str, *parts: str) -> str:
    material = "|".join(parts).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(material).hexdigest()[:32]}"


def _manual_cell(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _parse_approval_correction(comment: str) -> tuple[str, str] | None:
    quoted_value = r"[“\"'‘]([^”\"'’]+)[”\"'’]"
    original = re.search(
        rf"(?:原候选值|当前候选审定编号|当前候选值)\s*(?:为|是|[:：])?\s*{quoted_value}",
        comment,
    )
    corrected = re.search(rf"版本化修正\s*(?:为|至|成|[:：])?\s*{quoted_value}", comment)
    if corrected is None:
        corrected = re.search(rf"审定编号(?:明确记载)?为\s*{quoted_value}", comment)
    if original is None or corrected is None or "版本化修正" not in comment:
        return None
    return original.group(1).strip(), corrected.group(1).strip()


def _existing_evidence_link(
    db: Session,
    *,
    org_id: str,
    variety_id: str,
    target_entity_type: str,
    target_entity_id: str,
    review_scope: str,
) -> RiceVarietyEvidenceLink | None:
    return db.scalar(
        select(RiceVarietyEvidenceLink)
        .where(
            RiceVarietyEvidenceLink.org_id == org_id,
            RiceVarietyEvidenceLink.variety_id == variety_id,
            RiceVarietyEvidenceLink.target_entity_type == target_entity_type,
            RiceVarietyEvidenceLink.target_entity_id == target_entity_id,
            RiceVarietyEvidenceLink.review_scope == review_scope,
            RiceVarietyEvidenceLink.evidence_status == "PAGE_VERIFIED",
        )
        .order_by(RiceVarietyEvidenceLink.created_at.desc(), RiceVarietyEvidenceLink.evidence_link_id.desc())
    )


def _payload_from_evidence_link(
    link: RiceVarietyEvidenceLink,
    *,
    target_entity_type: str,
    target_entity_id: str,
    review_scope: str,
    decision: str,
    review_comment: str,
) -> RiceVarietyReviewDecisionCreate:
    return RiceVarietyReviewDecisionCreate(
        target_entity_type=target_entity_type,
        target_entity_id=target_entity_id,
        review_scope=review_scope,
        decision=decision,
        review_comment=review_comment,
        evidence_status=link.evidence_status,
        source_raw_row_ids=_loads(link.source_raw_row_ids, []),
        source_document_id=link.source_document_id,
        source_document_version_id=link.source_document_version_id,
        source_page_start=link.source_page_start,
        source_page_end=link.source_page_end,
        source_chunk_ids=_loads(link.source_chunk_ids, []),
        file_sha256=link.file_sha256,
        citation_label=link.citation_label,
    )


def _normalized_manual_decision(raw_decision: str) -> str:
    if not raw_decision:
        return "NO_DECISION"
    upper = raw_decision.upper()
    if upper in IMPORT_ALLOWED_DECISIONS:
        return upper
    return DECISION_EQUIVALENTS.get(raw_decision, "INVALID_ENUM")


def _json_list_cell(value: Any) -> list[Any]:
    if value in (None, ""):
        return []
    if isinstance(value, list):
        return value
    parsed = _loads(str(value), None)
    return parsed if isinstance(parsed, list) else [value]


def _sheet_headers(ws: Any, row_number: int = 4) -> dict[str, int]:
    return {_manual_cell(cell.value): index for index, cell in enumerate(ws[row_number]) if cell.value is not None}


def _workbook_risk_state(wb: Any) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    conflicts: list[dict[str, Any]] = []
    if "字段冲突" in wb.sheetnames:
        ws = wb["字段冲突"]
        headers = _sheet_headers(ws)
        if {"field_name", "comparison_status"}.issubset(headers):
            for row in ws.iter_rows(min_row=5, values_only=True):
                value = lambda name: row[headers[name]] if name in headers and headers[name] < len(row) else None
                if _manual_cell(value("comparison_status")).upper() != "CONFLICT":
                    continue
                conflicts.append(
                    {
                        "field_name": _manual_cell(value("field_name")),
                        "excel_value": value("excel_raw_value"),
                        "pdf_values": _json_list_cell(value("pdf_values")),
                        "pdf_units": _json_list_cell(value("pdf_units")),
                        "pdf_pages": _json_list_cell(value("pdf_pages")),
                        "pdf_chunk_ids": _json_list_cell(value("pdf_chunk_ids")),
                        "value_context": _json_list_cell(value("value_context")),
                        "difference": _manual_cell(value("difference")),
                        "evidence_strength": _manual_cell(value("evidence_strength")),
                        "review_scope": _manual_cell(value("recommended_review_scope")),
                        "status": "NEEDS_MORE_EVIDENCE",
                    }
                )

    multiple_contexts: list[dict[str, Any]] = []
    if "多值上下文" in wb.sheetnames:
        ws = wb["多值上下文"]
        headers = _sheet_headers(ws)
        if {"status", "field_name", "value", "value_context", "aggregation_type"}.issubset(headers):
            for row in ws.iter_rows(min_row=5, values_only=True):
                value = lambda name: row[headers[name]] if name in headers and headers[name] < len(row) else None
                if _manual_cell(value("status")) != "SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS":
                    continue
                multiple_contexts.append(
                    {
                        "status": "SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS",
                        "field_name": _manual_cell(value("field_name")),
                        "value": value("value"),
                        "unit": value("unit"),
                        "value_context": value("value_context"),
                        "year": value("year"),
                        "page": value("page"),
                        "chunk_id": value("chunk_id"),
                        "source_section": value("source_section"),
                        "aggregation_type": value("aggregation_type"),
                    }
                )
    return conflicts, multiple_contexts


def _link_chunk_text(db: Session, link: RiceVarietyEvidenceLink) -> str:
    chunk_ids = _loads(link.source_chunk_ids, [])
    if not chunk_ids:
        return ""
    return "\n".join(
        db.scalars(
            select(KnowledgeChunk.chunk_text).where(
                KnowledgeChunk.chunk_id.in_(chunk_ids),
                KnowledgeChunk.document_version_id == link.source_document_version_id,
            )
        )
    )


def _compact_review_text(value: Any) -> str:
    return re.sub(r"\s+", "", _manual_cell(value))


def _approval_numbers_from_text(value: str) -> set[str]:
    return {_compact_review_text(item) for item in re.findall(r"苏审稻?\s*\d{8}", value)}


def _dry_run_manual_review_workbook(
    db: Session,
    *,
    workbook_path: str | Path,
    org_id: str,
    review_scopes: set[str] | None = None,
) -> dict[str, Any]:
    from openpyxl import load_workbook

    path = Path(workbook_path)
    selected_review_scopes = (
        set(IMPORT_ALLOWED_SCOPES)
        if review_scopes is None
        else {_manual_cell(scope).upper() for scope in review_scopes}
    )
    if not selected_review_scopes:
        raise ValueError("at least one review scope must be selected")
    unsupported_review_scopes = selected_review_scopes - IMPORT_ALLOWED_SCOPES
    if unsupported_review_scopes:
        raise ValueError(f"review scopes are not importable: {sorted(unsupported_review_scopes)}")
    workbook_sha = _sha256_file(path)
    wb = load_workbook(path, read_only=True, data_only=False)
    cached = load_workbook(path, read_only=True, data_only=True)
    batch_mode = "批次摘要" in wb.sheetnames
    errors: list[dict[str, Any]] = []
    formula_errors: list[dict[str, Any]] = []
    formula_count = 0
    error_values = {"#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A"}
    for source_sheet, cached_sheet in zip(wb.worksheets, cached.worksheets, strict=True):
        for source_row, cached_row in zip(source_sheet.iter_rows(), cached_sheet.iter_rows(), strict=True):
            for source_cell, cached_cell in zip(source_row, cached_row, strict=True):
                if source_cell.data_type == "f":
                    formula_count += 1
                    if cached_cell.data_type == "e" or cached_cell.value in error_values:
                        formula_errors.append(
                            {"sheet": source_sheet.title, "cell": source_cell.coordinate, "value": cached_cell.value}
                        )
    if formula_errors:
        errors.extend(
            {"sheet": item["sheet"], "row": None, "column": item["cell"], "cell": item["cell"], "issue": "FORMULA_ERROR", "detail": item["value"]}
            for item in formula_errors
        )
    if MANUAL_REVIEW_SHEET not in wb.sheetnames:
        return {
            "status": "INVALID",
            "workbook_sha256": workbook_sha,
            "sheet_names": wb.sheetnames,
            "formula_count": formula_count,
            "formula_error_count": len(formula_errors),
            "errors": [{"sheet": MANUAL_REVIEW_SHEET, "row": None, "column": None, "cell": None, "issue": "MISSING_MANUAL_REVIEW_SHEET", "detail": None}],
            "validated_decisions": 0,
            "expected_writes": 0,
            "raw_rows_overwritten": 0,
            "candidate_values_overwritten": 0,
            "algorithm_default_approved": 0,
            "conflict_rule_input_approved": 0,
        }
    ws = wb[MANUAL_REVIEW_SHEET]
    headers = _sheet_headers(ws)
    missing_headers = sorted(MANUAL_REVIEW_HEADERS - set(headers))
    if missing_headers:
        return {
            "status": "INVALID",
            "workbook_sha256": workbook_sha,
            "errors": [{"sheet": MANUAL_REVIEW_SHEET, "row": 4, "column": "headers", "cell": None, "issue": "MISSING_COLUMNS", "detail": missing_headers}],
            "validated_decisions": 0,
            "expected_writes": 0,
            "expected_review_decision_writes": 0,
            "raw_rows_overwritten": 0,
            "candidate_values_overwritten": 0,
            "algorithm_default_approved": 0,
            "conflict_rule_input_approved": 0,
        }

    rows: list[dict[str, Any]] = []
    scope_counts: defaultdict[str, int] = defaultdict(int)
    decision_counts: defaultdict[str, int] = defaultdict(int)
    reviewers: set[str] = set()
    planned: list[dict[str, Any]] = []
    non_empty_decisions = 0
    invalid_enum_count = 0
    missing_reviewer_count = 0
    missing_review_comment_count = 0
    missing_evidence_count = 0
    blocked_rows: set[int] = set()
    algorithm_default_attempt_count = 0
    conflict_rule_attempt_count = 0
    variety_ids: set[str] = set()
    review_comment_count = 0
    skipped_scope_count = 0
    global_errors = bool(formula_errors)

    worksheet_max_column = ws.max_column or 0
    header_max_column = max(headers.values(), default=-1) + 1
    for row_number, row in enumerate(
        ws.iter_rows(min_row=5, max_col=max(8, worksheet_max_column, header_max_column), values_only=True),
        5,
    ):
        value = lambda name: row[headers[name]] if headers[name] < len(row) else None
        scope = _manual_cell(value("review_scope")).upper()
        target_type = _manual_cell(value("target_entity_type")).upper()
        target_id = _manual_cell(value("target_entity_id"))
        evidence_status = _manual_cell(value("evidence_status")).upper()
        explicit_variety_id = _manual_cell(value("variety_id")) if "variety_id" in headers else ""
        review_locked = (
            _manual_cell(value("review_locked")).upper() in {"TRUE", "1", "YES", "Y", "是"}
            if "review_locked" in headers
            else False
        )
        raw_decision = _manual_cell(value("人工决策（空白待填）"))
        reviewer = _manual_cell(value("人工审核人（空白待填）"))
        comment = _manual_cell(value("人工审核意见（空白待填）"))
        mapped_decision = _normalized_manual_decision(raw_decision)
        row_errors: list[str] = []
        if not raw_decision:
            decision_counts["NO_DECISION"] += 1
            rows.append(
                {
                    "sheet": MANUAL_REVIEW_SHEET,
                    "row": row_number,
                    "review_scope": scope,
                    "target_entity_type": target_type,
                    "target_entity_id": target_id,
                    "variety_id": explicit_variety_id,
                    "review_locked": review_locked,
                    "evidence_status": evidence_status,
                    "raw_decision": "",
                    "mapped_decision": "NO_DECISION",
                    "reviewer_raw": reviewer,
                    "review_comment_raw": comment,
                    "result": "NO_DECISION",
                    "issues": [],
                }
            )
            continue

        non_empty_decisions += 1
        scope_counts[scope] += 1
        if scope == "CULTIVATION_ALGORITHM_DEFAULT":
            algorithm_default_attempt_count += 1
        if scope == "CONFLICT_RULE_INPUT":
            conflict_rule_attempt_count += 1
        if review_locked:
            row_errors.append("REVIEW_LOCKED")
        if mapped_decision == "INVALID_ENUM":
            invalid_enum_count += 1
            decision_counts["INVALID_ENUM"] += 1
            row_errors.append("INVALID_DECISION_ENUM")
        else:
            decision_counts[mapped_decision] += 1
        if scope not in IMPORT_ALLOWED_SCOPES:
            row_errors.append("SCOPE_NOT_ALLOWED_THIS_RUN")
        if not reviewer:
            missing_reviewer_count += 1
            row_errors.append("MISSING_REVIEWER")
        else:
            reviewers.add(reviewer)
        if not comment:
            missing_review_comment_count += 1
            row_errors.append("MISSING_REVIEW_COMMENT")
        else:
            review_comment_count += 1
        if scope in IMPORT_ALLOWED_SCOPES and scope not in selected_review_scopes:
            skipped_scope_count += 1
            rows.append(
                {
                    "sheet": MANUAL_REVIEW_SHEET,
                    "row": row_number,
                    "review_scope": scope,
                    "target_entity_type": target_type,
                    "target_entity_id": target_id,
                    "evidence_status": evidence_status,
                    "raw_decision": raw_decision,
                    "mapped_decision": mapped_decision,
                    "reviewer_raw": reviewer,
                    "review_comment_raw": comment,
                    "result": "SKIPPED_SCOPE_FILTER",
                    "issues": [],
                    "correction": None,
                }
            )
            continue
        if evidence_status != "PAGE_VERIFIED":
            row_errors.append("PAGE_VERIFIED_EVIDENCE_REQUIRED")
        target = None
        variety_id = ""
        try:
            if not target_type or not target_id:
                raise HTTPException(status_code=422, detail="target type and id are required")
            if target_type == "RICE_VARIETY":
                variety_id = target_id
            else:
                candidate = db.get(
                    {
                        "RICE_VARIETY_APPROVAL": RiceVarietyApproval,
                        "RICE_VARIETY_CHARACTERISTIC_VERSION": RiceVarietyCharacteristicVersion,
                        "RICE_VARIETY_CULTIVATION_PARAMETER_VERSION": RiceVarietyCultivationParameterVersion,
                    }.get(target_type),
                    target_id,
                )
                variety_id = str(getattr(candidate, "variety_id", ""))
            target = _target(
                db,
                variety_id=variety_id,
                org_id=org_id,
                target_type=target_type,
                target_id=target_id,
            )
            if explicit_variety_id and explicit_variety_id != variety_id:
                raise HTTPException(status_code=422, detail="explicit variety_id does not match review target")
            variety_ids.add(variety_id)
            _validate_target_scope(target_type, scope)
        except Exception as exc:
            row_errors.append(f"INVALID_TARGET:{getattr(exc, 'detail', str(exc))}")

        link = None
        if target is not None:
            link = _existing_evidence_link(
                db,
                org_id=org_id,
                variety_id=variety_id,
                target_entity_type=target_type,
                target_entity_id=target_id,
                review_scope=scope,
            )
            if link is None:
                missing_evidence_count += 1
                row_errors.append("MISSING_PAGE_VERIFIED_EVIDENCE_LINK")
            else:
                try:
                    payload = _payload_from_evidence_link(
                        link,
                        target_entity_type=target_type,
                        target_entity_id=target_id,
                        review_scope=scope,
                        decision=mapped_decision,
                        review_comment=comment,
                    )
                    _validate_evidence(db, org_id=org_id, payload=payload)
                    _validate_approval_gate(db, org_id=org_id, variety_id=variety_id, target=target, payload=payload)
                except Exception as exc:
                    row_errors.append(f"INVALID_EVIDENCE_OR_GATE:{getattr(exc, 'detail', str(exc))}")

        correction: dict[str, Any] | None = None
        if scope == "VARIETY_IDENTITY" and target is not None and mapped_decision == "APPROVED":
            unique_count = db.scalar(
                select(func.count()).select_from(RiceVariety).where(
                    RiceVariety.org_id == org_id,
                    RiceVariety.canonical_name == target.canonical_name,
                )
            ) or 0
            if unique_count != 1:
                row_errors.append("VARIETY_IDENTITY_NOT_UNIQUE")
            if link is not None and _compact_review_text(target.canonical_name) not in _compact_review_text(_link_chunk_text(db, link)):
                row_errors.append("VARIETY_IDENTITY_NOT_FOUND_IN_VERIFIED_PDF_EVIDENCE")
        if scope == "APPROVAL_METADATA" and target is not None and link is not None and mapped_decision == "APPROVED":
            evidence_numbers = _approval_numbers_from_text(_link_chunk_text(db, link))
            candidate_number = _compact_review_text(target.approval_number)
            if candidate_number not in evidence_numbers:
                parsed = _parse_approval_correction(comment)
                if parsed is None:
                    row_errors.append("MISSING_EXPLICIT_VERSIONED_CORRECTION_IN_COMMENT")
                else:
                    original_value, corrected_value = parsed
                    correction = {
                        "original_value": original_value,
                        "proposed_corrected_value": corrected_value,
                        "source_cell": f"H{row_number}",
                        "versioned_correction": True,
                    }
                    if _compact_review_text(target.approval_number) != _compact_review_text(original_value):
                        row_errors.append("CORRECTION_ORIGINAL_VALUE_DOES_NOT_MATCH_TARGET")
                    if _compact_review_text(corrected_value) not in evidence_numbers:
                        row_errors.append("CORRECTED_APPROVAL_NUMBER_NOT_FOUND_IN_VERIFIED_PDF_EVIDENCE")
            if link.source_page_start is None or link.source_page_end is None or not (link.source_page_start <= 2 <= link.source_page_end):
                row_errors.append("APPROVAL_EVIDENCE_MUST_COVER_PAGE_2")

        if row_errors:
            blocked_rows.add(row_number)
            for issue in row_errors:
                errors.append(
                    {
                        "sheet": MANUAL_REVIEW_SHEET,
                        "row": row_number,
                        "column": "人工决策/审核信息",
                        "cell": f"F{row_number}:H{row_number}",
                        "issue": issue,
                        "detail": raw_decision,
                    }
                )
        elif target is not None and link is not None:
            planned.append(
                {
                    "sheet": MANUAL_REVIEW_SHEET,
                    "row": row_number,
                    "variety_id": variety_id,
                    "review_locked": review_locked,
                    "target_entity_type": target_type,
                    "target_entity_id": target_id,
                    "review_scope": scope,
                    "decision": mapped_decision,
                    "raw_decision": raw_decision,
                    "reviewer": reviewer,
                    "review_comment": comment,
                    "evidence_link_id": link.evidence_link_id,
                    "correction": correction,
                    "source_rows_unchanged": True,
                    "candidate_values_overwritten": False,
                }
            )
        rows.append(
            {
                "sheet": MANUAL_REVIEW_SHEET,
                "row": row_number,
                "review_scope": scope,
                "target_entity_type": target_type,
                "target_entity_id": target_id,
                "variety_id": variety_id or explicit_variety_id,
                "review_locked": review_locked,
                "evidence_status": evidence_status,
                "raw_decision": raw_decision,
                "mapped_decision": mapped_decision,
                "reviewer_raw": reviewer,
                "review_comment_raw": comment,
                "result": "BLOCKED" if row_errors else "VALID",
                "issues": row_errors,
                "correction": correction,
            }
        )

    if len(variety_ids) > 1 and not batch_mode:
        global_errors = True
        errors.append(
            {"sheet": MANUAL_REVIEW_SHEET, "row": None, "column": "target_entity_id", "cell": None, "issue": "MULTIPLE_VARIETIES_IN_WORKBOOK", "detail": sorted(variety_ids)}
        )
    conflicts, multiple_contexts = _workbook_risk_state(wb)

    all_users = list(db.scalars(select(User).where(User.org_id == org_id)))
    reviewer_resolution = (
        "ROW_LEVEL_WORKBOOK_REVIEWERS"
        if batch_mode and len(reviewers) > 1
        else "ORGANIZATION_USER"
        if len(reviewers) == 1 and any(
            user.id in reviewers or user.username in reviewers or user.display_name in reviewers for user in all_users
        )
        else "WORKBOOK_ATTESTED_EXTERNAL_REVIEWER"
    )
    ready = bool(planned) and not global_errors
    status = "READY_WITH_BLOCKED" if ready and blocked_rows else ("READY" if ready else ("NO_DECISIONS" if not non_empty_decisions and not global_errors else "INVALID"))
    corrections = [item["correction"] for item in planned if item.get("correction")]
    variety = db.get(RiceVariety, next(iter(variety_ids))) if len(variety_ids) == 1 else None
    conflict_issue_writes = 0
    write_conflict_issues = review_scopes is None and not batch_mode
    if variety is not None and write_conflict_issues:
        for conflict in conflicts:
            issue_id = _stable_id("rv_issue", org_id, variety.variety_id, conflict["field_name"], "PDF_REVIEW_CONFLICT")
            if db.get(RiceVarietyDataIssue, issue_id) is None:
                conflict_issue_writes += 1
    workbook_slug = re.sub(r"_evidence_review$", "", path.stem).upper()
    wet_seedbed_conflict = next(
        (item for item in conflicts if item["field_name"] == "湿润育秧每亩播量"),
        None,
    )
    return {
        "title": f"{workbook_slug}_REVIEW_IMPORT_DRY_RUN",
        "status": status,
        "workbook": path.name,
        "workbook_sha256": workbook_sha,
        "workbook_structure_version": MANUAL_REVIEW_STRUCTURE_VERSION,
        "batch_mode": batch_mode,
        "variety_ids": sorted(variety_ids),
        "selected_review_scopes": sorted(selected_review_scopes),
        "scope_filter_applied": review_scopes is not None,
        "skipped_scope_count": skipped_scope_count,
        "sheet_names": wb.sheetnames,
        "formula_count": formula_count,
        "formula_error_count": len(formula_errors),
        "reviewer": next(iter(reviewers)) if len(reviewers) == 1 else None,
        "reviewer_values": sorted(reviewers),
        "reviewer_resolution": reviewer_resolution,
        "non_empty_decision_count": non_empty_decisions,
        "review_comment_count": review_comment_count,
        "scope_counts": dict(sorted(scope_counts.items())),
        "decision_counts": dict(sorted(decision_counts.items())),
        "valid_decision_count": len(planned),
        "validated_decisions": len(planned),
        "blocked_decision_count": len(blocked_rows),
        "missing_reviewer_count": missing_reviewer_count,
        "missing_review_comment_count": missing_review_comment_count,
        "invalid_enum_count": invalid_enum_count,
        "missing_evidence_count": missing_evidence_count,
        "conflict_blocked_count": len(conflicts),
        "multiple_context_blocked_count": len({item["field_name"] for item in multiple_contexts}),
        "algorithm_default_attempt_count": algorithm_default_attempt_count,
        "conflict_rule_attempt_count": conflict_rule_attempt_count,
        "expected_review_decision_writes": len(planned) if ready else 0,
        "expected_evidence_link_updates": len(corrections) if ready else 0,
        "expected_new_versions": len(corrections) if ready else 0,
        "expected_conflict_issue_writes": conflict_issue_writes if ready else 0,
        "expected_writes": (1 + len(planned) + 2 * len(corrections) + conflict_issue_writes) if ready else 0,
        "raw_rows_overwritten": 0,
        "candidate_values_overwritten": 0,
        "algorithm_default_approved": 0,
        "conflict_rule_input_approved": 0,
        "original_value": corrections[0]["original_value"] if corrections else None,
        "proposed_corrected_value": corrections[0]["proposed_corrected_value"] if corrections else None,
        "conflicts": conflicts,
        "wet_seedbed_seed_rate_conflict": (
            {
                "field_name": wet_seedbed_conflict["field_name"],
                "excel_value": wet_seedbed_conflict["excel_value"],
                "pdf_value": wet_seedbed_conflict["pdf_values"][0] if wet_seedbed_conflict["pdf_values"] else None,
                "status": "NEEDS_MORE_EVIDENCE",
                "retained": True,
            }
            if wet_seedbed_conflict
            else None
        ),
        "multiple_context_fields": sorted({item["field_name"] for item in multiple_contexts}),
        "multiple_context_values": multiple_contexts,
        "decision_rows": rows,
        "planned_versions": planned,
        "errors": errors,
    }


def dry_run_review_workbook(
    db: Session,
    *,
    workbook_path: str | Path,
    org_id: str,
    review_scopes: set[str] | None = None,
) -> dict[str, Any]:
    from openpyxl import load_workbook

    path = Path(workbook_path)
    workbook = load_workbook(path, read_only=True, data_only=False)
    sheet_names = set(workbook.sheetnames)
    workbook.close()
    if MANUAL_REVIEW_SHEET in sheet_names:
        return _dry_run_manual_review_workbook(
            db,
            workbook_path=path,
            org_id=org_id,
            review_scopes=review_scopes,
        )
    if review_scopes is not None:
        raise ValueError("review scope filtering requires a manual review workbook")
    return _dry_run_legacy_review_workbook(db, workbook_path=path, org_id=org_id)


def _import_result(db: Session, *, batch: RiceVarietyReviewBatch, workbook_sha: str, idempotent: bool, writes: int) -> dict[str, Any]:
    decisions = list(
        db.scalars(
            select(RiceVarietyReviewDecision).where(
                RiceVarietyReviewDecision.review_batch_id == batch.review_batch_id,
                RiceVarietyReviewDecision.is_engineering_fixture.is_(False),
            )
        )
    )
    approved = [item for item in decisions if item.decision == "APPROVED"]
    counts = defaultdict(int)
    for item in approved:
        counts[item.review_scope] += 1
    return {
        "status": "IMPORTED",
        "idempotent": idempotent,
        "created": not idempotent,
        "workbook_sha256": workbook_sha,
        "review_batch_id": batch.review_batch_id,
        "review_decision_writes": writes,
        "new_decisions": writes,
        "existing_review_decision_count": len(decisions),
        "approved_identity_count": counts["VARIETY_IDENTITY"],
        "approved_approval_metadata_count": counts["APPROVAL_METADATA"],
        "approved_descriptive_field_count": counts["DESCRIPTIVE_CHARACTERISTICS"],
        "approved_numeric_query_field_count": counts["AGRONOMIC_NUMERIC_QUERY"],
        "needs_more_evidence_count": sum(item.decision == "NEEDS_MORE_EVIDENCE" for item in decisions),
        "rejected_count": sum(item.decision == "REJECTED" for item in decisions),
        "algorithm_default_approved_count": counts["CULTIVATION_ALGORITHM_DEFAULT"],
        "conflict_rule_input_approved_count": counts["CONFLICT_RULE_INPUT"],
        "raw_rows_overwritten": 0,
        "candidate_values_overwritten": 0,
        "review_decision_ids": sorted(item.review_decision_id for item in decisions),
    }


def import_review_workbook(
    db: Session,
    *,
    workbook_path: str | Path,
    org_id: str,
    review_scopes: set[str] | None = None,
) -> dict[str, Any]:
    dry_run = dry_run_review_workbook(
        db,
        workbook_path=workbook_path,
        org_id=org_id,
        review_scopes=review_scopes,
    )
    if dry_run.get("status") not in {"READY", "READY_WITH_BLOCKED"}:
        raise ValueError("review workbook dry-run is not READY")
    if dry_run.get("batch_mode"):
        return _import_batch_review_workbook_from_dry_run(
            db,
            workbook_path=workbook_path,
            org_id=org_id,
            review_scopes=review_scopes,
            dry_run=dry_run,
        )
    workbook_sha = str(dry_run["workbook_sha256"])
    batch_id_parts = [org_id, workbook_sha]
    if review_scopes is not None:
        batch_id_parts.append(",".join(dry_run["selected_review_scopes"]))
    batch_id = _stable_id("rv_review_batch", *batch_id_parts)
    db.rollback()
    existing_batch = db.get(RiceVarietyReviewBatch, batch_id)
    if existing_batch is not None:
        result = _import_result(db, batch=existing_batch, workbook_sha=workbook_sha, idempotent=True, writes=0)
        expected_count = int(_loads(existing_batch.statistics_json, {}).get("review_decision_count", 0))
        if result["existing_review_decision_count"] != expected_count:
            raise RuntimeError("idempotent review batch is incomplete")
        return result
    db.rollback()

    with db.begin():
        plans = list(dry_run["planned_versions"])
        first_plan = plans[0]
        variety = db.get(RiceVariety, first_plan["variety_id"])
        if variety is None:
            raise RuntimeError("review variety disappeared after dry-run")
        reviewer = str(dry_run["reviewer"])
        first_link = db.get(RiceVarietyEvidenceLink, first_plan["evidence_link_id"])
        source_rows = _loads(first_link.source_raw_row_ids, []) if first_link else []
        raw_row = db.get(RiceVarietyRawRow, source_rows[0]) if source_rows else None
        import_batch_id = raw_row.import_batch_id if raw_row else None
        if not import_batch_id:
            source_batch_ids = list(
                db.scalars(
                    select(RiceVarietyCultivationParameterVersion.source_batch_id).where(
                        RiceVarietyCultivationParameterVersion.variety_id == variety.variety_id
                    )
                )
            ) or list(
                db.scalars(
                    select(RiceVarietyCharacteristicVersion.source_batch_id).where(
                        RiceVarietyCharacteristicVersion.variety_id == variety.variety_id
                    )
                )
            )
            import_batch_id = source_batch_ids[0] if source_batch_ids else None
        if not import_batch_id or db.get(RiceVarietyImportBatch, import_batch_id) is None:
            raise RuntimeError("source import batch is not retained")
        approved_counts = defaultdict(int)
        for plan in plans:
            if plan["decision"] == "APPROVED":
                approved_counts[plan["review_scope"]] += 1
        batch = RiceVarietyReviewBatch(
            review_batch_id=batch_id,
            org_id=org_id,
            import_batch_id=import_batch_id,
            batch_code=f"rice_variety_review_import_{variety.variety_id}_{workbook_sha}"[:180],
            title=f"{variety.canonical_name}人工复核决定导入",
            status="COMPLETED",
            selection_policy_json=_dump(
                {
                    "workbook_sha256": workbook_sha,
                    "allowed_scopes": dry_run["selected_review_scopes"],
                    "scope_filter_applied": dry_run["scope_filter_applied"],
                    "reviewer_source": "WORKBOOK",
                    "reviewer_resolution": dry_run["reviewer_resolution"],
                    "workbook_name": Path(workbook_path).name,
                    "workbook_structure_version": dry_run["workbook_structure_version"],
                }
            ),
            shortlist_json=_dump([{"variety_id": variety.variety_id, "canonical_name": variety.canonical_name}]),
            excluded_high_risk_json="[]",
            statistics_json=_dump(
                {
                    "workbook_sha256": workbook_sha,
                    "review_decision_count": len(plans),
                    "approved_identity_count": approved_counts["VARIETY_IDENTITY"],
                    "approved_approval_metadata_count": approved_counts["APPROVAL_METADATA"],
                    "approved_descriptive_field_count": approved_counts["DESCRIPTIVE_CHARACTERISTICS"],
                    "approved_numeric_query_field_count": approved_counts["AGRONOMIC_NUMERIC_QUERY"],
                    "algorithm_default_approved_count": 0,
                    "conflict_rule_input_approved_count": 0,
                }
            ),
            created_by=reviewer,
            completed_at=utc_now(),
        )
        db.add(batch)
        for plan in plans:
            link = db.get(RiceVarietyEvidenceLink, plan["evidence_link_id"])
            if link is None:
                raise RuntimeError("verified evidence link disappeared after dry-run")
            target_id = plan["target_entity_id"]
            original_value: dict[str, Any] = {}
            revised_value: dict[str, Any] = {}
            is_correction = bool(plan.get("correction"))
            if plan["review_scope"] == "VARIETY_IDENTITY":
                original_value = {"canonical_name": variety.canonical_name}
                revised_value = {"canonical_name": variety.canonical_name}
            elif plan["review_scope"] == "APPROVAL_METADATA":
                original_approval = db.get(RiceVarietyApproval, plan["target_entity_id"])
                if original_approval is None:
                    raise RuntimeError("approval target disappeared after dry-run")
                original_value = {"approval_number": original_approval.approval_number, "target_entity_id": original_approval.approval_id}
                if is_correction:
                    correction = plan["correction"]
                    target_id = _stable_id("rv_approval", org_id, original_approval.approval_id, correction["proposed_corrected_value"])
                    if db.get(RiceVarietyApproval, target_id) is None:
                        db.add(
                            RiceVarietyApproval(
                                approval_id=target_id,
                                variety_id=original_approval.variety_id,
                                approval_number=correction["proposed_corrected_value"],
                                approval_year=original_approval.approval_year,
                                approval_region=original_approval.approval_region,
                                source_raw_row_ids=original_approval.source_raw_row_ids,
                                review_status="APPROVED",
                            )
                        )
                    corrected_link_id = _stable_id("rv_evidence", org_id, target_id, str(link.source_document_version_id))
                    corrected_link = db.get(RiceVarietyEvidenceLink, corrected_link_id)
                    if corrected_link is None:
                        corrected_link = RiceVarietyEvidenceLink(
                            evidence_link_id=corrected_link_id,
                            org_id=org_id,
                            variety_id=plan["variety_id"],
                            target_entity_type="RICE_VARIETY_APPROVAL",
                            target_entity_id=target_id,
                            review_scope="APPROVAL_METADATA",
                            evidence_status=link.evidence_status,
                            source_raw_row_ids=link.source_raw_row_ids,
                            source_document_id=link.source_document_id,
                            source_document_version_id=link.source_document_version_id,
                            source_page_start=link.source_page_start,
                            source_page_end=link.source_page_end,
                            source_chunk_ids=link.source_chunk_ids,
                            file_sha256=link.file_sha256,
                            citation_label=link.citation_label,
                            evidence_details_json=link.evidence_details_json,
                            created_by=reviewer,
                        )
                        db.add(corrected_link)
                    link = corrected_link
                    revised_value = {"approval_number": correction["proposed_corrected_value"], "target_entity_id": target_id}
            previous = _latest_for_target(
                db,
                org_id=org_id,
                target_type=plan["target_entity_type"],
                target_id=target_id,
                scope=plan["review_scope"],
            )
            decision = RiceVarietyReviewDecision(
                review_decision_id=_stable_id("rv_review", org_id, workbook_sha, plan["review_scope"], target_id),
                org_id=org_id,
                review_batch_id=batch_id,
                variety_id=plan["variety_id"],
                target_entity_type=plan["target_entity_type"],
                target_entity_id=target_id,
                review_scope=plan["review_scope"],
                decision=plan["decision"],
                reviewer_id=reviewer,
                reviewed_at=utc_now(),
                review_comment=plan["review_comment"],
                evidence_status=link.evidence_status,
                evidence_link_id=link.evidence_link_id,
                source_document_id=link.source_document_id,
                source_document_version_id=link.source_document_version_id,
                source_page_start=link.source_page_start,
                source_page_end=link.source_page_end,
                source_chunk_ids=link.source_chunk_ids,
                original_value_json=_dump(original_value),
                revised_value_json=_dump(revised_value),
                review_metadata_json=_dump(
                    {
                        "workbook_sha256": workbook_sha,
                        "workbook_name": Path(workbook_path).name,
                        "decision_cell": f"F{plan['row']}",
                        "reviewer_cell": f"G{plan['row']}",
                        "review_comment_cell": f"H{plan['row']}",
                        "reviewer_raw": reviewer,
                        "reviewer_resolution": dry_run["reviewer_resolution"],
                        "versioned_correction": is_correction,
                        "raw_decision_value": plan["raw_decision"],
                        "normalized_decision": plan["decision"],
                        "supersedes_target_entity_id": plan["target_entity_id"] if is_correction else None,
                        "raw_rows_overwritten": 0,
                        "candidate_values_overwritten": 0,
                    }
                ),
                supersedes_review_decision_id=previous.review_decision_id if previous else None,
                is_engineering_fixture=False,
            )
            db.add(decision)
        for conflict in dry_run["conflicts"] if review_scopes is None else []:
            conflict_issue_id = _stable_id("rv_issue", org_id, variety.variety_id, conflict["field_name"], "PDF_REVIEW_CONFLICT")
            if db.get(RiceVarietyDataIssue, conflict_issue_id) is not None:
                continue
            raw_values = [{"source": "EXCEL", "value": conflict["excel_value"]}]
            for index, pdf_value in enumerate(conflict["pdf_values"]):
                raw_values.append(
                    {
                        "source": "PDF",
                        "value": pdf_value,
                        "unit": conflict["pdf_units"][index] if index < len(conflict["pdf_units"]) else None,
                        "condition": conflict["value_context"][index] if index < len(conflict["value_context"]) else None,
                        "pages": conflict["pdf_pages"],
                        "chunk_ids": conflict["pdf_chunk_ids"],
                    }
                )
            db.add(
                RiceVarietyDataIssue(
                    issue_id=conflict_issue_id,
                    import_batch_id=import_batch_id,
                    source_raw_row_ids=_dump(source_rows),
                    variety_id=variety.variety_id,
                    issue_type="CONFLICTING_SOURCE_ROWS",
                    field_name=conflict["field_name"],
                    raw_values=_dump(raw_values),
                    severity="HIGH_REVIEW",
                    status="OPEN",
                    description=conflict["difference"] or "Excel 与 PDF 证据冲突，保持 NEEDS_MORE_EVIDENCE。",
                    recommended_action="保留全部来源值、页码、条件与统计口径；不得平均、择一或进入算法默认参数。",
                )
            )
        db.flush()

    batch = db.get(RiceVarietyReviewBatch, batch_id)
    return _import_result(db, batch=batch, workbook_sha=workbook_sha, idempotent=False, writes=len(dry_run["planned_versions"]))


def _review_import_source_batch_id(db: Session, variety_id: str, link: RiceVarietyEvidenceLink) -> str:
    source_rows = _loads(link.source_raw_row_ids, [])
    raw_row = db.get(RiceVarietyRawRow, source_rows[0]) if source_rows else None
    import_batch_id = raw_row.import_batch_id if raw_row else None
    if not import_batch_id:
        source_batch_ids = list(
            db.scalars(
                select(RiceVarietyCultivationParameterVersion.source_batch_id).where(
                    RiceVarietyCultivationParameterVersion.variety_id == variety_id
                )
            )
        ) or list(
            db.scalars(
                select(RiceVarietyCharacteristicVersion.source_batch_id).where(
                    RiceVarietyCharacteristicVersion.variety_id == variety_id
                )
            )
        )
        import_batch_id = source_batch_ids[0] if source_batch_ids else None
    if not import_batch_id or db.get(RiceVarietyImportBatch, import_batch_id) is None:
        raise RuntimeError("source import batch is not retained")
    return str(import_batch_id)


def _write_batch_review_plan_group(
    db: Session,
    *,
    plans: list[dict[str, Any]],
    org_id: str,
    workbook_path: str | Path,
    workbook_sha: str,
    selected_review_scopes: list[str],
    scope_filter_applied: bool,
    reviewer_resolution: str,
    batch_id: str,
) -> RiceVarietyReviewBatch:
    first_plan = plans[0]
    variety = db.get(RiceVariety, first_plan["variety_id"])
    if variety is None:
        raise RuntimeError("review variety disappeared after dry-run")
    first_link = db.get(RiceVarietyEvidenceLink, first_plan["evidence_link_id"])
    if first_link is None:
        raise RuntimeError("verified evidence link disappeared after dry-run")
    import_batch_id = _review_import_source_batch_id(db, variety.variety_id, first_link)
    reviewer_values = sorted({str(plan["reviewer"]) for plan in plans})
    approved_counts = defaultdict(int)
    for plan in plans:
        if plan["decision"] == "APPROVED":
            approved_counts[plan["review_scope"]] += 1
    batch = RiceVarietyReviewBatch(
        review_batch_id=batch_id,
        org_id=org_id,
        import_batch_id=import_batch_id,
        batch_code=f"rice_variety_batch_review_import_{variety.variety_id}_{workbook_sha}"[:180],
        title=f"{variety.canonical_name}批量人工复核决定导入",
        status="COMPLETED",
        selection_policy_json=_dump(
            {
                "workbook_sha256": workbook_sha,
                "allowed_scopes": selected_review_scopes,
                "scope_filter_applied": scope_filter_applied,
                "reviewer_source": "ROW_LEVEL_WORKBOOK",
                "reviewer_resolution": reviewer_resolution,
                "reviewers": reviewer_values,
                "workbook_name": Path(workbook_path).name,
                "workbook_structure_version": MANUAL_REVIEW_STRUCTURE_VERSION,
                "batch_mode": True,
                "transaction_scope": "ONE_VARIETY",
            }
        ),
        shortlist_json=_dump([{"variety_id": variety.variety_id, "canonical_name": variety.canonical_name}]),
        excluded_high_risk_json="[]",
        statistics_json=_dump(
            {
                "workbook_sha256": workbook_sha,
                "review_decision_count": len(plans),
                "approved_identity_count": approved_counts["VARIETY_IDENTITY"],
                "approved_approval_metadata_count": approved_counts["APPROVAL_METADATA"],
                "approved_descriptive_field_count": approved_counts["DESCRIPTIVE_CHARACTERISTICS"],
                "approved_numeric_query_field_count": approved_counts["AGRONOMIC_NUMERIC_QUERY"],
                "algorithm_default_approved_count": 0,
                "conflict_rule_input_approved_count": 0,
            }
        ),
        created_by=reviewer_values[0] if len(reviewer_values) == 1 else "MULTIPLE_REVIEWERS",
        completed_at=utc_now(),
    )
    db.add(batch)
    for plan in plans:
        link = db.get(RiceVarietyEvidenceLink, plan["evidence_link_id"])
        if link is None:
            raise RuntimeError("verified evidence link disappeared after dry-run")
        target_id = plan["target_entity_id"]
        original_value: dict[str, Any] = {}
        revised_value: dict[str, Any] = {}
        is_correction = bool(plan.get("correction"))
        if plan["review_scope"] == "VARIETY_IDENTITY":
            original_value = {"canonical_name": variety.canonical_name}
            revised_value = {"canonical_name": variety.canonical_name}
        elif plan["review_scope"] == "APPROVAL_METADATA":
            original_approval = db.get(RiceVarietyApproval, plan["target_entity_id"])
            if original_approval is None:
                raise RuntimeError("approval target disappeared after dry-run")
            original_value = {
                "approval_number": original_approval.approval_number,
                "target_entity_id": original_approval.approval_id,
            }
            if is_correction:
                correction = plan["correction"]
                target_id = _stable_id(
                    "rv_approval",
                    org_id,
                    original_approval.approval_id,
                    correction["proposed_corrected_value"],
                )
                if db.get(RiceVarietyApproval, target_id) is None:
                    db.add(
                        RiceVarietyApproval(
                            approval_id=target_id,
                            variety_id=original_approval.variety_id,
                            approval_number=correction["proposed_corrected_value"],
                            approval_year=original_approval.approval_year,
                            approval_region=original_approval.approval_region,
                            source_raw_row_ids=original_approval.source_raw_row_ids,
                            review_status="APPROVED",
                        )
                    )
                corrected_link_id = _stable_id(
                    "rv_evidence", org_id, target_id, str(link.source_document_version_id)
                )
                corrected_link = db.get(RiceVarietyEvidenceLink, corrected_link_id)
                if corrected_link is None:
                    corrected_link = RiceVarietyEvidenceLink(
                        evidence_link_id=corrected_link_id,
                        org_id=org_id,
                        variety_id=plan["variety_id"],
                        target_entity_type="RICE_VARIETY_APPROVAL",
                        target_entity_id=target_id,
                        review_scope="APPROVAL_METADATA",
                        evidence_status=link.evidence_status,
                        source_raw_row_ids=link.source_raw_row_ids,
                        source_document_id=link.source_document_id,
                        source_document_version_id=link.source_document_version_id,
                        source_page_start=link.source_page_start,
                        source_page_end=link.source_page_end,
                        source_chunk_ids=link.source_chunk_ids,
                        file_sha256=link.file_sha256,
                        citation_label=link.citation_label,
                        evidence_details_json=link.evidence_details_json,
                        created_by=str(plan["reviewer"]),
                    )
                    db.add(corrected_link)
                link = corrected_link
                revised_value = {
                    "approval_number": correction["proposed_corrected_value"],
                    "target_entity_id": target_id,
                }
        previous = _latest_for_target(
            db,
            org_id=org_id,
            target_type=plan["target_entity_type"],
            target_id=target_id,
            scope=plan["review_scope"],
        )
        decision = RiceVarietyReviewDecision(
            review_decision_id=_stable_id(
                "rv_review", org_id, workbook_sha, plan["variety_id"], plan["review_scope"], target_id
            ),
            org_id=org_id,
            review_batch_id=batch_id,
            variety_id=plan["variety_id"],
            target_entity_type=plan["target_entity_type"],
            target_entity_id=target_id,
            review_scope=plan["review_scope"],
            decision=plan["decision"],
            reviewer_id=str(plan["reviewer"]),
            reviewed_at=utc_now(),
            review_comment=plan["review_comment"],
            evidence_status=link.evidence_status,
            evidence_link_id=link.evidence_link_id,
            source_document_id=link.source_document_id,
            source_document_version_id=link.source_document_version_id,
            source_page_start=link.source_page_start,
            source_page_end=link.source_page_end,
            source_chunk_ids=link.source_chunk_ids,
            original_value_json=_dump(original_value),
            revised_value_json=_dump(revised_value),
            review_metadata_json=_dump(
                {
                    "workbook_sha256": workbook_sha,
                    "workbook_name": Path(workbook_path).name,
                    "decision_cell": f"F{plan['row']}",
                    "reviewer_cell": f"G{plan['row']}",
                    "review_comment_cell": f"H{plan['row']}",
                    "reviewer_raw": plan["reviewer"],
                    "reviewer_resolution": reviewer_resolution,
                    "versioned_correction": is_correction,
                    "raw_decision_value": plan["raw_decision"],
                    "normalized_decision": plan["decision"],
                    "supersedes_target_entity_id": plan["target_entity_id"] if is_correction else None,
                    "raw_rows_overwritten": 0,
                    "candidate_values_overwritten": 0,
                    "transaction_scope": "ONE_VARIETY",
                }
            ),
            supersedes_review_decision_id=previous.review_decision_id if previous else None,
            is_engineering_fixture=False,
        )
        db.add(decision)
    db.flush()
    return batch


def _import_batch_review_workbook_from_dry_run(
    db: Session,
    *,
    workbook_path: str | Path,
    org_id: str,
    review_scopes: set[str] | None,
    dry_run: dict[str, Any],
) -> dict[str, Any]:
    workbook_sha = str(dry_run["workbook_sha256"])
    plans_by_variety: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for plan in dry_run["planned_versions"]:
        plans_by_variety[plan["variety_id"]].append(plan)
    per_variety: list[dict[str, Any]] = []
    for variety_id, plans in sorted(plans_by_variety.items()):
        batch_id_parts = [org_id, workbook_sha, variety_id]
        if review_scopes is not None:
            batch_id_parts.append(",".join(dry_run["selected_review_scopes"]))
        batch_id = _stable_id("rv_review_batch", *batch_id_parts)
        db.rollback()
        existing = db.get(RiceVarietyReviewBatch, batch_id)
        if existing is not None:
            result = _import_result(db, batch=existing, workbook_sha=workbook_sha, idempotent=True, writes=0)
            expected = int(_loads(existing.statistics_json, {}).get("review_decision_count", 0))
            if result["existing_review_decision_count"] != expected:
                per_variety.append(
                    {"variety_id": variety_id, "status": "FAILED", "error": "idempotent review batch is incomplete"}
                )
            else:
                per_variety.append({"variety_id": variety_id, **result})
            db.rollback()
            continue
        db.rollback()
        try:
            with db.begin():
                batch = _write_batch_review_plan_group(
                    db,
                    plans=plans,
                    org_id=org_id,
                    workbook_path=workbook_path,
                    workbook_sha=workbook_sha,
                    selected_review_scopes=dry_run["selected_review_scopes"],
                    scope_filter_applied=dry_run["scope_filter_applied"],
                    reviewer_resolution=dry_run["reviewer_resolution"],
                    batch_id=batch_id,
                )
            result = _import_result(db, batch=batch, workbook_sha=workbook_sha, idempotent=False, writes=len(plans))
            per_variety.append({"variety_id": variety_id, **result})
            db.rollback()
        except Exception as exc:
            db.rollback()
            per_variety.append({"variety_id": variety_id, "status": "FAILED", "error": str(exc)})

    failed = [item for item in per_variety if item["status"] == "FAILED"]
    succeeded = [item for item in per_variety if item["status"] != "FAILED"]
    blocked_by_variety = Counter(
        item.get("variety_id")
        for item in dry_run["decision_rows"]
        if item.get("result") == "BLOCKED" and item.get("variety_id")
    )
    return {
        "status": "IMPORTED_WITH_FAILURES" if failed else "IMPORTED_WITH_BLOCKED" if blocked_by_variety else "IMPORTED",
        "batch_mode": True,
        "workbook_sha256": workbook_sha,
        "variety_count": len(set(dry_run.get("variety_ids", [])) | set(plans_by_variety)),
        "succeeded_variety_count": len(succeeded),
        "failed_variety_count": len(failed),
        "blocked_decision_count": dry_run["blocked_decision_count"],
        "review_decision_writes": sum(item.get("review_decision_writes", 0) for item in succeeded),
        "new_decisions": sum(item.get("new_decisions", 0) for item in succeeded),
        "idempotent": bool(succeeded) and all(item.get("idempotent") for item in succeeded),
        "algorithm_default_approved_count": sum(
            item.get("algorithm_default_approved_count", 0) for item in succeeded
        ),
        "conflict_rule_input_approved_count": sum(
            item.get("conflict_rule_input_approved_count", 0) for item in succeeded
        ),
        "raw_rows_overwritten": 0,
        "candidate_values_overwritten": 0,
        "per_variety": per_variety,
        "blocked_by_variety": dict(sorted(blocked_by_variety.items())),
    }
