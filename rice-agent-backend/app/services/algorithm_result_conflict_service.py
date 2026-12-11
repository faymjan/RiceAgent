from __future__ import annotations

import json
import logging
import math
import re
import uuid
from datetime import datetime, timezone
from itertools import combinations
from typing import Any, Iterable

from fastapi import HTTPException

from app.adapters import algorithm_registry_store, algorithm_result_conflict_trace_store
from app.db.session import get_session_factory
from app.schemas.algorithm_result_conflict import (
    AlgorithmResultCompareRequest,
    AlgorithmResultCompareResponse,
    AlgorithmResultConflictFinding,
    AlgorithmResultConflictTrace,
    ComparabilityDecision,
    ComparisonLevel,
    ConflictOverallStatus,
    ConversionStatus,
    FindingCategory,
    FindingSeverity,
    NormalizedAlgorithmResultView,
    NormalizedAreaFields,
    NormalizedRateValue,
    RecommendedAction,
)
from app.services import answer_safety_validator, data_scope_service
from app.services.auth_context_service import CurrentUserContext
from app.services.multispectral_diagnostic_isolation_service import sanitize_for_algorithm

logger = logging.getLogger(__name__)

ENGINE_VERSION = "algorithm-result-conflict-engine/1.0.0"
UNIT_RULE_VERSION = "deterministic-unit-normalization/1.0.0"
SPATIAL_RULE_VERSION = "result-spatial-comparability/1.0.0"
SCOPE_RULE_VERSION = "result-scope-contract/1.0.0"
SAFETY_RULE_VERSION = "joint-answer-safety/1.0.0"
DOMAIN_RULE_VERSION = "domain-rules-unconfigured/1.0.0"

SUPPORTED_REASON_CODES = frozenset(
    {
        "ORG_SCOPE_MISMATCH",
        "FARM_SCOPE_MISMATCH",
        "FIELD_SCOPE_MISMATCH",
        "SEASON_SCOPE_MISMATCH",
        "ASSET_SCOPE_MISMATCH",
        "RESULT_PERMISSION_DENIED",
        "RESULT_NOT_REAL_EXECUTION",
        "ALGORITHM_RUNTIME_IDENTITY_MISSING",
        "OBSERVATION_TIME_MISSING",
        "TIME_WINDOW_MISMATCH",
        "STALE_RESULT",
        "PHENOLOGY_DATE_AFTER_REMOTE_SENSING_OBSERVATION",
        "SEASON_DATE_INCONSISTENT",
        "CRS_MISMATCH",
        "AOI_OVERLAP_INSUFFICIENT",
        "AREA_DEFINITION_MISMATCH",
        "AREA_VALUE_INCONSISTENT",
        "PRESCRIPTION_SCOPE_SUBSET",
        "SPATIAL_SCOPE_UNKNOWN",
        "UNIT_MISMATCH",
        "RATE_BASIS_MISMATCH",
        "PRODUCT_NUTRIENT_BASIS_MISMATCH",
        "FERTILIZER_PRODUCT_UNKNOWN",
        "NUTRIENT_PERCENT_UNKNOWN",
        "UNSAFE_UNIT_CONVERSION",
        "VALUE_OUTSIDE_COMPARABLE_RANGE",
        "LOW_VALID_PIXEL_RATIO",
        "HIGH_CLOUD_OR_SHADOW",
        "PROVENANCE_LIMITED",
        "SCIENTIFIC_VALIDATION_LIMITED",
        "INPUT_QUALITY_WARNING",
        "QUALITATIVE_RESULT_ONLY",
        "PHENOLOGY_STAGE_INCOMPATIBLE_WITH_OPERATION",
        "PHENOLOGY_RESULT_TOO_UNCERTAIN",
        "PHENOLOGY_CONTEXT_MISSING",
        "CULTIVATION_REMOTE_SENSING_RATE_CONFLICT",
        "CULTIVATION_TOTAL_AMOUNT_CONFLICT",
        "CULTIVATION_TIMING_CONFLICT",
        "RECOMMENDATION_BASIS_MISMATCH",
        "NO_COMPARABLE_CULTIVATION_RATE",
        "REMOTE_SENSING_RATE_CONFLICT",
        "REMOTE_SENSING_SPATIAL_SCOPE_MISMATCH",
        "REMOTE_SENSING_OBSERVATION_TIME_MISMATCH",
        "REMOTE_SENSING_QUALITY_PRIORITY_DIFFERENCE",
        "DOMAIN_CONFLICT_THRESHOLD_MISSING",
        "NO_OBVIOUS_CONFLICT",
    }
)

REMOTE_ALGORITHMS = {
    "rgb_fertilization",
    "rgb-fertilizer",
    "multispectral_fertilization",
    "uav-multispectral-fertilizer",
    "satellite_fertilization",
    "satellite-fertilizer",
}
PHENOLOGY_ALGORITHMS = {"phenology", "rice-phenology", "phenology_prediction"}
CULTIVATION_ALGORITHMS = {"cultivation", "cultivation-plan", "cultivation_plan"}

_UNIT_ALIASES = {
    "kg/ha": ("kg/ha", None, 1.0),
    "kg·ha-1": ("kg/ha", None, 1.0),
    "kg ha-1": ("kg/ha", None, 1.0),
    "kg/亩": ("kg/ha", None, 15.0),
    "kg/mu": ("kg/ha", None, 15.0),
    "kg n/ha": ("kg N/ha", "PURE_NUTRIENT_N", 1.0),
    "kg n/亩": ("kg N/ha", "PURE_NUTRIENT_N", 15.0),
    "kg n/mu": ("kg N/ha", "PURE_NUTRIENT_N", 15.0),
    "kg商品肥料/ha": ("kg product/ha", "FERTILIZER_PRODUCT", 1.0),
    "kg商品肥料/亩": ("kg product/ha", "FERTILIZER_PRODUCT", 15.0),
    "kg product/ha": ("kg product/ha", "FERTILIZER_PRODUCT", 1.0),
    "kg product/mu": ("kg product/ha", "FERTILIZER_PRODUCT", 15.0),
}

_BASIS_ALIASES = {
    "pure_n": "PURE_NUTRIENT_N",
    "pure nitrogen": "PURE_NUTRIENT_N",
    "pure_nutrient_n": "PURE_NUTRIENT_N",
    "nitrogen": "PURE_NUTRIENT_N",
    "n": "PURE_NUTRIENT_N",
    "纯氮": "PURE_NUTRIENT_N",
    "纯养分": "PURE_NUTRIENT_N",
    "fertilizer_product": "FERTILIZER_PRODUCT",
    "product": "FERTILIZER_PRODUCT",
    "product_mass": "FERTILIZER_PRODUCT",
    "商品肥料": "FERTILIZER_PRODUCT",
    "肥料产品": "FERTILIZER_PRODUCT",
}

