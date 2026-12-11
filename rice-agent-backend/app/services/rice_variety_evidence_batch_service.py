from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from typing import Any, Iterable

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    KnowledgeDocument,
    RiceVariety,
    RiceVarietyAlias,
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyEvidenceLink,
    RiceVarietyNameObservation,
    RiceVarietyReviewBatch,
    RiceVarietyReviewDecision,
    utc_now,
)


EVIDENCE_BATCH_TYPE = "ENGINEERING_SCALABILITY_TRIAL"
NO_AUTOMATIC_APPROVAL = "NO_AUTOMATIC_APPROVAL"
NOT_FINAL_THESIS_DATASET = "NOT_FINAL_THESIS_DATASET"
RECOMMENDED_DOCUMENT_TYPES = [
    "OFFICIAL_APPROVAL_NOTICE",
    "VARIETY_APPROVAL_DOCUMENT",
    "REGIONAL_TRIAL_REPORT",
    "PRODUCTION_TRIAL_REPORT",
    "BREEDING_ARTICLE",
    "CULTIVATION_TECHNOLOGY_ARTICLE",
]


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _stable_id(prefix: str, *parts: object) -> str:
    material = "\x1f".join(str(part) for part in parts).encode("utf-8")
    return f"{prefix}_{hashlib.sha256(material).hexdigest()[:32]}"


def _group(items: Iterable[Any], key: str = "variety_id") -> dict[str, list[Any]]:
    grouped: defaultdict[str, list[Any]] = defaultdict(list)
    for item in items:
        grouped[str(getattr(item, key))].append(item)
    return grouped


def _latest_real_decisions(items: list[RiceVarietyReviewDecision]) -> dict[tuple[str, str, str], RiceVarietyReviewDecision]:
    latest: dict[tuple[str, str, str], RiceVarietyReviewDecision] = {}
    for item in sorted(items, key=lambda row: (row.reviewed_at, row.review_decision_id), reverse=True):
        latest.setdefault((item.target_entity_type, item.target_entity_id, item.review_scope), item)
    return latest


def _scope_status(decisions: dict[tuple[str, str, str], RiceVarietyReviewDecision], scope: str) -> str:
    rows = [item for key, item in decisions.items() if key[2] == scope]
    if not rows:
        return "UNREVIEWED"
    approved = next((item for item in rows if item.decision == "APPROVED"), None)
    return approved.decision if approved else rows[0].decision


