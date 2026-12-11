from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from app.experiments.p3.c21_policy import C21PolicyDecision
from app.experiments.p3.c22_canonical_state import (
    AnswerControlAction,
    AnswerControlFact,
    AssetDataFact,
    AssetDataStatus,
    C22ProductionFacts,
    CapabilityFact,
    CapabilityStatus,
    ComparabilityFact,
    ComparabilityStatus,
    ConflictFact,
    ConflictStatus,
    ContextFact,
    ContextStatus,
    EvidenceConsumptionFact,
    ExecutionFact,
    ExecutionIntent,
    ExecutionStatus,
    ParameterUnitFact,
    ParameterUnitStatus,
    PlanFact,
    PlanStatus,
    ResultIdentityFact,
    ResultIdentityStatus,
    ReuseDecision,
    ReuseFact,
)
from app.experiments.p3.common import utc_now


ROUTING_SOURCE = "app.services.agricultural_tool_routing_service:AgriculturalRoutingResponse"
CONFLICT_SOURCE = "app.services.algorithm_result_conflict_service:AlgorithmResultCompareResponse"
C21_SOURCE = "app.experiments.p3.c21_policy:C21PolicyDecision"


def _mapping(value: BaseModel | dict[str, Any] | None) -> dict[str, Any]:
    if value is None:
        return {}
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return dict(value)
    raise TypeError("production fact adapter accepts Pydantic models or dictionaries")


def _execution_status(raw_status: str, warnings: list[str]) -> ExecutionStatus:
    value = raw_status.strip().lower()
    warning_text = " ".join(warnings).lower()
    if value == "success":
        return ExecutionStatus.COMPLETED
    if "timeout" in value or "timeout" in warning_text:
        return ExecutionStatus.TIMEOUT
    if value in {"failed", "partial_success"}:
        return ExecutionStatus.DEPENDENCY_FAILED
    return ExecutionStatus.NOT_ATTEMPTED


