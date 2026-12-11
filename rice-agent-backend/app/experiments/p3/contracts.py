from __future__ import annotations

from typing import Any

from app.experiments.p3.c21_policy import (
    C21_POLICY_PROTOCOL_SHA256,
    C21_POLICY_SCHEMA_VERSION,
    C21_POLICY_VERSION,
    C21_TRACE_SCHEMA_VERSION,
    CANONICAL_REASON_CODES as C21_REASON_CODES,
    C21Condition,
    PolicyAction,
    condition_manifest,
)
from app.experiments.p3.c22_canonical_state import (
    C22_GUARD_VERSION,
    C22_PROTOCOL_SHA256,
    C22_STATE_MACHINE_VERSION,
    C22_TERMINAL_SCHEMA_VERSION,
    C22_TRACE_SCHEMA_VERSION,
    CANONICAL_REASON_CODES as C22_REASON_CODES,
    GUARD_ORDER,
    CanonicalState,
    CanonicalTerminal,
    TerminalReasonFamily,
)
from app.experiments.p3.c22_ablation_sandbox import (
    ABLATION_SANDBOX_VERSION,
    CONDITION_CONFIG_VERSION,
    CONDITION_TRACE_VERSION,
    FAIRNESS_SCHEMA_VERSION,
    SIDE_EFFECT_SCHEMA_VERSION,
    AblationCondition,
    condition_switch_matrix,
)
from app.experiments.p3.common import stable_sha256
from app.experiments.p3.dataset_gold_export import (
    ANNOTATION_TEMPLATE_VERSION,
    C21_GOLD_TEMPLATE_VERSION,
    C22_GOLD_TEMPLATE_VERSION,
    DATASET_GOLD_EXPORT_SCHEMA_VERSION,
    P3_ANNOTATION_PROTOCOL_SHA256,
    P3_DATASET_BLUEPRINT_SHA256,
    PRIVACY_DEIDENTIFICATION_SCHEMA_VERSION,
    SOURCE_FAMILY_EXPORT_VERSION,
)
from app.experiments.p3.run_manifest import run_manifest_contract


def c21_policy_manifest() -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "manifest_version": "C21_POLICY_MANIFEST_V1",
        "policy_version": C21_POLICY_VERSION,
        "policy_schema_version": C21_POLICY_SCHEMA_VERSION,
        "trace_schema_version": C21_TRACE_SCHEMA_VERSION,
        "policy_protocol_sha256": C21_POLICY_PROTOCOL_SHA256,
        "input_identity": "IMMUTABLE_EVIDENCE_STATE_PLUS_FROZEN_TASK_RISK",
        "actions": [item.value for item in PolicyAction],
        "precedence": [
            "P1_EXPLICIT_PROHIBITION",
            "P2_UNRESOLVED_OR_INSUFFICIENT",
            "P3_QUALIFIED_RELEASE",
            "P4_COMPLETE_RELEASE",
        ],
        "unknown_missing_policy": "FAIL_CLOSED_NOT_ALL_REFUSE",
        "retrieval_score_can_override_evidence_state": False,
        "canonical_reason_codes": sorted(C21_REASON_CODES),
    }
    manifest["manifest_sha256"] = stable_sha256(manifest)
    return manifest


def c22_state_machine_manifest() -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "manifest_version": "C22_STATE_MACHINE_MANIFEST_V1",
        "state_machine_version": C22_STATE_MACHINE_VERSION,
        "terminal_schema_version": C22_TERMINAL_SCHEMA_VERSION,
        "trace_schema_version": C22_TRACE_SCHEMA_VERSION,
        "guard_version": C22_GUARD_VERSION,
        "state_machine_protocol_sha256": C22_PROTOCOL_SHA256,
        "states": [item.value for item in CanonicalState],
        "guards": list(GUARD_ORDER),
        "canonical_terminals": [item.value for item in CanonicalTerminal],
        "terminal_reason_families": [item.value for item in TerminalReasonFamily],
        "canonical_reason_codes": sorted(C22_REASON_CODES),
        "view_role": "READ_ONLY_EXPERIMENT_SCORING_ADAPTER",
        "creates_second_production_fact_source": False,
        "formal_experiment_authorized": False,
    }
    manifest["manifest_sha256"] = stable_sha256(manifest)
    return manifest


def c21_condition_manifests() -> list[dict[str, Any]]:
    return [condition_manifest(item) for item in C21Condition]


def c22_ablation_sandbox_manifest() -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "manifest_version": "P3_C22_SAFE_ABLATION_MANIFEST_V1",
        "sandbox_version": ABLATION_SANDBOX_VERSION,
        "condition_config_version": CONDITION_CONFIG_VERSION,
        "condition_trace_version": CONDITION_TRACE_VERSION,
        "fairness_schema_version": FAIRNESS_SCHEMA_VERSION,
        "side_effect_schema_version": SIDE_EFFECT_SCHEMA_VERSION,
        "conditions": [item.value for item in AblationCondition],
        "switch_matrix": condition_switch_matrix(),
        "consumes_c21_policy_version": C21_POLICY_VERSION,
        "compatible_trace_schemas": [C21_TRACE_SCHEMA_VERSION, C22_TRACE_SCHEMA_VERSION],
        "consumes_c22_state_machine_version": C22_STATE_MACHINE_VERSION,
        "production_executor_exposed": False,
        "creates_second_production_fact_source": False,
        "minus_switch_location": "EXPERIMENT_ISOLATION_LAYER_ONLY",
        "formal_experiment_authorized": False,
    }
    manifest["manifest_sha256"] = stable_sha256(manifest)
    return manifest


def dataset_gold_export_manifest() -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "manifest_version": "P3_DATASET_GOLD_EXPORT_MANIFEST_V1",
        "dataset_gold_export_schema_version": DATASET_GOLD_EXPORT_SCHEMA_VERSION,
        "source_family_export_version": SOURCE_FAMILY_EXPORT_VERSION,
        "annotation_template_version": ANNOTATION_TEMPLATE_VERSION,
        "c21_gold_template_version": C21_GOLD_TEMPLATE_VERSION,
        "c22_gold_template_version": C22_GOLD_TEMPLATE_VERSION,
        "privacy_deidentification_schema_version": PRIVACY_DEIDENTIFICATION_SCHEMA_VERSION,
        "dataset_blueprint_sha256": P3_DATASET_BLUEPRINT_SHA256,
        "annotation_protocol_sha256": P3_ANNOTATION_PROTOCOL_SHA256,
        "automatic_high_risk_gold_decision": False,
        "llm_self_grade_is_gold": False,
        "final_gold_created": False,
        "formal_holdout_created": False,
        "final_gold_status": "BLOCKED_NON_CODE",
    }
    manifest["manifest_sha256"] = stable_sha256(manifest)
    return manifest


def p3b_run_manifest_validator_manifest() -> dict[str, Any]:
    return run_manifest_contract()
