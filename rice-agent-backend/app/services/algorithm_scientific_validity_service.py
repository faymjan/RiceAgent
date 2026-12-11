from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Iterable


CANONICAL_ALGORITHM_SOURCE_COMMIT = "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
M3M_INVALIDATION_REASON = "M3M_P0_001_MASK_SCOPE"
RGB_INVALIDATION_REASON = "RGB_P0_001_SYNTHETIC_GRADIENT"
SATELLITE_INVALIDATION_REASON = "SAT_P0_001_STAC_RADIOMETRY"

VALID = "VALID"
INVALIDATED = "INVALIDATED"
VALIDITY_REVIEW_REQUIRED = "VALIDITY_REVIEW_REQUIRED"
NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True)
class ScientificValidityAssessment:
    scientific_validity: str
    invalidation_reason: str | None = None
    recompute_required: bool = False
    superseded_by_algorithm_commit: str | None = None
    evidence: str | None = None

    @property
    def reusable(self) -> bool:
        return self.scientific_validity in {VALID, NOT_APPLICABLE}

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _walk(value: Any) -> Iterable[Any]:
    yield value
    if isinstance(value, dict):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk(item)


def _dict_values(value: Any, *keys: str) -> list[Any]:
    wanted = {key.lower() for key in keys}
    values: list[Any] = []
    for item in _walk(value):
        if not isinstance(item, dict):
            continue
        for key, child in item.items():
            if str(key).lower() in wanted:
                values.append(child)
    return values


def _strings(value: Any) -> list[str]:
    return [str(item).strip().lower() for item in _walk(value) if isinstance(item, str)]


def _algorithm_key(result: dict[str, Any]) -> str:
    value = str(result.get("algorithm_key") or result.get("algorithm_id") or "").lower()
    if "multispectral" in value or value == "m3m":
        return "multispectral_fertilization"
    if "satellite" in value:
        return "satellite_fertilization"
    if "rgb" in value:
        return "rgb_fertilization"
    return value


def _source_commit(result: dict[str, Any]) -> str | None:
    candidates = _dict_values(
        result,
        "algorithm_repository_head",
        "source_commit",
        "algorithm_source_commit",
    )
    for value in candidates:
        text = str(value or "").strip().lower()
        if len(text) == 40 and all(char in "0123456789abcdef" for char in text):
            return text
    return None


def _valid(evidence: str) -> ScientificValidityAssessment:
    return ScientificValidityAssessment(scientific_validity=VALID, evidence=evidence)


def _invalid(reason: str, evidence: str) -> ScientificValidityAssessment:
    return ScientificValidityAssessment(
        scientific_validity=INVALIDATED,
        invalidation_reason=reason,
        recompute_required=True,
        superseded_by_algorithm_commit=CANONICAL_ALGORITHM_SOURCE_COMMIT,
        evidence=evidence,
    )


def _review(reason: str, evidence: str) -> ScientificValidityAssessment:
    return ScientificValidityAssessment(
        scientific_validity=VALIDITY_REVIEW_REQUIRED,
        invalidation_reason=reason,
        recompute_required=False,
        superseded_by_algorithm_commit=CANONICAL_ALGORITHM_SOURCE_COMMIT,
        evidence=evidence,
    )


def _assess_rgb(result: dict[str, Any]) -> ScientificValidityAssessment:
    nni_modes = {str(value).strip().lower() for value in _dict_values(result, "nni_for_nr")}
    gradients = _dict_values(result, "synthetic_gradient")
    policies = {str(value).strip().upper() for value in _dict_values(result, "nni_unavailable_policy")}
    skip_values = _dict_values(result, "skip_classification")
    continuous_values = _dict_values(result, "continuous_mode", "continuous_spatial_variation")

    fallback = bool(nni_modes & {"fallback", "unavailable", "constant"})
    continuous = any(value is True for value in [*gradients, *skip_values, *continuous_values])
    if fallback and continuous:
        return _invalid(
            RGB_INVALIDATION_REASON,
            "metadata proves unusable/fallback NNI and continuous execution",
        )
    if "UNIFORM_BASELINE" in policies:
        return _valid("metadata records the corrected uniform-baseline policy")
    if nni_modes & {"used", "valid", "observed"}:
        return _valid("metadata records the unaffected normal NNI path")
    return _review(
        RGB_INVALIDATION_REASON,
        "metadata cannot prove whether unusable NNI and continuous fallback coincided",
    )


def _assess_m3m(result: dict[str, Any]) -> ScientificValidityAssessment:
    scopes = {
        str(value).strip().upper()
        for value in _dict_values(result, "si_mean_mask_scope", "m3m_si_mean_mask_scope")
    }
    if "CROP_MASK_INTERSECT_FINITE" in scopes:
        return _valid("metadata records the corrected crop-mask-and-finite SI mean")
    text_values = _strings(result)
    if any("phase5" in value or "phase 5" in value for value in text_values):
        return _invalid(
            M3M_INVALIDATION_REASON,
            "result provenance identifies the invalid pre-fix Phase 5 M3M evidence",
        )
    return _review(
        M3M_INVALIDATION_REASON,
        "pre-fix/unknown M3M metadata cannot prove whether non-crop SI affected the mean",
    )