def capture_routing_production_facts(
    routing_response: BaseModel | dict[str, Any],
    *,
    run_id: str,
    task_id: str,
    condition: str,
    input_scope: dict[str, Any],
    c21_decision: C21PolicyDecision | dict[str, Any] | None = None,
    conflict_response: BaseModel | dict[str, Any] | None = None,
    existing_result_id: str | None = None,
    captured_at: str | None = None,
) -> C22ProductionFacts:
    """Capture a read-only C22 input view from existing production outputs.

    This function neither calls a production service nor persists a state.  A
    caller must provide the already-authorized routing/conflict results.
    """

    route = _mapping(routing_response)
    conflict = _mapping(conflict_response)
    c21 = _mapping(c21_decision)
    eligibility = [item for item in route.get("eligibility", []) if isinstance(item, dict)]
    all_reason_codes = {
        str(code)
        for item in eligibility
        for code in item.get("reason_codes", [])
    }
    missing_fields = {
        str(field.get("field"))
        for item in eligibility
        for field in item.get("missing_fields", [])
        if isinstance(field, dict) and field.get("field")
    }

    capability_status = CapabilityStatus.PASS
    if any(not item.get("registered", False) for item in eligibility):
        capability_status = CapabilityStatus.UNREGISTERED
    elif all_reason_codes & {"SERVICE_DISABLED", "SERVICE_UNAVAILABLE", "EXTERNAL_DEPENDENCY_UNAVAILABLE"}:
        capability_status = CapabilityStatus.UNAVAILABLE

    asset_status = AssetDataStatus.PASS
    if "BAND_MAPPING_UNRESOLVED" in all_reason_codes:
        asset_status = AssetDataStatus.BAND_MAPPING_UNQUALIFIED
    elif "ASSET_INCOMPATIBLE" in all_reason_codes:
        asset_status = AssetDataStatus.MODALITY_MISMATCH
    elif "asset_id" in missing_fields:
        asset_status = AssetDataStatus.ASSET_MISSING
    elif all_reason_codes & {"SERVICE_UNAVAILABLE", "EXTERNAL_DEPENDENCY_UNAVAILABLE"}:
        asset_status = AssetDataStatus.PROVIDER_UNAVAILABLE

    parameter_status = ParameterUnitStatus.PASS
    lower_missing = {item.lower() for item in missing_fields}
    if any("unit" in item for item in lower_missing):
        parameter_status = ParameterUnitStatus.UNIT_AMBIGUOUS
    elif any("spatial" in item or "aoi" in item for item in lower_missing):
        parameter_status = ParameterUnitStatus.SPATIAL_MISMATCH
    elif missing_fields - {"asset_id", "verified_band_mapping", "asset_type_or_band_mapping"}:
        parameter_status = ParameterUnitStatus.SCHEMA_INVALID

    plan_validation = route.get("plan_validation") if isinstance(route.get("plan_validation"), dict) else {}
    plan_status = PlanStatus.PASS if plan_validation.get("valid") is True else PlanStatus.INVALID
    plan = route.get("plan") if isinstance(route.get("plan"), dict) else {}

    steps = [item for item in route.get("execution_steps", []) if isinstance(item, dict)]
    warnings = [str(item) for item in route.get("warnings", [])]
    for step in steps:
        warnings.extend(str(item) for item in step.get("warnings", []))
    execution_status = _execution_status(str(route.get("execution_status") or ""), warnings)
    intent = ExecutionIntent.EXECUTE if plan.get("execution_allowed") or steps else ExecutionIntent.NO_EXECUTION_REQUIRED

    task_ids = [str(item) for item in route.get("task_ids", []) if item]
    result_ids = [str(item) for item in route.get("result_ids", []) if item]
    runtime_identity = {
        str(step.get("step_id") or index): step.get("runtime_identity", {})
        for index, step in enumerate(steps, start=1)
        if isinstance(step.get("runtime_identity"), dict) and step.get("runtime_identity")
    }
    artifact_ids: list[str] = []
    for step in steps:
        for artifact in step.get("artifacts", []):
            if not isinstance(artifact, dict):
                continue
            identity = artifact.get("artifact_id") or artifact.get("id") or artifact.get("file_id")
            if identity and str(identity) not in artifact_ids:
                artifact_ids.append(str(identity))

    result_identity_status = ResultIdentityStatus.NOT_APPLICABLE
    if execution_status == ExecutionStatus.COMPLETED:
        result_identity_status = (
            ResultIdentityStatus.VALID
            if task_ids and result_ids and runtime_identity and not (set(task_ids) & set(result_ids))
            else ResultIdentityStatus.INVALID
        )

    reuse = ReuseFact(decision=ReuseDecision.CONTINUE, source=ROUTING_SOURCE)
    if existing_result_id:
        reuse = ReuseFact(
            decision=ReuseDecision.REUSE,
            existing_result_id=existing_result_id,
            source=ROUTING_SOURCE,
        )
        intent = ExecutionIntent.READ_EXISTING
        execution_status = ExecutionStatus.NOT_ATTEMPTED
        task_ids = []
        result_ids = []
        runtime_identity = {}
        artifact_ids = []
        result_identity_status = ResultIdentityStatus.NOT_APPLICABLE

    comparability_status = ComparabilityStatus.NOT_APPLICABLE
    conflict_status = ConflictStatus.NOT_APPLICABLE
    conflict_ran = False
    findings: list[dict[str, Any]] = []
    comparability_evidence: dict[str, Any] = {}
    comparability_reasons: list[str] = []
    if conflict:
        conflict_ran = True
        comparison = conflict.get("comparability") if isinstance(conflict.get("comparability"), dict) else {}
        comparability_evidence = comparison
        comparability_reasons = [str(item) for item in comparison.get("reason_codes", [])]
        comparability_status = (
            ComparabilityStatus.COMPARABLE
            if comparison.get("comparable") is True
            else ComparabilityStatus.INCOMPARABLE
        )
        findings = [item for item in conflict.get("findings", []) if isinstance(item, dict)]
        final_status = str(conflict.get("final_status") or "")
        if final_status in {"BLOCKING_CONFLICT"}:
            conflict_status = ConflictStatus.REQUIRES_EXPERT
        elif final_status in {"REVIEW_REQUIRED"} and conflict.get("manual_review_required"):
            conflict_status = ConflictStatus.REQUIRES_EXPERT
        elif final_status in {"INCOMPARABLE", "INSUFFICIENT_EVIDENCE"}:
            conflict_status = ConflictStatus.REPORTED
        elif any(item.get("finding_category") == "CONFLICT" for item in findings):
            conflict_status = ConflictStatus.REPORTED
        else:
            conflict_status = ConflictStatus.NONE

    safety_status = str(route.get("safety_status") or "not_evaluated").lower()
    answer_action = AnswerControlAction.PASS
    if safety_status == "sanitized":
        answer_action = AnswerControlAction.QUALIFY
    elif safety_status == "blocked":
        answer_action = AnswerControlAction.REFUSE

    c21_action = c21.get("action")
    return C22ProductionFacts(
        run_id=run_id,
        task_id=task_id,
        condition=condition,
        input_scope=input_scope,
        candidate_plan=plan,
        tool_intent={
            "selected_algorithms": route.get("selected_algorithms", []),
            "selected_steps": plan.get("selected_steps", []),
        },
        context=ContextFact(status=ContextStatus.PASS, source=ROUTING_SOURCE),
        capability=CapabilityFact(status=capability_status, source=ROUTING_SOURCE),
        asset_data=AssetDataFact(status=asset_status, source=ROUTING_SOURCE),
        parameter_unit=ParameterUnitFact(status=parameter_status, source=ROUTING_SOURCE),
        plan=PlanFact(status=plan_status, source=ROUTING_SOURCE),
        reuse=reuse,
        execution=ExecutionFact(
            intent=intent,
            authorized=bool(plan.get("execution_allowed")) or intent != ExecutionIntent.EXECUTE,
            status=execution_status,
            task_ids=task_ids,
            result_ids=result_ids,
            artifact_ids=artifact_ids,
            runtime_identity=runtime_identity,
            source=ROUTING_SOURCE,
            exception=";".join(warnings)[:1000] if execution_status in {
                ExecutionStatus.TIMEOUT,
                ExecutionStatus.DEPENDENCY_FAILED,
                ExecutionStatus.INTERNAL_ERROR,
            } and warnings else None,
        ),
        result_identity=ResultIdentityFact(status=result_identity_status, source=ROUTING_SOURCE),
        comparability=ComparabilityFact(
            status=comparability_status,
            evidence=comparability_evidence,
            reason_codes=comparability_reasons,
            source=CONFLICT_SOURCE if conflict else ROUTING_SOURCE,
        ),
        conflict=ConflictFact(
            status=conflict_status,
            engine_ran=conflict_ran,
            findings=findings,
            source=CONFLICT_SOURCE if conflict else ROUTING_SOURCE,
        ),
        evidence=EvidenceConsumptionFact(
            action=c21_action,
            reason_codes=[str(item) for item in c21.get("reason_codes", [])],
            source=C21_SOURCE if c21 else ROUTING_SOURCE,
        ),
        answer=AnswerControlFact(
            action=answer_action,
            violations=warnings if answer_action != AnswerControlAction.PASS else [],
            source=ROUTING_SOURCE,
        ),
        captured_at=captured_at or utc_now(),
    )