_AREA_ALIASES = {
    "raster_footprint_area_ha": ("raster_footprint_area_ha",),
    "valid_pixel_area_ha": ("valid_pixel_area_ha", "raster_valid_pixel_area_ha"),
    "requested_aoi_area_ha": ("requested_aoi_area_ha", "submitted_aoi_area_ha"),
    "processed_area_ha": ("processed_area_ha", "processed_valid_area_ha"),
    "prescription_area_ha": ("prescription_area_ha", "prescription_output_area_ha"),
    "algorithm_reported_area_ha": ("algorithm_reported_area_ha", "total_area_ha", "area"),
    "field_registered_area_ha": ("field_registered_area_ha", "field_area_ha"),
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _first(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def _float(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _nested_sources(result: dict[str, Any]) -> list[dict[str, Any]]:
    raw_metadata = _dict(result.get("raw_metadata_json"))
    return [
        _dict(result.get("summary")),
        _dict(result.get("result_summary_json")),
        _dict(result.get("metrics")),
        _dict(result.get("metrics_json")),
        _dict(result.get("quality_json")),
        _dict(result.get("input_snapshot")),
        raw_metadata,
        _dict(raw_metadata.get("safety_metadata")),
        _dict(raw_metadata.get("scope")),
    ]


def _source_value(sources: Iterable[dict[str, Any]], *keys: str) -> Any:
    for source in sources:
        for key in keys:
            if source.get(key) not in (None, "", [], {}):
                return source[key]
        stats = _dict(source.get("stats"))
        for key in keys:
            if stats.get(key) not in (None, "", [], {}):
                return stats[key]
        metadata = _dict(source.get("metadata"))
        for key in keys:
            if metadata.get(key) not in (None, "", [], {}):
                return metadata[key]
    return None


def _canonical_basis(value: Any) -> str:
    text = str(value or "").strip()
    return _BASIS_ALIASES.get(text.lower(), text.upper() if text else "UNKNOWN")


def _canonical_product(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text or text.upper() in {"UNKNOWN", "UNRESOLVED"}:
        return None
    return text.lower()


def _nutrient_fraction(value: Any) -> float | None:
    number = _float(value)
    if number is None or number <= 0:
        return None
    if number > 1:
        number /= 100.0
    return number if number <= 1 else None


def normalize_rate(
    *,
    field_name: str,
    value: Any,
    unit: Any,
    basis: Any,
    fertilizer_product: Any = None,
    nutrient_percent: Any = None,
) -> NormalizedRateValue:
    source_value = _float(value)
    source_unit = str(unit or "UNKNOWN").strip()
    source_basis = _canonical_basis(basis)
    product = _canonical_product(fertilizer_product)
    fraction = _nutrient_fraction(nutrient_percent)
    unit_rule = _UNIT_ALIASES.get(source_unit.lower())
    if source_value is None:
        return NormalizedRateValue(
            field_name=field_name,
            source_value=None,
            source_unit=source_unit,
            source_basis=source_basis,
            fertilizer_product=product,
            nutrient_percent=fraction,
            conversion_status=ConversionStatus.REVIEW_REQUIRED,
        )
    if not unit_rule:
        return NormalizedRateValue(
            field_name=field_name,
            source_value=source_value,
            source_unit=source_unit,
            source_basis=source_basis,
            fertilizer_product=product,
            nutrient_percent=fraction,
            conversion_status=ConversionStatus.UNSUPPORTED_UNIT,
        )
    normalized_unit, embedded_basis, area_factor = unit_rule
    if embedded_basis:
        if source_basis != "UNKNOWN" and source_basis != embedded_basis:
            return NormalizedRateValue(
                field_name=field_name,
                source_value=source_value,
                source_unit=source_unit,
                source_basis=source_basis,
                fertilizer_product=product,
                nutrient_percent=fraction,
                conversion_status=ConversionStatus.REVIEW_REQUIRED,
            )
        source_basis = embedded_basis
    if source_basis == "UNKNOWN":
        return NormalizedRateValue(
            field_name=field_name,
            source_value=source_value,
            source_unit=source_unit,
            source_basis=source_basis,
            fertilizer_product=product,
            nutrient_percent=fraction,
            conversion_status=ConversionStatus.MISSING_BASIS,
        )

    normalized_value = source_value * area_factor
    normalized_basis = source_basis
    formula_parts = []
    if area_factor == 15.0:
        formula_parts.append("source_value * 15 (1 ha = 15 Chinese mu)")

    if source_basis == "FERTILIZER_PRODUCT":
        if not product:
            return NormalizedRateValue(
                field_name=field_name,
                source_value=source_value,
                source_unit=source_unit,
                source_basis=source_basis,
                nutrient_percent=fraction,
                normalized_value=normalized_value,
                normalized_unit="kg product/ha",
                normalized_basis=source_basis,
                conversion_formula="; ".join(formula_parts) or "identity",
                conversion_source=UNIT_RULE_VERSION,
                conversion_status=ConversionStatus.AMBIGUOUS_PRODUCT,
            )
        normalized_unit = "kg product/ha"
        if fraction is not None:
            normalized_value *= fraction
            normalized_unit = "kg N/ha"
            normalized_basis = "PURE_NUTRIENT_N"
            formula_parts.append("kg product/ha * explicit nutrient fraction")
    elif source_basis == "PURE_NUTRIENT_N":
        normalized_unit = "kg N/ha"
    else:
        return NormalizedRateValue(
            field_name=field_name,
            source_value=source_value,
            source_unit=source_unit,
            source_basis=source_basis,
            fertilizer_product=product,
            nutrient_percent=fraction,
            conversion_status=ConversionStatus.MISSING_BASIS,
        )

    changed = area_factor != 1.0 or normalized_basis != source_basis or normalized_unit.lower() != source_unit.lower()
    return NormalizedRateValue(
        field_name=field_name,
        source_value=source_value,
        source_unit=source_unit,
        source_basis=source_basis,
        fertilizer_product=product,
        nutrient_percent=fraction,
        normalized_value=normalized_value,
        normalized_unit=normalized_unit,
        normalized_basis=normalized_basis,
        conversion_formula="; ".join(formula_parts) or "identity",
        conversion_source=UNIT_RULE_VERSION,
        conversion_status=ConversionStatus.CONVERTED if changed else ConversionStatus.NOT_NEEDED,
    )


def _area_fields(sources: list[dict[str, Any]]) -> NormalizedAreaFields:
    values: dict[str, Any] = {}
    for target, aliases in _AREA_ALIASES.items():
        values[target] = _float(_source_value(sources, *aliases))
    values["area_definition"] = str(_source_value(sources, "area_definition") or "UNRESOLVED")
    values["area_consistency_status"] = str(
        _source_value(sources, "area_consistency_status") or "REVIEW_REQUIRED"
    )
    return NormalizedAreaFields(**values)


def _bounds(sources: list[dict[str, Any]]) -> list[float] | None:
    value = _source_value(sources, "bounds", "raster_bounds", "aoi_bounds")
    if isinstance(value, dict):
        value = [value.get("left"), value.get("bottom"), value.get("right"), value.get("top")]
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    numbers = [_float(item) for item in value]
    if any(item is None for item in numbers):
        return None
    return [float(item) for item in numbers if item is not None]


def _safe_artifacts(result: dict[str, Any], files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for item in [*_list(result.get("artifacts")), *files]:
        if not isinstance(item, dict):
            continue
        records.append(
            {
                key: item.get(key)
                for key in (
                    "id", "file_type", "artifact_type", "artifact_role", "file_name", "checksum",
                    "checksum_sha256", "unit", "rate_semantics", "crs", "nodata", "dji_package_layout",
                )
                if item.get(key) not in (None, "")
            }
        )
    return records


def normalize_result_record(
    result: dict[str, Any],
    task: dict[str, Any],
    files: list[dict[str, Any]] | None = None,
) -> NormalizedAlgorithmResultView:
    prefilter_key = str(
        result.get("algorithm_key")
        or task.get("algorithm_key")
        or result.get("algorithm_id")
        or task.get("algorithm_id")
        or ""
    )
    result = sanitize_for_algorithm(prefilter_key, result)
    files = sanitize_for_algorithm(prefilter_key, files or [])
    sources = _nested_sources(result)
    raw_metadata = _dict(result.get("raw_metadata_json"))
    quality = _dict(result.get("quality_json"))
    scope = _dict(_first(quality.get("scope"), raw_metadata.get("scope")))
    input_snapshot = _dict(_first(result.get("input_snapshot"), raw_metadata.get("input_snapshot")))
    algorithm_key = str(
        _first(result.get("algorithm_key"), raw_metadata.get("algorithm_key"), task.get("algorithm_key"), result.get("algorithm_id"), task.get("algorithm_id"))
        or "UNKNOWN"
    )
    execution_mode = str(_first(result.get("execution_mode"), raw_metadata.get("execution_mode"), task.get("execution_mode")) or "UNKNOWN")
    rate_basis = _canonical_basis(_source_value(sources, "rate_basis", "nutrient_or_product"))
    product = _canonical_product(_source_value(sources, "fertilizer_product", "fertilizer_type"))
    nutrient_percent = _nutrient_fraction(_source_value(sources, "nutrient_percent", "nitrogen_percent"))
    unit = str(_source_value(sources, "unit", "rate_unit") or "UNKNOWN")
    average_rate_mu = _source_value(sources, "average_rate_kg_per_mu", "mean_rate_kg_per_mu")
    rate_min_mu = _source_value(sources, "rate_min_kg_per_mu", "min_rate_kg_per_mu")
    rate_max_mu = _source_value(sources, "rate_max_kg_per_mu", "max_rate_kg_per_mu")
    average_rate = average_rate_mu
    if average_rate is None:
        average_rate = _source_value(sources, "average_rate", "prescription_mean", "mean_f", "recommended_rate")
    rate_min = rate_min_mu
    if rate_min is None:
        rate_min = _source_value(sources, "rate_min", "prescription_min", "recommended_rate_min")
    rate_max = rate_max_mu
    if rate_max is None:
        rate_max = _source_value(sources, "rate_max", "prescription_max", "recommended_rate_max")
    normalized_rates: list[NormalizedRateValue] = []
    for field_name, rate_value, rate_unit in (
        ("average_rate", average_rate, "kg/mu" if average_rate_mu is not None else unit),
        ("rate_min", rate_min, "kg/mu" if rate_min_mu is not None else unit),
        ("rate_max", rate_max, "kg/mu" if rate_max_mu is not None else unit),
    ):
        if rate_value is None:
            continue
        normalized_rates.append(
            normalize_rate(
                field_name=field_name,
                value=rate_value,
                unit=rate_unit,
                basis=rate_basis,
                fertilizer_product=product,
                nutrient_percent=nutrient_percent,
            )
        )

    asset_ids = []
    for value in (task.get("asset_id"), input_snapshot.get("asset_id"), *(_list(input_snapshot.get("asset_ids")))):
        if value and str(value) not in asset_ids:
            asset_ids.append(str(value))
    aoi = _first(scope.get("aoi_scope"), input_snapshot.get("aoi"), input_snapshot.get("aoi_scope"), _source_value(sources, "aoi"))
    if not isinstance(aoi, dict):
        aoi = None
    bounds = _bounds(sources)
    crs_value = _source_value(sources, "crs", "epsg", "aoi_crs")
    crs = str(crs_value) if crs_value not in (None, "") else None
    area_fields = _area_fields(sources)
    warnings = list(dict.fromkeys([str(item) for item in _list(result.get("warnings_json")) if item]))
    scientific_status = str(_source_value(sources, "scientific_validation_status") or "UNKNOWN")
    provenance_status = str(_source_value(sources, "provenance_status") or "UNKNOWN")
    recommendation_fields = {
        key: value
        for key, value in {
            "average_rate": _float(average_rate),
            "rate_min": _float(rate_min),
            "rate_max": _float(rate_max),
            "total_amount": _float(_source_value(sources, "total_amount", "recommended_total_amount")),
            "operation_stage": _source_value(sources, "operation_stage", "applicable_stage"),
            "applicable_phenology_stages": _source_value(sources, "applicable_phenology_stages"),
            "recommendation_rule_id": _source_value(sources, "recommendation_rule_id", "rule_id"),
            "recommendation_rule_version": _source_value(sources, "recommendation_rule_version", "rule_version"),
            "phenology_stage": _source_value(sources, "phenology_stage", "stage", "predicted_stage"),
        }.items()
        if value not in (None, "", [], {})
    }
    return NormalizedAlgorithmResultView(
        result_id=str(result.get("id") or "UNKNOWN"),
        algorithm_key=algorithm_key,
        execution_mode=execution_mode,
        algorithm_version=_first(result.get("algorithm_version"), task.get("algorithm_version")),
        runtime_identity=_dict(_first(result.get("runtime_source_identity"), quality.get("runtime_source_identity"), task.get("runtime_source_identity"))),
        org_id=str(_first(scope.get("org_id"), task.get("org_id")) or "") or None,
        farm_id=str(_first(scope.get("farm_id"), task.get("farm_id")) or "") or None,
        field_id=str(_first(scope.get("field_id"), task.get("field_id")) or "") or None,
        season_id=str(_first(scope.get("season_id"), task.get("season_id")) or "") or None,
        asset_ids=asset_ids,
        source_result_created_at=_first(result.get("created_at"), result.get("completed_at"), task.get("created_at")),
        observation_or_acquisition_time=_source_value(sources, "observation_or_acquisition_time", "observation_time", "acquisition_time", "acquisition_date", "image_date"),
        spatial_scope={"scope_source": "RESULT_TASK_SCOPE", "has_aoi": bool(aoi), "has_bounds": bool(bounds)},
        aoi=aoi,
        crs=crs,
        bounds=bounds,
        area_fields=area_fields,
        recommendation_fields=recommendation_fields,
        normalized_rates=normalized_rates,
        rate_basis=rate_basis,
        nutrient_or_product=str(_source_value(sources, "nutrient_or_product") or rate_basis),
        fertilizer_product=product,
        nutrient_percent=nutrient_percent,
        unit="kg/mu" if average_rate_mu is not None else unit,
        confidence=_first(result.get("confidence"), quality.get("confidence_level")),
        warnings=warnings,
        scientific_validation_status=scientific_status,
        provenance_status=provenance_status,
        quality_metadata={
            key: value
            for key, value in {
                "valid_pixel_ratio": _float(_source_value(sources, "valid_pixel_ratio")),
                "cloud_ratio": _float(_source_value(sources, "cloud_ratio", "cloud_cover")),
                "shadow_ratio": _float(_source_value(sources, "shadow_ratio")),
                "review_required": quality.get("review_required"),
                "area_consistency_status": area_fields.area_consistency_status,
            }.items()
            if value is not None
        },
        artifact_references=_safe_artifacts(result, files or []),
        raw_result_reference=f"results_registry:{result.get('id')}",
    )


def _overlap_ratio(left: NormalizedAlgorithmResultView, right: NormalizedAlgorithmResultView) -> float | None:
    if not left.bounds or not right.bounds or not left.crs or not right.crs or left.crs != right.crs:
        return None
    lx1, ly1, lx2, ly2 = left.bounds
    rx1, ry1, rx2, ry2 = right.bounds
    intersection = max(0.0, min(lx2, rx2) - max(lx1, rx1)) * max(0.0, min(ly2, ry2) - max(ly1, ry1))
    smaller = min(max(0.0, lx2 - lx1) * max(0.0, ly2 - ly1), max(0.0, rx2 - rx1) * max(0.0, ry2 - ry1))
    return intersection / smaller if smaller > 0 else None


def evaluate_comparability(views: list[NormalizedAlgorithmResultView]) -> ComparabilityDecision:
    reasons: list[str] = []
    missing: list[str] = []
    scientific: list[str] = []
    provenance: list[str] = []
    if not views:
        return ComparabilityDecision(comparable=False, comparison_level=ComparisonLevel.INSUFFICIENT_EVIDENCE, reason_codes=["RESULT_NOT_FOUND"])
    if len(views) == 1:
        view = views[0]
        if view.execution_mode != "real":
            reasons.append("RESULT_NOT_REAL_EXECUTION")
        if not view.runtime_identity:
            reasons.append("ALGORITHM_RUNTIME_IDENTITY_MISSING")
        if view.scientific_validation_status in {"LIMITED", "UNKNOWN", "NOT_REASSESSED"}:
            scientific.append("SCIENTIFIC_VALIDATION_LIMITED")
        if view.provenance_status in {"PARTIALLY_CONFIRMED", "UNKNOWN", "UNRESOLVED"}:
            provenance.append("PROVENANCE_LIMITED")
        level = ComparisonLevel.SUMMARY_ONLY if not reasons else ComparisonLevel.INSUFFICIENT_EVIDENCE
        return ComparabilityDecision(
            comparable=not reasons,
            comparison_level=level,
            reason_codes=reasons,
            scientific_limitations=scientific,
            provenance_limitations=provenance,
        )

    for view in views:
        if view.execution_mode != "real":
            reasons.append("RESULT_NOT_REAL_EXECUTION")
        if not view.runtime_identity:
            reasons.append("ALGORITHM_RUNTIME_IDENTITY_MISSING")
        for field in ("org_id", "farm_id", "field_id", "season_id"):
            if not getattr(view, field):
                missing.append(field)
        if not view.observation_or_acquisition_time and view.algorithm_key in REMOTE_ALGORITHMS:
            reasons.append("OBSERVATION_TIME_MISSING")
        if view.scientific_validation_status in {"LIMITED", "UNKNOWN", "NOT_REASSESSED"}:
            scientific.append("SCIENTIFIC_VALIDATION_LIMITED")
        if view.provenance_status in {"PARTIALLY_CONFIRMED", "UNKNOWN", "UNRESOLVED"}:
            provenance.append("PROVENANCE_LIMITED")

    def same(field: str) -> bool | None:
        values = [getattr(view, field) for view in views]
        return None if any(value in (None, "") for value in values) else len(set(values)) == 1

    scope_match = True
    for field, code in (("org_id", "ORG_SCOPE_MISMATCH"), ("farm_id", "FARM_SCOPE_MISMATCH"), ("field_id", "FIELD_SCOPE_MISMATCH"), ("season_id", "SEASON_SCOPE_MISMATCH")):
        match = same(field)
        if match is False:
            reasons.append(code)
            scope_match = False
        elif match is None:
            scope_match = False

    execution_block = any(code in reasons for code in ("RESULT_NOT_REAL_EXECUTION", "ORG_SCOPE_MISMATCH", "FARM_SCOPE_MISMATCH", "FIELD_SCOPE_MISMATCH", "SEASON_SCOPE_MISMATCH"))
    rate_values = [next((rate for rate in view.normalized_rates if rate.field_name == "average_rate"), None) for view in views]
    comparable_rates = [rate for rate in rate_values if rate and rate.normalized_value is not None and rate.conversion_status in {ConversionStatus.NOT_NEEDED, ConversionStatus.CONVERTED}]
    unit_match: bool | None = None
    basis_match: bool | None = None
    if rate_values and all(rate_values):
        unit_match = len({rate.normalized_unit for rate in comparable_rates}) == 1 if len(comparable_rates) == len(rate_values) else False
        basis_match = len({rate.normalized_basis for rate in comparable_rates}) == 1 if len(comparable_rates) == len(rate_values) else False
        if not unit_match:
            reasons.append("UNIT_MISMATCH")
        if not basis_match:
            reasons.append("RATE_BASIS_MISMATCH")
    else:
        reasons.append("NO_COMPARABLE_CULTIVATION_RATE")

    crs_values = [view.crs for view in views if view.crs]
    spatial_match: bool | None = None
    if len(crs_values) == len(views) and len(set(crs_values)) > 1:
        reasons.append("CRS_MISMATCH")
        spatial_match = False
    elif all(view.bounds for view in views):
        ratios = [_overlap_ratio(left, right) for left, right in combinations(views, 2)]
        known_ratios = [ratio for ratio in ratios if ratio is not None]
        spatial_match = len(known_ratios) == len(ratios) and all(ratio > 0 for ratio in known_ratios)
        if any(ratio == 0 for ratio in known_ratios):
            reasons.append("AOI_OVERLAP_INSUFFICIENT")
        elif any(ratio < 1 for ratio in known_ratios):
            reasons.append("PRESCRIPTION_SCOPE_SUBSET")
    else:
        reasons.append("SPATIAL_SCOPE_UNKNOWN")

    area_definitions = [view.area_fields.area_definition for view in views]
    known_area_definitions = [value for value in area_definitions if value not in {"", "UNKNOWN", "UNRESOLVED"}]
    if len(known_area_definitions) >= 2 and len(set(known_area_definitions)) > 1:
        reasons.append("AREA_DEFINITION_MISMATCH")
    elif len(known_area_definitions) == len(views) and len(set(known_area_definitions)) == 1:
        areas = [view.area_fields.algorithm_reported_area_ha for view in views]
        if all(value is not None for value in areas) and not all(
            math.isclose(float(areas[0]), float(value), rel_tol=1e-6, abs_tol=1e-9)
            for value in areas[1:]
        ):
            reasons.append("AREA_VALUE_INCONSISTENT")

    remote_times = [
        view.observation_or_acquisition_time
        for view in views
        if view.algorithm_key in REMOTE_ALGORITHMS and view.observation_or_acquisition_time
    ]
    if len(remote_times) >= 2 and len(set(remote_times)) > 1:
        reasons.append("REMOTE_SENSING_OBSERVATION_TIME_MISMATCH")

    hard_incomparable = execution_block or any(
        code in reasons for code in ("CRS_MISMATCH", "AOI_OVERLAP_INSUFFICIENT", "UNIT_MISMATCH", "RATE_BASIS_MISMATCH")
    )
    insufficient = bool(missing) or "ALGORITHM_RUNTIME_IDENTITY_MISSING" in reasons
    if hard_incomparable:
        level = ComparisonLevel.INCOMPARABLE
        comparable = False
    elif insufficient:
        level = ComparisonLevel.INSUFFICIENT_EVIDENCE
        comparable = False
    elif any(code in reasons for code in ("OBSERVATION_TIME_MISSING", "REMOTE_SENSING_OBSERVATION_TIME_MISMATCH", "SPATIAL_SCOPE_UNKNOWN", "AREA_DEFINITION_MISMATCH", "AREA_VALUE_INCONSISTENT", "PRESCRIPTION_SCOPE_SUBSET", "NO_COMPARABLE_CULTIVATION_RATE")):
        level = ComparisonLevel.CONDITIONAL
        comparable = True
    else:
        level = ComparisonLevel.DIRECT
        comparable = True
    return ComparabilityDecision(
        comparable=comparable,
        comparison_level=level,
        reason_codes=list(dict.fromkeys(reasons)),
        missing_fields=list(dict.fromkeys(missing)),
        scope_match=scope_match,
        time_match=None if "OBSERVATION_TIME_MISSING" in reasons else True,
        spatial_match=spatial_match,
        unit_match=unit_match,
        rate_basis_match=basis_match,
        scientific_limitations=list(dict.fromkeys(scientific)),
        provenance_limitations=list(dict.fromkeys(provenance)),
    )


def _finding(
    *,
    views: list[NormalizedAlgorithmResultView],
    reason_code: str,
    category: FindingCategory,
    severity: FindingSeverity,
    action: RecommendedAction,
    explanation: str,
    evidence_fields: list[str] | None = None,
    observed_values: dict[str, Any] | None = None,
    normalized_values: dict[str, Any] | None = None,
    rule_type: str = "ENGINEERING_RULE",
    rule_id: str | None = None,
    rule_version: str = ENGINE_VERSION,
    source_document_id: str | None = None,
    source_pages: list[int] | None = None,
    rule_evidence: dict[str, Any] | None = None,
    applied_conditions: dict[str, Any] | None = None,
) -> AlgorithmResultConflictFinding:
    manual = severity in {FindingSeverity.HIGH, FindingSeverity.BLOCKING}
    return AlgorithmResultConflictFinding(
        finding_id=_id("conflict_finding"),
        finding_type=reason_code,
        finding_category=category,
        severity=severity,
        status="OPEN" if category != FindingCategory.CONSISTENCY else "OBSERVED",
        result_ids=[view.result_id for view in views],
        evidence_fields=evidence_fields or [],
        observed_values=observed_values or {},
        normalized_values=normalized_values or {},
        reason_code=reason_code,
        rule_type=rule_type,
        rule_id=rule_id or f"{rule_type.lower()}:{reason_code.lower()}",
        rule_version=rule_version,
        source_document_id=source_document_id,
        source_pages=source_pages or [],
        rule_evidence=rule_evidence or {},
        applied_conditions=applied_conditions or {},
        explanation=explanation,
        recommended_action=action,
        manual_review_required=manual,
        blocking=severity == FindingSeverity.BLOCKING,
        created_at=_now(),
    )


def _approved_agronomic_rules(
    views: list[NormalizedAlgorithmResultView],
    *,
    rule_type: str,
) -> list[Any]:
    org_ids = {view.org_id for view in views if view.org_id}
    if len(org_ids) != 1:
        return []
    try:
        from app.db.session import get_session_factory
        from app.services import agronomic_rule_service

        with get_session_factory()() as db:
            return agronomic_rule_service.find_approved_rules(
                db,
                org_id=next(iter(org_ids)),
                rule_type=rule_type,
                crop="rice",
            )
    except Exception as exc:
        logger.info("Approved agronomic rule lookup unavailable type=%s: %s", rule_type, exc)
        return []


def _rule_trace(rule: Any) -> dict[str, Any]:
    page_start = int(rule.source_page_start)
    page_end = int(rule.source_page_end)
    return {
        "source_document_id": rule.source_document_id,
        "source_document_version_id": rule.source_document_version_id,
        "source_pages": list(range(page_start, page_end + 1)),
        "source_chunk_ids": json.loads(rule.source_chunk_ids_json or "[]"),
        "review_status": rule.review_status,
    }


def build_findings(
    views: list[NormalizedAlgorithmResultView], decision: ComparabilityDecision
) -> list[AlgorithmResultConflictFinding]:
    findings: list[AlgorithmResultConflictFinding] = []
    reason_map = {
        "RESULT_NOT_REAL_EXECUTION": (FindingCategory.INCOMPARABLE, FindingSeverity.BLOCKING, RecommendedAction.DO_NOT_COMBINE_RESULTS, "At least one result lacks an explicit real execution identity."),
        "ALGORITHM_RUNTIME_IDENTITY_MISSING": (FindingCategory.INSUFFICIENT_EVIDENCE, FindingSeverity.HIGH, RecommendedAction.REQUEST_MISSING_CONTEXT, "Algorithm runtime identity is missing, so the result cannot be audited as a comparable execution."),
        "ORG_SCOPE_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.BLOCKING, RecommendedAction.DO_NOT_COMBINE_RESULTS, "Results belong to different organizations."),
        "FARM_SCOPE_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.DO_NOT_COMBINE_RESULTS, "Results belong to different farms."),
        "FIELD_SCOPE_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.DO_NOT_COMBINE_RESULTS, "Results belong to different fields."),
        "SEASON_SCOPE_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.DO_NOT_COMBINE_RESULTS, "Results belong to different growing seasons."),
        "OBSERVATION_TIME_MISSING": (FindingCategory.LIMITATION, FindingSeverity.MEDIUM, RecommendedAction.REQUEST_MISSING_CONTEXT, "Remote-sensing observation time is missing; temporal agreement cannot be established."),
        "CRS_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.CHECK_AOI_AND_AREA_DEFINITION, "Spatial bounds use different CRS values and were not silently reprojected."),
        "AOI_OVERLAP_INSUFFICIENT": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.RE_RUN_WITH_SAME_SCOPE, "The declared spatial bounds do not overlap."),
        "PRESCRIPTION_SCOPE_SUBSET": (FindingCategory.LIMITATION, FindingSeverity.LOW, RecommendedAction.CHECK_AOI_AND_AREA_DEFINITION, "One result covers only a subset of the other result's spatial scope."),
        "SPATIAL_SCOPE_UNKNOWN": (FindingCategory.LIMITATION, FindingSeverity.MEDIUM, RecommendedAction.REQUEST_MISSING_CONTEXT, "Spatial scope lacks compatible CRS/bounds evidence."),
        "AREA_DEFINITION_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.MEDIUM, RecommendedAction.CHECK_AOI_AND_AREA_DEFINITION, "Area values refer to different definitions and were not treated as the same quantity."),
        "AREA_VALUE_INCONSISTENT": (FindingCategory.CONFLICT, FindingSeverity.MEDIUM, RecommendedAction.CHECK_AOI_AND_AREA_DEFINITION, "Results declare the same area definition and scope but report different area values."),
        "REMOTE_SENSING_OBSERVATION_TIME_MISMATCH": (FindingCategory.LIMITATION, FindingSeverity.MEDIUM, RecommendedAction.USE_LATEST_RESULT, "Remote-sensing results have different explicit observation times; neither result was automatically selected as correct."),
        "UNIT_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.CHECK_UNIT_AND_RATE_BASIS, "Rate units could not be normalized to a common audited unit."),
        "RATE_BASIS_MISMATCH": (FindingCategory.INCOMPARABLE, FindingSeverity.HIGH, RecommendedAction.CHECK_UNIT_AND_RATE_BASIS, "Product mass and nutrient mass bases are not safely comparable with the available evidence."),
        "NO_COMPARABLE_CULTIVATION_RATE": (FindingCategory.INSUFFICIENT_EVIDENCE, FindingSeverity.MEDIUM, RecommendedAction.REQUEST_MISSING_CONTEXT, "No explicit rate with unit and basis is available for numeric comparison."),
    }
    for code in decision.reason_codes:
        if code in reason_map:
            category, severity, action, explanation = reason_map[code]
            findings.append(_finding(views=views, reason_code=code, category=category, severity=severity, action=action, explanation=explanation))

    for code in decision.scientific_limitations:
        findings.append(_finding(views=views, reason_code=code, category=FindingCategory.LIMITATION, severity=FindingSeverity.MEDIUM, action=RecommendedAction.DISPLAY_LIMITATION, explanation="Scientific validation is limited; engineering comparability is not field-effect validation."))
    for code in decision.provenance_limitations:
        findings.append(_finding(views=views, reason_code=code, category=FindingCategory.LIMITATION, severity=FindingSeverity.MEDIUM, action=RecommendedAction.DISPLAY_LIMITATION, explanation="Source provenance is limited and must remain visible in the joint explanation."))

    for view in views:
        ratio = _float(view.quality_metadata.get("valid_pixel_ratio"))
        if ratio is not None and ratio < 0.5:
            findings.append(_finding(views=[view], reason_code="LOW_VALID_PIXEL_RATIO", category=FindingCategory.LIMITATION, severity=FindingSeverity.MEDIUM, action=RecommendedAction.REVIEW_IMAGE_QUALITY, explanation="Valid pixel ratio is below the result's explicit 0.5 engineering quality gate.", observed_values={view.result_id: ratio}, rule_type="CONTRACT_RULE", rule_id="contract:minimum-valid-pixel-ratio", rule_version="quality-contract/1.0.0"))
        if view.area_fields.area_consistency_status in {"REVIEW_REQUIRED", "CALCULATION_ERROR"}:
            severity = FindingSeverity.HIGH if view.area_fields.area_consistency_status == "CALCULATION_ERROR" else FindingSeverity.MEDIUM
            findings.append(_finding(views=[view], reason_code="AREA_VALUE_INCONSISTENT", category=FindingCategory.CONFLICT if severity == FindingSeverity.HIGH else FindingCategory.LIMITATION, severity=severity, action=RecommendedAction.CHECK_AOI_AND_AREA_DEFINITION, explanation="The source result's own area consistency metadata requires review.", observed_values={view.result_id: view.area_fields.area_consistency_status}, rule_type="CONTRACT_RULE", rule_id="contract:area-consistency-status", rule_version="area-contract/1.0.0"))

    algorithms = {view.algorithm_key for view in views}
    if algorithms & PHENOLOGY_ALGORITHMS and len(views) > 1:
        phenology_view = next(view for view in views if view.algorithm_key in PHENOLOGY_ALGORITHMS)
        stage = phenology_view.recommendation_fields.get("phenology_stage")
        checked_rule = False
        for other in views:
            if other is phenology_view:
                continue
            allowed = other.recommendation_fields.get("applicable_phenology_stages")
            rule_id = other.recommendation_fields.get("recommendation_rule_id")
            rule_version = other.recommendation_fields.get("recommendation_rule_version")
            if stage and isinstance(allowed, list) and rule_id and rule_version:
                checked_rule = True
                if stage not in allowed:
                    findings.append(_finding(views=[phenology_view, other], reason_code="PHENOLOGY_STAGE_INCOMPATIBLE_WITH_OPERATION", category=FindingCategory.CONFLICT, severity=FindingSeverity.HIGH, action=RecommendedAction.REVIEW_PHENOLOGY_APPLICABILITY, explanation="The explicit phenology stage is outside the operation's versioned applicability rule.", observed_values={"phenology_stage": stage, "applicable_stages": allowed}, rule_type="DOMAIN_RULE", rule_id=str(rule_id), rule_version=str(rule_version)))
        if not checked_rule:
            approved_rules = _approved_agronomic_rules(views, rule_type="PHENOLOGY_APPLICABILITY")
            for rule in approved_rules:
                if rule.review_status != "APPROVED" or not rule.source_document_id or not rule.source_page_start:
                    continue
                conditions = json.loads(rule.condition_expression or "{}")
                allowed_stages = conditions.get("allowed_stages") or []
                applicable_algorithms = conditions.get("applicable_algorithm_keys") or []
                if not stage or not allowed_stages:
                    continue
                if applicable_algorithms and not any(key in applicable_algorithms for key in algorithms):
                    continue
                checked_rule = True
                trace = _rule_trace(rule)
                compatible = stage in allowed_stages
                findings.append(
                    _finding(
                        views=views,
                        reason_code=(
                            "PHENOLOGY_STAGE_WITHIN_APPROVED_APPLICABILITY"
                            if compatible else "PHENOLOGY_STAGE_OUTSIDE_APPROVED_APPLICABILITY"
                        ),
                        category=FindingCategory.CONSISTENCY if compatible else FindingCategory.CONFLICT,
                        severity=FindingSeverity.INFO if compatible else FindingSeverity.HIGH,
                        action=RecommendedAction.NO_ACTION if compatible else RecommendedAction.REVIEW_PHENOLOGY_APPLICABILITY,
                        explanation="An approved, versioned agronomic rule was applied to the explicit phenology stage.",
                        observed_values={"phenology_stage": stage, "allowed_stages": allowed_stages},
                        rule_type="AGRONOMIC_RULE",
                        rule_id=rule.rule_id,
                        rule_version=str(rule.rule_version),
                        source_document_id=trace["source_document_id"],
                        source_pages=trace["source_pages"],
                        rule_evidence=trace,
                        applied_conditions=conditions,
                    )
                )
                break
        if not checked_rule:
            findings.append(_finding(views=views, reason_code="PHENOLOGY_CONTEXT_MISSING", category=FindingCategory.INSUFFICIENT_EVIDENCE, severity=FindingSeverity.MEDIUM, action=RecommendedAction.REVIEW_PHENOLOGY_APPLICABILITY, explanation="No approved versioned phenology applicability rule connects these results; the system did not invent one.", rule_type="DOMAIN_RULE", rule_id="domain:phenology-applicability-unconfigured", rule_version=DOMAIN_RULE_VERSION))

    if decision.comparable and len(views) > 1:
        rates = [next((rate for rate in view.normalized_rates if rate.field_name == "average_rate" and rate.normalized_value is not None), None) for view in views]
        if all(rates):
            normalized_values = {view.result_id: {"value": rate.normalized_value, "unit": rate.normalized_unit, "basis": rate.normalized_basis} for view, rate in zip(views, rates)}
            approved_rules = _approved_agronomic_rules(views, rule_type="RATE_CONFLICT_THRESHOLD")
            applied = False
            for rule in approved_rules:
                if (
                    rule.review_status != "APPROVED"
                    or not rule.source_document_id
                    or not rule.source_page_start
                    or rule.value_max is None
                    or not rule.unit
                    or not rule.rate_basis
                ):
                    continue
                first_rate = rates[0]
                if rule.unit != first_rate.normalized_unit or rule.rate_basis != first_rate.normalized_basis:
                    continue
                values = [float(rate.normalized_value) for rate in rates]
                difference = max(values) - min(values)
                exceeded = difference > float(rule.value_max)
                trace = _rule_trace(rule)
                findings.append(
                    _finding(
                        views=views,
                        reason_code=(
                            "AGRONOMIC_RATE_CONFLICT_THRESHOLD_EXCEEDED"
                            if exceeded else "AGRONOMIC_RATE_WITHIN_APPROVED_THRESHOLD"
                        ),
                        category=FindingCategory.CONFLICT if exceeded else FindingCategory.CONSISTENCY,
                        severity=FindingSeverity.BLOCKING if exceeded else FindingSeverity.INFO,
                        action=RecommendedAction.DO_NOT_COMBINE_RESULTS if exceeded else RecommendedAction.NO_ACTION,
                        explanation="An approved, versioned agronomic conflict threshold was applied without changing algorithm values.",
                        observed_values={"absolute_difference": difference, "threshold_max": rule.value_max},
                        normalized_values=normalized_values,
                        rule_type="AGRONOMIC_RULE",
                        rule_id=rule.rule_id,
                        rule_version=str(rule.rule_version),
                        source_document_id=trace["source_document_id"],
                        source_pages=trace["source_pages"],
                        rule_evidence=trace,
                        applied_conditions={
                            "unit": rule.unit,
                            "rate_basis": rule.rate_basis,
                            "maximum_allowed_difference": rule.value_max,
                        },
                    )
                )
                applied = True
                break
            if not applied:
                # There is deliberately no anonymous agronomic difference threshold.
                findings.append(_finding(views=views, reason_code="DOMAIN_CONFLICT_THRESHOLD_MISSING", category=FindingCategory.INSUFFICIENT_EVIDENCE, severity=FindingSeverity.LOW, action=RecommendedAction.EXPERT_REVIEW_REQUIRED, explanation="Rates are structurally comparable, but no approved versioned domain rule defines a conflict threshold; values were not averaged or ranked.", normalized_values=normalized_values, rule_type="DOMAIN_RULE", rule_id="domain:rate-conflict-threshold-unconfigured", rule_version=DOMAIN_RULE_VERSION))
        else:
            if algorithms & CULTIVATION_ALGORITHMS and algorithms & REMOTE_ALGORITHMS and not any(f.reason_code == "NO_COMPARABLE_CULTIVATION_RATE" for f in findings):
                findings.append(_finding(views=views, reason_code="NO_COMPARABLE_CULTIVATION_RATE", category=FindingCategory.INSUFFICIENT_EVIDENCE, severity=FindingSeverity.MEDIUM, action=RecommendedAction.REQUEST_MISSING_CONTEXT, explanation="Cultivation output does not expose a rate, unit, basis, period and scope suitable for remote-sensing comparison."))

    if not findings:
        findings.append(_finding(views=views, reason_code="NO_OBVIOUS_CONFLICT", category=FindingCategory.CONSISTENCY, severity=FindingSeverity.INFO, action=RecommendedAction.NO_ACTION, explanation="No deterministic engineering or contract conflict was found. This is not scientific validation."))
    return findings


def _overall(decision: ComparabilityDecision, findings: list[AlgorithmResultConflictFinding]) -> ConflictOverallStatus:
    if any(f.severity == FindingSeverity.BLOCKING for f in findings):
        return ConflictOverallStatus.BLOCKING_CONFLICT
    if decision.comparison_level == ComparisonLevel.INCOMPARABLE:
        return ConflictOverallStatus.INCOMPARABLE
    if decision.comparison_level == ComparisonLevel.INSUFFICIENT_EVIDENCE:
        return ConflictOverallStatus.INSUFFICIENT_EVIDENCE
    if any(f.severity in {FindingSeverity.HIGH, FindingSeverity.MEDIUM} for f in findings):
        return ConflictOverallStatus.REVIEW_REQUIRED
    if any(f.finding_category in {FindingCategory.LIMITATION, FindingCategory.INSUFFICIENT_EVIDENCE} for f in findings):
        return ConflictOverallStatus.CONSISTENT_WITH_LIMITATIONS
    return ConflictOverallStatus.CONSISTENT


def _authorized_records(result_ids: list[str], current_user: CurrentUserContext) -> tuple[list[tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]]]], list[dict[str, Any]]]:
    results = algorithm_registry_store.load_results().get("results", {})
    tasks = algorithm_registry_store.load_tasks().get("tasks", {})
    files = algorithm_registry_store.load_result_files().get("result_files", {})
    records = []
    decisions = []
    SessionLocal = get_session_factory()
    for result_id in result_ids:
        result = results.get(result_id)
        if not isinstance(result, dict):
            decisions.append({"result_id": result_id, "decision": "NOT_FOUND"})
            raise HTTPException(status_code=404, detail=f"algorithm result not found: {result_id}")
        task = tasks.get(str(result.get("task_id") or ""))
        if not isinstance(task, dict):
            decisions.append({"result_id": result_id, "decision": "TASK_NOT_FOUND"})
            raise HTTPException(status_code=409, detail="algorithm result task identity is missing")
        if str(task.get("org_id") or "") != current_user.org_id:
            decisions.append({"result_id": result_id, "decision": "DENIED", "reason_code": "RESULT_PERMISSION_DENIED"})
            raise HTTPException(status_code=403, detail="algorithm result is outside current data scope")
        with SessionLocal() as db:
            data_scope_service.ensure_algorithm_result_access_for_user(current_user, result, task, db=db)
        decisions.append({"result_id": result_id, "decision": "ALLOWED"})
        result_files = [item for item in files.values() if isinstance(item, dict) and item.get("result_id") == result_id]
        records.append((result, task, result_files))
    return records, decisions


def _deterministic_answer(
    views: list[NormalizedAlgorithmResultView],
    decision: ComparabilityDecision,
    findings: list[AlgorithmResultConflictFinding],
    status: ConflictOverallStatus,
) -> str:
    result_text = "、".join(view.result_id for view in views)
    comparable_fields = []
    if decision.scope_match:
        comparable_fields.append("组织/农场/田块/种植季范围")
    if decision.unit_match:
        comparable_fields.append("施肥单位")
    if decision.rate_basis_match:
        comparable_fields.append("施肥量口径")
    conversions = [rate for view in views for rate in view.normalized_rates if rate.conversion_status == ConversionStatus.CONVERTED]
    actions = list(dict.fromkeys(f.recommended_action.value for f in findings))
    return (
        f"本次联合解释使用 Results Registry 中的结果：{result_text}。"
        f"确定性可比性等级为 {decision.comparison_level.value}，总体状态为 {status.value}。"
        f"可比较字段：{'、'.join(comparable_fields) if comparable_fields else '未形成完整直接可比字段'}；"
        f"不可比较或受限原因：{'、'.join(decision.reason_codes) if decision.reason_codes else '无明显工程限制'}。"
        f"单位换算：{'执行了带证据的确定性换算' if conversions else '未执行换算或无需换算'}。"
        f"冲突/限制证据代码：{'、'.join(dict.fromkeys(f.reason_code for f in findings))}。"
        f"建议动作：{'、'.join(actions)}。"
        f"{'需要人工复核。' if any(f.manual_review_required for f in findings) else '当前未触发高等级人工复核门禁。'}"
        "系统保留所有原始结果，未平均、覆盖或重新计算任何算法推荐值；该解释不代表田间科学效果已经验证。"
    )


def compare_registered_results(
    payload: AlgorithmResultCompareRequest,
    *,
    current_user: CurrentUserContext,
) -> AlgorithmResultCompareResponse:
    trace_id = _id("alg_conflict_trace")
    request_id = _id("alg_compare_request")
    try:
        records, permissions = _authorized_records(payload.result_ids, current_user)
    except HTTPException as exc:
        denial = AlgorithmResultConflictTrace(
            trace_id=trace_id,
            request_id=request_id,
            user_id=current_user.user_id,
            org_id=current_user.org_id,
            result_ids=payload.result_ids,
            comparison_purpose=payload.comparison_purpose,
            permission_decisions=[{"decision": "DENIED", "reason_code": "RESULT_PERMISSION_DENIED"}],
            findings=[{"reason_code": "RESULT_PERMISSION_DENIED", "severity": "BLOCKING"}],
            rule_versions={"scope": SCOPE_RULE_VERSION},
            manual_review_required=True,
            safety_status="BLOCKED",
            final_status="BLOCKING_CONFLICT",
            algorithm_values_modified=False,
            created_at=_now(),
        )
        algorithm_result_conflict_trace_store.save_trace(denial.model_dump(mode="json"))
        raise exc

    views = [normalize_result_record(result, task, files) for result, task, files in records]
    decision = evaluate_comparability(views)
    findings = build_findings(views, decision)
    final_status = _overall(decision, findings)
    answer = _deterministic_answer(views, decision, findings, final_status)
    manual_review = any(f.manual_review_required for f in findings)
    safety = answer_safety_validator.validate_joint_explanation_safety(
        answer_text=answer,
        result_ids=payload.result_ids,
        execution_modes=[view.execution_mode for view in views],
        conflict_engine_ran=True,
        findings=[finding.model_dump(mode="json") for finding in findings],
        conversion_evidence=[rate.model_dump(mode="json") for view in views for rate in view.normalized_rates],
        numeric_values_modified=False,
        final_status=final_status.value,
        provenance_statuses=[view.provenance_status for view in views],
    )
    safety_status = "SAFE" if safety.is_safe else "BLOCKED"
    if not safety.is_safe:
        answer = safety.sanitized_answer or "联合解释未通过安全校验。"
    actions = list(dict.fromkeys(f.recommended_action for f in findings))
    limitations = list(dict.fromkeys([*decision.scientific_limitations, *decision.provenance_limitations, *decision.reason_codes]))
    response = AlgorithmResultCompareResponse(
        trace_id=trace_id,
        comparison_scope={"org_id": current_user.org_id, "comparison_purpose": payload.comparison_purpose},
        source_results=[{"result_id": view.result_id, "algorithm_key": view.algorithm_key, "execution_mode": view.execution_mode, "raw_result_reference": view.raw_result_reference} for view in views],
        comparability=decision,
        normalized_results=views,
        findings=findings,
        limitations=limitations,
        recommended_actions=actions,
        manual_review_required=manual_review,
        result_ids=payload.result_ids,
        artifact_references=[artifact for view in views for artifact in view.artifact_references],
        safety_status=safety_status,
        final_status=final_status,
        answer=answer,
        live_llm_joint_explanation="BLOCKED_BY_DATA_POLICY",
        numeric_values_modified=False,
    )
    trace = AlgorithmResultConflictTrace(
        trace_id=trace_id,
        request_id=request_id,
        user_id=current_user.user_id,
        org_id=current_user.org_id,
        result_ids=payload.result_ids,
        comparison_purpose=payload.comparison_purpose,
        permission_decisions=permissions,
        comparability_decision=decision.model_dump(mode="json"),
        normalization_actions=[{"result_id": view.result_id, "view": "NormalizedAlgorithmResultView", "raw_result_preserved": True} for view in views],
        conversion_evidence=[rate.model_dump(mode="json") for view in views for rate in view.normalized_rates],
        findings=[finding.model_dump(mode="json") for finding in findings],
        rule_versions={"engine": ENGINE_VERSION, "unit": UNIT_RULE_VERSION, "spatial": SPATIAL_RULE_VERSION, "scope": SCOPE_RULE_VERSION, "safety": SAFETY_RULE_VERSION, "domain": DOMAIN_RULE_VERSION},
        manual_review_required=manual_review,
        safety_status=safety_status,
        final_status=final_status.value,
        algorithm_values_modified=False,
        created_at=_now(),
    )
    algorithm_result_conflict_trace_store.save_trace(trace.model_dump(mode="json"))
    return response


def get_conflict_trace(trace_id: str, *, current_user: CurrentUserContext) -> AlgorithmResultConflictTrace:
    raw = algorithm_result_conflict_trace_store.load_traces().get("traces", {}).get(trace_id)
    if not isinstance(raw, dict):
        raise HTTPException(status_code=404, detail="algorithm result conflict trace not found")
    if raw.get("org_id") != current_user.org_id:
        raise HTTPException(status_code=403, detail="algorithm result conflict trace is outside current data scope")
    if raw.get("user_id") != current_user.user_id and not current_user.is_org_admin and not current_user.is_platform_admin:
        raise HTTPException(status_code=403, detail="algorithm result conflict trace is outside current user scope")
    return AlgorithmResultConflictTrace.model_validate(raw)
