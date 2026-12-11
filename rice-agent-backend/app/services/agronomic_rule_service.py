from __future__ import annotations

import json
import uuid
from datetime import date

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    AgronomicRule,
    AgronomicRuleEvidence,
    AgronomicRuleVersion,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgePage,
    utc_now,
)
from app.schemas.knowledge import (
    AgronomicRuleCreate,
    AgronomicRuleList,
    AgronomicRuleVersionPublic,
)
from app.services.authorization_service import GOVERNANCE_ROLES


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _loads(value: str | None, default):
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"error": "invalid_iso_date", "value": value}) from exc


def _public(version: AgronomicRuleVersion) -> AgronomicRuleVersionPublic:
    return AgronomicRuleVersionPublic(
        rule_id=version.rule_id,
        rule_version_id=version.rule_version_id,
        rule_version=version.rule_version,
        rule_type=version.rule_type,
        crop=version.crop,
        region=version.region,
        variety_or_group=version.variety_or_group,
        planting_mode=version.planting_mode,
        growth_stage=version.growth_stage,
        condition_expression=_loads(version.condition_expression, {}),
        recommendation_type=version.recommendation_type,
        value_min=version.value_min,
        value_max=version.value_max,
        unit=version.unit,
        rate_basis=version.rate_basis,
        fertilizer_product=version.fertilizer_product,
        nutrient_percent=version.nutrient_percent,
        prohibited_conditions=_loads(version.prohibited_conditions, []),
        warning_text=version.warning_text,
        source_document_id=version.source_document_id,
        source_document_version_id=version.source_document_version_id,
        source_page_start=version.source_page_start,
        source_page_end=version.source_page_end,
        source_chunk_ids=_loads(version.source_chunk_ids_json, []),
        review_status=version.review_status,
        reviewed_by=version.reviewed_by,
        reviewed_at=version.reviewed_at,
        effective_from=version.effective_from.isoformat() if version.effective_from else None,
        effective_to=version.effective_to.isoformat() if version.effective_to else None,
        extraction_model=version.extraction_model,
        extraction_prompt_version=version.extraction_prompt_version,
        supersedes_rule_version_id=version.supersedes_rule_version_id,
        created_at=version.created_at,
    )


def _validate_source_reference(db: Session, *, org_id: str, payload: AgronomicRuleCreate) -> None:
    values = (
        payload.source_document_id,
        payload.source_document_version_id,
        payload.source_page_start,
        payload.source_page_end,
    )
    if not any(value is not None for value in values) and not payload.source_chunk_ids:
        return
    if not all(value is not None for value in values):
        raise HTTPException(status_code=422, detail={"error": "complete_source_document_version_pages_required"})
    document = db.get(KnowledgeDocument, payload.source_document_id)
    version = db.get(KnowledgeDocumentVersion, payload.source_document_version_id)
    if not document or document.org_id != org_id or not version or version.document_id != document.document_id:
        raise HTTPException(status_code=422, detail={"error": "invalid_rule_source_document_version"})
    pages = list(
        db.scalars(
            select(KnowledgePage.page_number).where(
                KnowledgePage.document_version_id == version.version_id,
                KnowledgePage.page_number >= payload.source_page_start,
                KnowledgePage.page_number <= payload.source_page_end,
            )
        )
    )
    expected_page_count = payload.source_page_end - payload.source_page_start + 1
    if len(set(pages)) != expected_page_count:
        raise HTTPException(status_code=422, detail={"error": "rule_source_page_not_found"})
    if payload.source_chunk_ids:
        chunks = list(
            db.scalars(
                select(KnowledgeChunk).where(KnowledgeChunk.chunk_id.in_(payload.source_chunk_ids))
            )
        )
        if len(chunks) != len(set(payload.source_chunk_ids)):
            raise HTTPException(status_code=422, detail={"error": "rule_source_chunk_not_found"})
        if any(
            chunk.document_version_id != version.version_id
            or chunk.page_start < payload.source_page_start
            or chunk.page_end > payload.source_page_end
            for chunk in chunks
        ):
            raise HTTPException(status_code=422, detail={"error": "rule_source_chunk_out_of_page_scope"})