def _candidate_field_rows(
    variety: RiceVariety,
    characteristics: list[RiceVarietyCharacteristicVersion],
    cultivation: list[RiceVarietyCultivationParameterVersion],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for version in characteristics:
        for field_name, detail in _loads(version.value_details, {}).items():
            rows.append(
                {
                    "variety_id": variety.variety_id,
                    "canonical_name": variety.canonical_name,
                    "source_layer": "CHARACTERISTIC",
                    "version_id": version.characteristic_version_id,
                    "field_name": field_name,
                    "raw_value": detail.get("raw_value"),
                    "normalized_value": detail.get("normalized_value"),
                    "unit": detail.get("unit"),
                    "parse_status": detail.get("parse_status"),
                    "condition_text": detail.get("condition_text"),
                    "review_status": version.review_status,
                }
            )
    for version in cultivation:
        for field_name, detail in _loads(version.value_details, {}).items():
            rows.append(
                {
                    "variety_id": variety.variety_id,
                    "canonical_name": variety.canonical_name,
                    "source_layer": "CULTIVATION",
                    "version_id": version.parameter_version_id,
                    "field_name": field_name,
                    "raw_value": detail.get("raw_value"),
                    "normalized_value": detail.get("normalized_value"),
                    "unit": detail.get("unit"),
                    "parse_status": detail.get("parse_status"),
                    "condition_text": detail.get("condition_text"),
                    "review_status": version.review_status,
                    "year": version.production_trial_year,
                    "region": version.region_raw,
                }
            )
    return rows


def build_evidence_inventory(
    db: Session,
    *,
    org_id: str,
    target_canonical_names: list[str],
    control_canonical_names: list[str],
) -> dict[str, Any]:
    """Build one bounded-query inventory without mutating candidates, links, or decisions."""
    if len(target_canonical_names) != len(set(target_canonical_names)):
        raise ValueError("target canonical names must be unique")
    varieties = list(
        db.scalars(
            select(RiceVariety).where(
                RiceVariety.org_id == org_id,
                RiceVariety.canonical_name.in_(target_canonical_names),
            )
        )
    )
    by_name = {item.canonical_name: item for item in varieties}
    missing = [name for name in target_canonical_names if name not in by_name]
    if missing:
        raise ValueError(f"target varieties do not resolve by exact canonical name: {missing}")
    ordered = [by_name[name] for name in target_canonical_names]
    ids = [item.variety_id for item in ordered]
    control_ids = {by_name[name].variety_id for name in control_canonical_names}

    approvals = _group(list(db.scalars(select(RiceVarietyApproval).where(RiceVarietyApproval.variety_id.in_(ids)))))
    aliases = _group(list(db.scalars(select(RiceVarietyAlias).where(RiceVarietyAlias.variety_id.in_(ids)))))
    observations = _group(
        list(db.scalars(select(RiceVarietyNameObservation).where(RiceVarietyNameObservation.variety_id.in_(ids))))
    )
    characteristics = _group(
        list(db.scalars(select(RiceVarietyCharacteristicVersion).where(RiceVarietyCharacteristicVersion.variety_id.in_(ids))))
    )
    cultivation = _group(
        list(
            db.scalars(
                select(RiceVarietyCultivationParameterVersion).where(
                    RiceVarietyCultivationParameterVersion.variety_id.in_(ids)
                )
            )
        )
    )
    issues = _group(list(db.scalars(select(RiceVarietyDataIssue).where(RiceVarietyDataIssue.variety_id.in_(ids)))))
    links = _group(list(db.scalars(select(RiceVarietyEvidenceLink).where(RiceVarietyEvidenceLink.variety_id.in_(ids)))))
    decisions = _group(
        list(
            db.scalars(
                select(RiceVarietyReviewDecision).where(
                    RiceVarietyReviewDecision.variety_id.in_(ids),
                    RiceVarietyReviewDecision.is_engineering_fixture.is_(False),
                )
            )
        )
    )
    document_ids = {link.source_document_id for item in links.values() for link in item if link.source_document_id}
    documents = {
        item.document_id: item
        for item in (
            db.scalars(select(KnowledgeDocument).where(KnowledgeDocument.document_id.in_(document_ids)))
            if document_ids
            else []
        )
    }

    matrix: list[dict[str, Any]] = []
    candidate_fields: list[dict[str, Any]] = []
    manual_review_queue: list[dict[str, Any]] = []
    evidence_acquisition_queue: list[dict[str, Any]] = []
    alias_candidates: list[dict[str, Any]] = []
    evidence_field_rows: list[dict[str, Any]] = []
    conflicts_and_multiple: list[dict[str, Any]] = []
    data_quality_issues: list[dict[str, Any]] = []

    for variety in ordered:
        variety_id = variety.variety_id
        variety_approvals = approvals[variety_id]
        approved_approval = next((item for item in variety_approvals if item.review_status == "APPROVED"), None)
        selected_approval = approved_approval or (variety_approvals[0] if len(variety_approvals) == 1 else None)
        variety_links = links[variety_id]
        variety_decisions = _latest_real_decisions(decisions[variety_id])
        identity_status = _scope_status(variety_decisions, "VARIETY_IDENTITY")
        approval_status = _scope_status(variety_decisions, "APPROVAL_METADATA")
        is_control = variety_id in control_ids
        review_locked = is_control and identity_status == "APPROVED" and approval_status == "APPROVED"
        if is_control and not review_locked:
            raise ValueError(f"control variety is not fully reviewed: {variety.canonical_name}")

        linked_document_ids = {item.source_document_id for item in variety_links if item.source_document_id in documents}
        page_verified_scopes = {item.review_scope for item in variety_links if item.evidence_status == "PAGE_VERIFIED"}
        if review_locked:
            inventory_status = "ALREADY_REVIEWED_LOCKED"
        elif linked_document_ids and {"VARIETY_IDENTITY", "APPROVAL_METADATA"}.issubset(page_verified_scopes):
            inventory_status = "FULL_PDF_EVIDENCE" if len(page_verified_scopes) >= 4 else "PARTIAL_PDF_EVIDENCE"
        elif linked_document_ids:
            inventory_status = "PARTIAL_PDF_EVIDENCE"
        elif characteristics[variety_id] or cultivation[variety_id]:
            inventory_status = "EXCEL_ONLY"
        else:
            inventory_status = "NO_MATCHING_EVIDENCE"

        open_issues = [item for item in issues[variety_id] if item.status != "RESOLVED"]
        conflict_fields: set[str] = set()
        multiple_fields: set[str] = set()
        for link in variety_links:
            for detail in _loads(link.evidence_details_json, []):
                row = {
                    "variety_id": variety_id,
                    "canonical_name": variety.canonical_name,
                    "target_entity_type": link.target_entity_type,
                    "target_entity_id": link.target_entity_id,
                    "review_scope": link.review_scope,
                    "evidence_status": link.evidence_status,
                    "citation_label": link.citation_label,
                    **detail,
                }
                evidence_field_rows.append(row)
                if detail.get("evidence_strength") == "MULTIPLE_CONTEXT_VALUES":
                    multiple_fields.add(str(detail.get("field_name")))
                    conflicts_and_multiple.append({**row, "risk_type": "SAME_DOCUMENT_MULTIPLE_VALUE_CONTEXTS"})
                if detail.get("comparison_status") == "CONFLICT":
                    conflict_fields.add(str(detail.get("field_name")))
                    conflicts_and_multiple.append({**row, "risk_type": "CONFLICT"})
        conflict_count = sum(item.issue_type == "CONFLICTING_SOURCE_ROWS" for item in open_issues) + len(conflict_fields)
        for issue in open_issues:
            issue_row = {
                "variety_id": variety_id,
                "canonical_name": variety.canonical_name,
                "issue_id": issue.issue_id,
                "issue_type": issue.issue_type,
                "field_name": issue.field_name,
                "severity": issue.severity,
                "status": issue.status,
                "description": issue.description,
                "recommended_action": issue.recommended_action,
            }
            data_quality_issues.append(issue_row)
            if issue.issue_type == "CONFLICTING_SOURCE_ROWS":
                conflicts_and_multiple.append({**issue_row, "risk_type": "CONFLICT"})

        fields = _candidate_field_rows(variety, characteristics[variety_id], cultivation[variety_id])
        candidate_fields.extend(fields)
        acquisition_needed = not linked_document_ids and not review_locked
        recommended_scopes: list[str] = []
        blocking_reasons: list[str] = []
        if not review_locked:
            if inventory_status == "EXCEL_ONLY":
                recommended_scopes.extend(
                    ["VARIETY_IDENTITY_REVIEW_WITH_LIMITATIONS", "APPROVAL_METADATA_REVIEW_WITH_LIMITATIONS"]
                )
                blocking_reasons.append("FORMAL_DOCUMENT_EVIDENCE_MISSING")
            else:
                recommended_scopes.extend(["VARIETY_IDENTITY", "APPROVAL_METADATA"])
            if aliases[variety_id]:
                blocking_reasons.append("ALIAS_AMBIGUITY")
            if conflict_count:
                recommended_scopes.append("AGRONOMIC_NUMERIC_QUERY")
                blocking_reasons.append("OPEN_FIELD_CONFLICT")

        matrix.append(
            {
                "variety_id": variety_id,
                "canonical_name": variety.canonical_name,
                "approval_number": selected_approval.approval_number if selected_approval else None,
                "identity_status": identity_status,
                "approval_metadata_status": approval_status,
                "pdf_document_count": len(linked_document_ids),
                "evidence_link_count": len(variety_links),
                "excel_characteristic_count": len(characteristics[variety_id]),
                "excel_cultivation_version_count": len(cultivation[variety_id]),
                "issue_count": len(open_issues),
                "conflict_count": conflict_count,
                "multiple_context_count": len(multiple_fields),
                "evidence_inventory_status": inventory_status,
                "review_required": not review_locked,
                "review_locked": review_locked,
                "evidence_acquisition_needed": acquisition_needed,
                "recommended_review_scope": recommended_scopes,
                "blocking_reasons": blocking_reasons,
                "raw_names": sorted({item.raw_name for item in observations[variety_id]}),
                "alias_candidates": sorted(item.alias_name for item in aliases[variety_id]),
                "years": sorted({item.production_trial_year for item in cultivation[variety_id] if item.production_trial_year}),
                "regions": sorted({item.region_raw for item in cultivation[variety_id] if item.region_raw}),
                "candidate_field_count": len(fields),
            }
        )

        for alias in aliases[variety_id]:
            alias_candidates.append(
                {
                    "variety_id": variety_id,
                    "canonical_name": variety.canonical_name,
                    "alias_id": alias.alias_id,
                    "alias_name": alias.alias_name,
                    "alias_type": alias.alias_type,
                    "review_status": alias.review_status,
                    "source_raw_row_ids": _loads(alias.source_raw_row_ids, []),
                }
            )

        if not review_locked:
            manual_review_queue.append(
                {
                    "review_scope": "VARIETY_IDENTITY",
                    "target_entity_type": "RICE_VARIETY",
                    "target_entity_id": variety_id,
                    "evidence_status": "EXCEL_ONLY" if not linked_document_ids else "PAGE_VERIFIED",
                    "current_decision": identity_status if identity_status != "UNREVIEWED" else "",
                    "decision": "",
                    "reviewer": "",
                    "comment": "",
                    "variety_id": variety_id,
                    "canonical_name": variety.canonical_name,
                    "review_locked": False,
                    "queue_reason": "UNREVIEWED_IDENTITY",
                }
            )
            if selected_approval is not None:
                manual_review_queue.append(
                    {
                        "review_scope": "APPROVAL_METADATA",
                        "target_entity_type": "RICE_VARIETY_APPROVAL",
                        "target_entity_id": selected_approval.approval_id,
                        "evidence_status": "EXCEL_ONLY" if not linked_document_ids else "PAGE_VERIFIED",
                        "current_decision": approval_status if approval_status != "UNREVIEWED" else "",
                        "decision": "",
                        "reviewer": "",
                        "comment": "",
                        "variety_id": variety_id,
                        "canonical_name": variety.canonical_name,
                        "review_locked": False,
                        "queue_reason": "UNREVIEWED_APPROVAL_METADATA",
                    }
                )
            for alias in aliases[variety_id]:
                if alias.review_status != "APPROVED":
                    manual_review_queue.append(
                        {
                            "review_scope": "VARIETY_ALIAS",
                            "target_entity_type": "RICE_VARIETY_ALIAS",
                            "target_entity_id": alias.alias_id,
                            "evidence_status": "EXCEL_ONLY",
                            "current_decision": "",
                            "decision": "",
                            "reviewer": "",
                            "comment": "",
                            "variety_id": variety_id,
                            "canonical_name": variety.canonical_name,
                            "review_locked": False,
                            "queue_reason": "ALIAS_AMBIGUITY",
                        }
                    )
            queued_field_keys: set[tuple[str, str, str]] = set()
            for field_row in evidence_field_rows:
                if field_row["variety_id"] != variety_id:
                    continue
                if not field_row.get("manual_review_required"):
                    continue
                if field_row.get("comparison_status") not in {"CONFLICT", "MULTIPLE_CONTEXT_VALUES"}:
                    continue
                queue_key = (
                    str(field_row["target_entity_id"]),
                    str(field_row.get("field_name") or ""),
                    str(field_row.get("comparison_status") or ""),
                )
                if queue_key in queued_field_keys:
                    continue
                queued_field_keys.add(queue_key)
                manual_review_queue.append(
                    {
                        "review_scope": field_row["review_scope"],
                        "target_entity_type": field_row["target_entity_type"],
                        "target_entity_id": field_row["target_entity_id"],
                        "evidence_status": field_row["evidence_status"],
                        "current_decision": "",
                        "decision": "",
                        "reviewer": "",
                        "comment": "",
                        "variety_id": variety_id,
                        "canonical_name": variety.canonical_name,
                        "review_locked": False,
                        "queue_reason": field_row["comparison_status"],
                        "field_name": field_row.get("field_name"),
                        "comparison_status": field_row.get("comparison_status"),
                    }
                )

        if acquisition_needed:
            known_year = selected_approval.approval_year if selected_approval else None
            known_region = selected_approval.approval_region if selected_approval else None
            search_name = variety.canonical_name.split("（", 1)[0]
            evidence_acquisition_queue.append(
                {
                    "variety_name": variety.canonical_name,
                    "variety_id": variety_id,
                    "approval_number": selected_approval.approval_number if selected_approval else None,
                    "current_evidence_status": inventory_status,
                    "missing_evidence_scope": "IDENTITY,APPROVAL_METADATA,DESCRIPTIVE_CHARACTERISTICS,AGRONOMIC_NUMERIC_QUERY",
                    "recommended_document_type": RECOMMENDED_DOCUMENT_TYPES,
                    "recommended_search_terms": [
                        f"{search_name} 审定",
                        f"{search_name} 审定编号",
                        f"{search_name} 栽培技术 PDF",
                    ],
                    "known_breeder_or_organization": None,
                    "known_year": known_year,
                    "known_region": known_region,
                    "priority": "HIGH" if aliases[variety_id] else "MEDIUM",
                    "notes": "仅为待找资料建议，未声称已找到对应文献。",
                }
            )

    status_counts = Counter(item["evidence_inventory_status"] for item in matrix)
    total_candidate_fields = len(candidate_fields)
    manual_fields = len(manual_review_queue)
    reduction_rate = round(1 - manual_fields / total_candidate_fields, 6) if total_candidate_fields else 0.0
    return {
        "target_variety_ids": ids,
        "control_variety_ids": [item.variety_id for item in ordered if item.variety_id in control_ids],
        "new_variety_ids": [item.variety_id for item in ordered if item.variety_id not in control_ids],
        "matrix": matrix,
        "candidate_fields": candidate_fields,
        "manual_review_queue": manual_review_queue,
        "evidence_acquisition_queue": evidence_acquisition_queue,
        "alias_candidates": alias_candidates,
        "pdf_evidence_fields": evidence_field_rows,
        "conflicts_and_multiple": conflicts_and_multiple,
        "data_quality_issues": data_quality_issues,
        "evidence_status_counts": dict(sorted(status_counts.items())),
        "total_candidate_fields": total_candidate_fields,
        "fields_requiring_manual_review": manual_fields,
        "manual_review_reduction_rate": reduction_rate,
        "missing_evidence_count": len(evidence_acquisition_queue),
        "locked_control_count": sum(item["review_locked"] for item in matrix),
        "approved_new_count": 0,
    }


def create_or_reuse_evidence_batch(
    db: Session,
    *,
    org_id: str,
    import_batch_id: str,
    batch_code: str,
    title: str,
    created_by: str,
    inventory: dict[str, Any],
    batch_version: int = 1,
) -> tuple[RiceVarietyReviewBatch, bool]:
    batch_id = _stable_id("rv_evidence_batch", org_id, batch_code)
    policy = {
        "batch_type": EVIDENCE_BATCH_TYPE,
        "batch_version": batch_version,
        "target_variety_ids": inventory["target_variety_ids"],
        "control_variety_ids": inventory["control_variety_ids"],
        "new_variety_ids": inventory["new_variety_ids"],
        "processing_status": "COMPLETED",
        "review_status": "CANDIDATES_ONLY",
        "safety_markers": [NOT_FINAL_THESIS_DATASET, NO_AUTOMATIC_APPROVAL],
    }
    statistics = {
        "batch_status": "COMPLETED",
        "variety_count": len(inventory["target_variety_ids"]),
        "evidence_status_counts": inventory["evidence_status_counts"],
        "review_queue_count": inventory["fields_requiring_manual_review"],
        "missing_evidence_count": inventory["missing_evidence_count"],
        "approved_new_count": 0,
        "locked_control_count": inventory["locked_control_count"],
        "total_candidate_fields": inventory["total_candidate_fields"],
        "fields_requiring_manual_review": inventory["fields_requiring_manual_review"],
        "manual_review_reduction_rate": inventory["manual_review_reduction_rate"],
        "algorithm_default_approved_count": 0,
        "conflict_rule_input_approved_count": 0,
    }
    snapshot_sha = hashlib.sha256(_dump({"policy": policy, "matrix": inventory["matrix"], "statistics": statistics}).encode("utf-8")).hexdigest()
    policy["snapshot_sha256"] = snapshot_sha
    existing = db.get(RiceVarietyReviewBatch, batch_id)
    if existing is not None:
        existing_policy = _loads(existing.selection_policy_json, {})
        if existing_policy.get("snapshot_sha256") != snapshot_sha:
            raise RuntimeError("existing evidence batch snapshot differs; create a versioned batch code")
        return existing, True
    batch = RiceVarietyReviewBatch(
        review_batch_id=batch_id,
        org_id=org_id,
        import_batch_id=import_batch_id,
        batch_code=batch_code,
        title=title,
        status="COMPLETED",
        selection_policy_json=_dump(policy),
        shortlist_json=_dump(inventory["matrix"]),
        excluded_high_risk_json="[]",
        statistics_json=_dump(statistics),
        created_by=created_by,
        completed_at=utc_now(),
    )
    db.add(batch)
    db.commit()
    return batch, False


def serialize_evidence_batch(batch: RiceVarietyReviewBatch) -> dict[str, Any]:
    policy = _loads(batch.selection_policy_json, {})
    statistics = _loads(batch.statistics_json, {})
    return {
        "batch_id": batch.review_batch_id,
        "batch_code": batch.batch_code,
        "batch_type": policy.get("batch_type"),
        "batch_version": policy.get("batch_version"),
        "created_at": batch.created_at.isoformat(),
        "batch_status": statistics.get("batch_status", batch.status),
        "variety_count": statistics.get("variety_count", 0),
        "evidence_status_counts": statistics.get("evidence_status_counts", {}),
        "review_queue_count": statistics.get("review_queue_count", 0),
        "missing_evidence_count": statistics.get("missing_evidence_count", 0),
        "approved_new_count": statistics.get("approved_new_count", 0),
        "locked_control_count": statistics.get("locked_control_count", 0),
        "target_variety_ids": policy.get("target_variety_ids", []),
        "control_variety_ids": policy.get("control_variety_ids", []),
        "new_variety_ids": policy.get("new_variety_ids", []),
        "processing_status": policy.get("processing_status"),
        "review_status": policy.get("review_status"),
        "safety_markers": policy.get("safety_markers", []),
        "statistics": statistics,
        "varieties": _loads(batch.shortlist_json, []),
    }


def list_evidence_batches(db: Session, *, org_id: str) -> dict[str, Any]:
    batches = list(
        db.scalars(
            select(RiceVarietyReviewBatch)
            .where(RiceVarietyReviewBatch.org_id == org_id)
            .order_by(RiceVarietyReviewBatch.created_at.desc())
        )
    )
    items = [
        serialize_evidence_batch(batch)
        for batch in batches
        if _loads(batch.selection_policy_json, {}).get("batch_type") == EVIDENCE_BATCH_TYPE
    ]
    return {"items": items, "total": len(items)}


def get_evidence_batch(db: Session, *, batch_id: str, org_id: str) -> dict[str, Any]:
    batch = db.get(RiceVarietyReviewBatch, batch_id)
    if batch is None or batch.org_id != org_id:
        raise HTTPException(status_code=404, detail="rice variety evidence batch not found")
    if _loads(batch.selection_policy_json, {}).get("batch_type") != EVIDENCE_BATCH_TYPE:
        raise HTTPException(status_code=404, detail="rice variety evidence batch not found")
    return serialize_evidence_batch(batch)