def _radiometry_pairs(result: dict[str, Any]) -> list[tuple[float, float]]:
    pairs: list[tuple[float, float]] = []
    for item in _walk(result):
        if not isinstance(item, dict) or "scale" not in item:
            continue
        try:
            scale = float(item["scale"])
            offset = float(item.get("offset", 0.0))
        except (TypeError, ValueError):
            continue
        pairs.append((scale, offset))
    return pairs


def _assess_satellite(result: dict[str, Any]) -> ScientificValidityAssessment:
    modes = {
        str(value).strip().upper()
        for value in _dict_values(result, "radiometry_mode", "radiometry_policy")
    }
    if modes & {"PER_BAND_METADATA", "METADATA_DRIVEN", "RAW_SCALE_OFFSET_ONCE"}:
        return _valid("metadata records corrected per-band radiometry")
    if modes & {"METADATA_ABSENT_LEGACY_FALLBACK", "LEGACY_FALLBACK_METADATA_ABSENT"}:
        return _valid("metadata proves asset radiometry metadata was absent, preserving the fallback")

    pairs = _radiometry_pairs(result)
    if pairs:
        equivalent = all(abs(scale - 0.0001) <= 1e-12 and abs(offset) <= 1e-12 for scale, offset in pairs)
        if equivalent:
            return _valid("all recorded asset transforms are equivalent to the historical /10000 fallback")
        return _invalid(
            SATELLITE_INVALIDATION_REASON,
            "recorded STAC asset scale/offset is not equivalent to the historical /10000 fallback",
        )

    strings = _strings(result)
    stac_identified = any(
        token in value
        for value in strings
        for token in ("stac", "earth-search", "sentinel-2-l2a", "sentinel2-l2a")
    )
    evidence = (
        "STAC input is identified but selected asset scale/offset is missing"
        if stac_identified
        else "input provenance cannot distinguish STAC radiometry from metadata-free local fallback"
    )
    return _review(SATELLITE_INVALIDATION_REASON, evidence)


def assess_result(result: dict[str, Any]) -> ScientificValidityAssessment:
    recorded = str(result.get("scientific_validity") or "").strip().upper()
    if recorded in {VALID, INVALIDATED, VALIDITY_REVIEW_REQUIRED, NOT_APPLICABLE}:
        return ScientificValidityAssessment(
            scientific_validity=recorded,
            invalidation_reason=result.get("invalidation_reason"),
            recompute_required=bool(result.get("recompute_required")),
            superseded_by_algorithm_commit=result.get("superseded_by_algorithm_commit"),
            evidence=result.get("validity_evidence"),
        )

    algorithm_key = _algorithm_key(result)
    if algorithm_key not in {
        "rgb_fertilization",
        "multispectral_fertilization",
        "satellite_fertilization",
    }:
        return ScientificValidityAssessment(scientific_validity=NOT_APPLICABLE)

    if _source_commit(result) == CANONICAL_ALGORITHM_SOURCE_COMMIT:
        return _valid("runtime identity matches the canonical post-P0 algorithm commit")
    if algorithm_key == 'satellite_fertilization':
        from app.services.algorithm_runtime_identity_service import SATELLITE_SOURCE_CHECKPOINT
        identity = result.get('runtime_source_identity') or {}
        # Owner closure is a verified descendant of the post-P0 checkpoint;
        # processing.py and prescription_service.py are byte-identical. This
        # admits only its clean captured identity, never arbitrary descendants.
        if (identity.get('algorithm_repository_head') == SATELLITE_SOURCE_CHECKPOINT
            and identity.get('algorithm_worktree_dirty') is False
            and identity.get('runtime_entrypoint') == 'satellite_fertilizer/web_app.py'):
            return _valid('clean Satellite owner-closure runtime preserves the canonical post-P0 scientific implementation')
    if algorithm_key == "rgb_fertilization":
        return _assess_rgb(result)
    if algorithm_key == "multispectral_fertilization":
        return _assess_m3m(result)
    return _assess_satellite(result)


def annotate_result(result: dict[str, Any]) -> dict[str, Any]:
    assessment = assess_result(result)
    updated = dict(result)
    updated.update(
        {
            "scientific_validity": assessment.scientific_validity,
            "invalidation_reason": assessment.invalidation_reason,
            "recompute_required": assessment.recompute_required,
            "superseded_by_algorithm_commit": assessment.superseded_by_algorithm_commit,
            "validity_evidence": assessment.evidence,
        }
    )
    quality = dict(updated.get("quality_json") or {})
    quality["scientific_validity"] = assessment.scientific_validity
    if not assessment.reusable:
        quality["review_required"] = True
    updated["quality_json"] = quality
    if not assessment.reusable:
        updated["numeric_result_allowed"] = False
    return updated


def is_result_reusable(result: dict[str, Any]) -> bool:
    return assess_result(result).reusable
