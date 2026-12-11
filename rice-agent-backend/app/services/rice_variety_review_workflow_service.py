from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    RiceVariety,
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyNameObservation,
    RiceVarietyRecordLink,
    RiceVarietyReviewBatch,
    utc_now,
)


REVIEW_BATCH_CODE = "SCOPED_REVIEW_20260806_HIGH_VALUE_20"
HIGH_RISK_ISSUES = {
    "CONFLICTING_SOURCE_ROWS",
    "SAME_NAME_MULTIPLE_APPROVAL_NUMBERS",
    "PLACEHOLDER_34",
    "OCR_SUSPECTED_DAMAGED_TEXT",
    "AGRONOMIC_VALUE_OUTLIER",
    "PERCENT_OUT_OF_RANGE",
    "YEAR_MISSING_NEEDS_REVIEW",
}
MISSING_PARSE_STATUSES = {
    "MISSING",
    "MISSING_EMPTY_STRING",
    "NOT_REPORTED",
    "PLACEHOLDER_34_UNRESOLVED",
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def _stable_id(prefix: str, *parts: object) -> str:
    digest = hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()[:32]
    return f"{prefix}_{digest}"


def _source_ids(items: Iterable[Any]) -> set[str]:
    return {
        raw_id
        for item in items
        for raw_id in _loads(getattr(item, "source_raw_row_ids", "[]"), [])
    }


def _detail_metrics(items: list[Any]) -> tuple[float, float]:
    details = [
        detail
        for item in items
        for detail in _loads(getattr(item, "value_details", "{}"), {}).values()
        if isinstance(detail, dict)
    ]
    if not details:
        return 0.0, 0.0
    reported = [detail for detail in details if detail.get("parse_status") not in MISSING_PARSE_STATUSES]
    parsed = [detail for detail in reported if str(detail.get("parse_status", "")).startswith("PARSED")]
    return round(len(reported) / len(details), 4), round(len(parsed) / max(1, len(reported)), 4)


def _diverse_take(items: list[dict[str, Any]], *, count: int, score_field: str) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    remaining = list(items)
    used_years: set[int] = set()
    used_types: set[str] = set()
    used_regions: set[str] = set()
    while remaining and len(selected) < count:
        ranked = []
        for item in remaining:
            diversity_bonus = 0.0
            latest_year = item.get("latest_year")
            variety_type = item.get("indica_japonica_type") or item.get("hybrid_type") or "UNKNOWN"
            regions = set(item.get("regions") or [])
            if latest_year and latest_year not in used_years:
                diversity_bonus += 0.03
            if variety_type not in used_types:
                diversity_bonus += 0.02
            if regions - used_regions:
                diversity_bonus += 0.01
            ranked.append((round(item[score_field] + diversity_bonus, 6), item["canonical_name"], item))
        _, _, chosen = sorted(ranked, key=lambda row: (-row[0], row[1]))[0]
        selected.append(chosen)
        remaining = [item for item in remaining if item["variety_id"] != chosen["variety_id"]]
        if chosen.get("latest_year"):
            used_years.add(chosen["latest_year"])
        used_types.add(chosen.get("indica_japonica_type") or chosen.get("hybrid_type") or "UNKNOWN")
        used_regions.update(chosen.get("regions") or [])
    return selected


def build_high_value_shortlist(
    db: Session,
    *,
    org_id: str,
    import_batch_id: str,
) -> dict[str, Any]:
    varieties = list(
        db.scalars(
            select(RiceVariety)
            .where(RiceVariety.org_id == org_id)
            .order_by(RiceVariety.canonical_name)
        )
    )
    approvals_by_variety: dict[str, list[RiceVarietyApproval]] = defaultdict(list)
    for item in db.scalars(select(RiceVarietyApproval)):
        approvals_by_variety[item.variety_id].append(item)
    characteristics_by_variety: dict[str, list[RiceVarietyCharacteristicVersion]] = defaultdict(list)
    for item in db.scalars(
        select(RiceVarietyCharacteristicVersion).where(
            RiceVarietyCharacteristicVersion.source_batch_id == import_batch_id
        )
    ):
        characteristics_by_variety[item.variety_id].append(item)
    cultivation_by_variety: dict[str, list[RiceVarietyCultivationParameterVersion]] = defaultdict(list)
    for item in db.scalars(
        select(RiceVarietyCultivationParameterVersion).where(
            RiceVarietyCultivationParameterVersion.source_batch_id == import_batch_id
        )
    ):
        cultivation_by_variety[item.variety_id].append(item)

    exact_variety_ids = set(
        db.scalars(
            select(RiceVarietyRecordLink.variety_id).where(
                RiceVarietyRecordLink.match_type == "EXACT_NAME_MATCH",
                RiceVarietyRecordLink.variety_id.is_not(None),
            )
        )
    )
    candidate_links = list(
        db.scalars(
            select(RiceVarietyRecordLink).where(
                RiceVarietyRecordLink.match_type.in_(["AMBIGUOUS_MATCH", "ALIAS_CANDIDATE_MATCH", "NORMALIZED_NAME_MATCH"])
            )
        )
    )
    candidate_link_raw_ids = {
        raw_id
        for link in candidate_links
        for raw_id in (link.characteristic_raw_row_id, link.cultivation_raw_row_id)
        if raw_id
    }
    candidate_link_variety_ids = set(
        db.scalars(
            select(RiceVarietyNameObservation.variety_id).where(
                RiceVarietyNameObservation.source_raw_row_id.in_(candidate_link_raw_ids),
                RiceVarietyNameObservation.variety_id.is_not(None),
            )
        )
    ) if candidate_link_raw_ids else set()

    issues = list(
        db.scalars(
            select(RiceVarietyDataIssue).where(RiceVarietyDataIssue.import_batch_id == import_batch_id)
        )
    )
    candidates: list[dict[str, Any]] = []
    for variety in varieties:
        approvals = approvals_by_variety[variety.variety_id]
        characteristics = characteristics_by_variety[variety.variety_id]
        cultivation = cultivation_by_variety[variety.variety_id]
        characteristic_raw_ids = _source_ids(characteristics)
        cultivation_raw_ids = _source_ids(cultivation)
        all_raw_ids = characteristic_raw_ids | cultivation_raw_ids
        variety_issues = [
            issue
            for issue in issues
            if issue.variety_id == variety.variety_id
            or bool(all_raw_ids & set(_loads(issue.source_raw_row_ids, [])))
        ]
        issue_types = sorted({issue.issue_type for issue in variety_issues})
        conflict_count = sum(issue.issue_type == "CONFLICTING_SOURCE_ROWS" for issue in variety_issues)
        years = sorted({item.production_trial_year for item in cultivation if item.production_trial_year is not None})
        regions = sorted({item.region_raw for item in cultivation if item.region_raw})
        char_completeness, char_parse = _detail_metrics(characteristics)
        cult_completeness, cult_parse = _detail_metrics(cultivation)
        total_details = len(characteristics) + len(cultivation)
        completeness_score = round(
            (char_completeness * len(characteristics) + cult_completeness * len(cultivation))
            / max(1, total_details),
            4,
        )
        parse_quality_score = round(
            (char_parse * len(characteristics) + cult_parse * len(cultivation))
            / max(1, total_details),
            4,
        )
        exact_match = variety.variety_id in exact_variety_ids
        unique_approval = len({item.approval_number for item in approvals}) == 1
        latest_year = max(years) if years else None
        blockers: list[str] = []
        if not exact_match or not characteristics or not cultivation:
            blockers.append("NO_EXACT_TWO_TABLE_MATCH")
        if not unique_approval:
            blockers.append("APPROVAL_NUMBER_NOT_UNIQUE")
        if variety.variety_id in candidate_link_variety_ids:
            blockers.append("AMBIGUOUS_OR_ALIAS_NAME_RELATION")
        for issue_type in issue_types:
            if issue_type in HIGH_RISK_ISSUES:
                blockers.append(issue_type)
        if not years:
            blockers.append("PRODUCTION_TRIAL_YEAR_UNAVAILABLE")
        if not regions:
            blockers.append("REGION_UNAVAILABLE")
        blockers = sorted(set(blockers))
        recency_score = 1.0 if latest_year and latest_year >= 2024 else 0.8 if latest_year == 2023 else 0.6 if latest_year == 2022 else 0.3 if latest_year else 0.0
        issue_penalty = min(0.15, len(variety_issues) * 0.005)
        identity_score = round(
            0.25 * float(exact_match)
            + 0.15 * float(unique_approval)
            + 0.20 * char_completeness
            + 0.15 * char_parse
            + 0.10 * float(not blockers)
            + 0.10 * recency_score
            + 0.05 * float(bool(years and regions))
            - issue_penalty,
            4,
        )
        numeric_score = round(
            0.25 * float(exact_match)
            + 0.20 * cult_completeness
            + 0.20 * cult_parse
            + 0.15 * recency_score
            + 0.10 * float(bool(years and regions))
            + 0.10 * float(not blockers)
            - issue_penalty,
            4,
        )
        reasons = []
        if exact_match:
            reasons.append("EXACT_NAME_PRESENT_IN_BOTH_TABLES")
        if unique_approval:
            reasons.append("UNIQUE_APPROVAL_NUMBER")
        if latest_year and latest_year >= 2022:
            reasons.append("RECENT_2022_TO_2024_TRIAL_DATA")
        if char_completeness >= 0.75:
            reasons.append("HIGH_CHARACTERISTIC_COMPLETENESS")
        if cult_completeness >= 0.65:
            reasons.append("HIGH_CULTIVATION_COMPLETENESS")
        if char_parse >= 0.8 and cult_parse >= 0.8:
            reasons.append("KEY_FIELDS_PARSE_CLEANLY")
        candidates.append({
            "variety_id": variety.variety_id,
            "canonical_name": variety.canonical_name,
            "normalized_name": variety.normalized_name,
            "approval_number": approvals[0].approval_number if unique_approval and approvals else None,
            "approval_ids": sorted(item.approval_id for item in approvals),
            "characteristic_version_ids": sorted(item.characteristic_version_id for item in characteristics),
            "cultivation_parameter_version_ids": sorted(item.parameter_version_id for item in cultivation),
            "characteristic_row_ids": sorted(characteristic_raw_ids),
            "cultivation_row_ids": sorted(cultivation_raw_ids),
            "years": years,
            "latest_year": latest_year,
            "regions": regions,
            "indica_japonica_type": variety.indica_japonica_type,
            "hybrid_type": variety.hybrid_type,
            "characteristic_completeness_score": char_completeness,
            "cultivation_completeness_score": cult_completeness,
            "completeness_score": completeness_score,
            "parse_quality_score": parse_quality_score,
            "issue_count": len(variety_issues),
            "issue_types": issue_types,
            "conflict_count": conflict_count,
            "evidence_status": "EXCEL_ONLY",
            "identity_selection_score": identity_score,
            "numeric_selection_score": numeric_score,
            "selection_reasons": reasons,
            "blocking_reasons": blockers,
            "recommended_review_scope": [],
            "selection_group": None,
        })

    eligible = [item for item in candidates if not item["blocking_reasons"]]
    group_a = _diverse_take(eligible, count=10, score_field="identity_selection_score")
    group_a_ids = {item["variety_id"] for item in group_a}
    group_b = _diverse_take(
        [item for item in eligible if item["variety_id"] not in group_a_ids],
        count=10,
        score_field="numeric_selection_score",
    )
    group_b_ids = {item["variety_id"] for item in group_b}
    if len(group_a) != 10 or len(group_b) != 10:
        raise ValueError(f"deterministic shortlist requires 20 eligible varieties, got A={len(group_a)} B={len(group_b)}")

    for item in candidates:
        if item["variety_id"] in group_a_ids:
            item["selection_group"] = "A_IDENTITY_AND_DESCRIPTIVE"
            item["recommended_review_scope"] = [
                "VARIETY_IDENTITY",
                "APPROVAL_METADATA",
                "DESCRIPTIVE_CHARACTERISTICS",
            ]
        elif item["variety_id"] in group_b_ids:
            item["selection_group"] = "B_PDF_AND_NUMERIC_FOLLOWUP"
            item["recommended_review_scope"] = [
                "VARIETY_IDENTITY",
                "APPROVAL_METADATA",
                "AGRONOMIC_NUMERIC_QUERY_AFTER_PDF_LINK",
            ]
        elif not item["blocking_reasons"]:
            item["selection_group"] = "NOT_SELECTED_LOWER_DETERMINISTIC_RANK"
            item["blocking_reasons"] = ["LOWER_DETERMINISTIC_RANK"]
        else:
            item["selection_group"] = "EXCLUDED_HIGH_RISK"

    group_a = sorted((item for item in candidates if item["selection_group"] == "A_IDENTITY_AND_DESCRIPTIVE"), key=lambda item: (-item["identity_selection_score"], item["canonical_name"]))
    group_b = sorted((item for item in candidates if item["selection_group"] == "B_PDF_AND_NUMERIC_FOLLOWUP"), key=lambda item: (-item["numeric_selection_score"], item["canonical_name"]))
    excluded = sorted((item for item in candidates if item["selection_group"] == "EXCLUDED_HIGH_RISK"), key=lambda item: (item["canonical_name"], item["variety_id"]))
    not_selected = sorted((item for item in candidates if item["selection_group"] == "NOT_SELECTED_LOWER_DETERMINISTIC_RANK"), key=lambda item: (-item["identity_selection_score"], item["canonical_name"]))
    policy = {
        "version": "high-value-shortlist/1.0.0",
        "deterministic": True,
        "randomness": False,
        "quality_score_is_approval": False,
        "required": [
            "exact name in both tables",
            "one unique approval number",
            "no conflict, ambiguity, placeholder 34, OCR damage, outlier, or missing year/region blocker",
        ],
        "ranking": [
            "field completeness",
            "parse success",
            "2022-2024 recency",
            "year and region clarity",
            "deterministic diversity bonus for year, type, and region",
        ],
    }
    statistics = {
        "total_varieties": len(candidates),
        "group_a_count": len(group_a),
        "group_b_count": len(group_b),
        "shortlist_count": len(group_a) + len(group_b),
        "excluded_high_risk_count": len(excluded),
        "not_selected_lower_rank_count": len(not_selected),
        "real_identity_approved": 0,
        "real_numeric_approved": 0,
        "real_algorithm_default_approved": 0,
    }
    return {
        "title": "RICE_VARIETY_SCOPED_REVIEW_HIGH_VALUE_SHORTLIST",
        "import_batch_id": import_batch_id,
        "review_batch_code": REVIEW_BATCH_CODE,
        "selection_policy": policy,
        "statistics": statistics,
        "group_a": group_a,
        "group_b": group_b,
        "excluded_high_risk": excluded,
        "not_selected": not_selected,
        "all_candidates": candidates,
    }


def persist_review_batch(
    db: Session,
    *,
    shortlist: dict[str, Any],
    org_id: str,
    created_by: str,
) -> tuple[RiceVarietyReviewBatch, bool]:
    existing = db.scalar(
        select(RiceVarietyReviewBatch).where(
            RiceVarietyReviewBatch.org_id == org_id,
            RiceVarietyReviewBatch.batch_code == shortlist["review_batch_code"],
        )
    )
    if existing:
        return existing, False
    review_batch = RiceVarietyReviewBatch(
        review_batch_id=_stable_id("rv_review_batch", org_id, shortlist["review_batch_code"]),
        org_id=org_id,
        import_batch_id=shortlist["import_batch_id"],
        batch_code=shortlist["review_batch_code"],
        title="首批20个高价值水稻品种分范围人工复核",
        status="PENDING_REVIEW",
        selection_policy_json=_json(shortlist["selection_policy"]),
        shortlist_json=_json({"group_a": shortlist["group_a"], "group_b": shortlist["group_b"]}),
        excluded_high_risk_json=_json(shortlist["excluded_high_risk"]),
        statistics_json=_json(shortlist["statistics"]),
        created_by=created_by,
        created_at=utc_now(),
    )
    db.add(review_batch)
    db.commit()
    db.refresh(review_batch)
    return review_batch, True