def create_candidate_rule(
    db: Session,
    *,
    payload: AgronomicRuleCreate,
    org_id: str,
    user_id: str,
) -> AgronomicRuleVersionPublic:
    _validate_source_reference(db, org_id=org_id, payload=payload)
    rule: AgronomicRule | None = None
    if payload.rule_id:
        rule = db.get(AgronomicRule, payload.rule_id)
        if rule and rule.org_id != org_id:
            raise HTTPException(status_code=404, detail="agronomic rule not found")
    if rule:
        current = db.get(AgronomicRuleVersion, rule.current_version_id)
        next_version = (current.rule_version if current else 0) + 1
        supersedes = current.rule_version_id if current else None
    else:
        rule = AgronomicRule(
            rule_id=payload.rule_id or _id("ag_rule"),
            org_id=org_id,
            rule_type=payload.rule_type,
            crop=payload.crop,
            current_version_id="pending",
            created_by=user_id,
        )
        db.add(rule)
        db.flush()
        next_version = 1
        supersedes = None
    version = AgronomicRuleVersion(
        rule_version_id=_id("ag_rule_ver"),
        rule_id=rule.rule_id,
        org_id=org_id,
        rule_version=next_version,
        rule_type=payload.rule_type,
        crop=payload.crop,
        region=payload.region,
        variety_or_group=payload.variety_or_group,
        planting_mode=payload.planting_mode,
        growth_stage=payload.growth_stage,
        condition_expression=json.dumps(payload.condition_expression, ensure_ascii=False, sort_keys=True),
        recommendation_type=payload.recommendation_type,
        value_min=payload.value_min,
        value_max=payload.value_max,
        unit=payload.unit,
        rate_basis=payload.rate_basis,
        fertilizer_product=payload.fertilizer_product,
        nutrient_percent=payload.nutrient_percent,
        prohibited_conditions=json.dumps(payload.prohibited_conditions, ensure_ascii=False),
        warning_text=payload.warning_text,
        source_document_id=payload.source_document_id,
        source_document_version_id=payload.source_document_version_id,
        source_page_start=payload.source_page_start,
        source_page_end=payload.source_page_end,
        source_chunk_ids_json=json.dumps(payload.source_chunk_ids, ensure_ascii=False),
        review_status="CANDIDATE",
        effective_from=_parse_date(payload.effective_from),
        effective_to=_parse_date(payload.effective_to),
        extraction_model=payload.extraction_model,
        extraction_prompt_version=payload.extraction_prompt_version,
        supersedes_rule_version_id=supersedes,
    )
    rule.current_version_id = version.rule_version_id
    rule.rule_type = payload.rule_type
    rule.crop = payload.crop
    db.add(version)
    db.flush()
    if payload.source_document_id and payload.source_document_version_id and payload.source_page_start and payload.source_page_end:
        if payload.source_chunk_ids:
            for chunk_id in payload.source_chunk_ids:
                chunk = db.get(KnowledgeChunk, chunk_id)
                db.add(
                    AgronomicRuleEvidence(
                        evidence_id=_id("ag_evidence"),
                        rule_version_id=version.rule_version_id,
                        document_id=payload.source_document_id,
                        document_version_id=payload.source_document_version_id,
                        page_start=chunk.page_start if chunk else payload.source_page_start,
                        page_end=chunk.page_end if chunk else payload.source_page_end,
                        chunk_id=chunk_id,
                        evidence_text=chunk.chunk_text[:1000] if chunk else None,
                    )
                )
        else:
            db.add(
                AgronomicRuleEvidence(
                    evidence_id=_id("ag_evidence"),
                    rule_version_id=version.rule_version_id,
                    document_id=payload.source_document_id,
                    document_version_id=payload.source_document_version_id,
                    page_start=payload.source_page_start,
                    page_end=payload.source_page_end,
                    chunk_id=None,
                )
            )
    db.commit()
    db.refresh(version)
    return _public(version)


def get_rule(db: Session, *, rule_id: str, org_id: str) -> AgronomicRuleVersionPublic:
    rule = db.get(AgronomicRule, rule_id)
    if not rule or rule.org_id != org_id:
        raise HTTPException(status_code=404, detail="agronomic rule not found")
    version = db.get(AgronomicRuleVersion, rule.current_version_id)
    if not version:
        raise HTTPException(status_code=404, detail="agronomic rule version not found")
    return _public(version)


def list_rules(
    db: Session,
    *,
    org_id: str,
    crop: str | None = None,
    region: str | None = None,
    review_status: str | None = None,
) -> AgronomicRuleList:
    query = (
        select(AgronomicRuleVersion)
        .join(AgronomicRule, AgronomicRule.current_version_id == AgronomicRuleVersion.rule_version_id)
        .where(AgronomicRule.org_id == org_id)
        .order_by(AgronomicRuleVersion.created_at.desc())
    )
    if crop:
        query = query.where(AgronomicRuleVersion.crop == crop)
    if region:
        query = query.where(AgronomicRuleVersion.region == region)
    if review_status:
        query = query.where(AgronomicRuleVersion.review_status == review_status.upper())
    items = list(db.scalars(query))
    return AgronomicRuleList(total=len(items), items=[_public(item) for item in items])


def _validate_approval_evidence(db: Session, version: AgronomicRuleVersion) -> None:
    if not (
        version.source_document_id
        and version.source_document_version_id
        and version.source_page_start
        and version.source_page_end
    ):
        raise HTTPException(status_code=422, detail={"error": "approved_rule_requires_source_and_pages"})
    if (version.value_min is not None or version.value_max is not None) and not (version.unit and version.rate_basis):
        raise HTTPException(status_code=422, detail={"error": "approved_numeric_rule_requires_unit_and_rate_basis"})
    document = db.get(KnowledgeDocument, version.source_document_id)
    document_version = db.get(KnowledgeDocumentVersion, version.source_document_version_id)
    if not document or document.org_id != version.org_id or not document_version or document_version.document_id != document.document_id:
        raise HTTPException(status_code=422, detail={"error": "approved_rule_source_unavailable"})
    evidence = list(
        db.scalars(
            select(AgronomicRuleEvidence).where(
                AgronomicRuleEvidence.rule_version_id == version.rule_version_id
            )
        )
    )
    if not evidence:
        raise HTTPException(status_code=422, detail={"error": "approved_rule_requires_evidence_record"})
    evidence_text = " ".join(item.evidence_text or "" for item in evidence)
    if any(
        marker in evidence_text
        for marker in (
            "ENGINEERING_KB_FIXTURE",
            "NOT_PRODUCTION_KNOWLEDGE",
            "NOT_FINAL_THESIS_DATASET",
            "NO_AGRONOMIC_AUTHORITY",
        )
    ):
        raise HTTPException(status_code=422, detail={"error": "engineering_fixture_cannot_be_approved"})


def review_rule(
    db: Session,
    *,
    rule_id: str,
    review_status: str,
    org_id: str,
    user_id: str,
    role: str,
) -> AgronomicRuleVersionPublic:
    if role not in GOVERNANCE_ROLES:
        raise HTTPException(status_code=403, detail="rule review requires organization administrator")
    rule = db.get(AgronomicRule, rule_id)
    if not rule or rule.org_id != org_id:
        raise HTTPException(status_code=404, detail="agronomic rule not found")
    version = db.get(AgronomicRuleVersion, rule.current_version_id)
    if not version:
        raise HTTPException(status_code=404, detail="agronomic rule version not found")
    target = review_status.upper()
    if target == "APPROVED":
        _validate_approval_evidence(db, version)
    version.review_status = target
    version.reviewed_by = user_id
    version.reviewed_at = utc_now()
    db.commit()
    db.refresh(version)
    return _public(version)


def find_approved_rules(
    db: Session,
    *,
    org_id: str,
    rule_type: str,
    crop: str = "rice",
    region: str | None = None,
) -> list[AgronomicRuleVersion]:
    query = select(AgronomicRuleVersion).where(
        AgronomicRuleVersion.org_id == org_id,
        AgronomicRuleVersion.rule_type == rule_type,
        AgronomicRuleVersion.crop == crop,
        AgronomicRuleVersion.review_status == "APPROVED",
    )
    if region:
        query = query.where(
            (AgronomicRuleVersion.region == region) | (AgronomicRuleVersion.region.is_(None))
        )
    today = date.today()
    query = query.where(
        (AgronomicRuleVersion.effective_from.is_(None)) | (AgronomicRuleVersion.effective_from <= today),
        (AgronomicRuleVersion.effective_to.is_(None)) | (AgronomicRuleVersion.effective_to >= today),
    )
    return list(db.scalars(query.order_by(AgronomicRuleVersion.rule_version.desc())))
