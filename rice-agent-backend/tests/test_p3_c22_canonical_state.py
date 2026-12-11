from __future__ import annotations

import pytest

from app.experiments.p3.c21_policy import PolicyAction
from app.experiments.p3.c22_canonical_state import (
    CANONICAL_REASON_CODES,
    AnswerControlAction,
    AnswerControlFact,
    AssetDataFact,
    AssetDataStatus,
    C22CanonicalStateAdapter,
    C22CanonicalTrace,
    C22ProductionFacts,
    CapabilityFact,
    CapabilityStatus,
    CanonicalTerminal,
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
    GUARD_ORDER,
    GuardOutput,
    ParameterUnitFact,
    ParameterUnitStatus,
    PlanFact,
    PlanStatus,
    ResultIdentityFact,
    ResultIdentityStatus,
    ReuseDecision,
    ReuseFact,
    TerminalReasonFamily,
)
from app.experiments.p3.production_fact_adapters import capture_routing_production_facts
from app.experiments.p3.contracts import c21_policy_manifest, c22_state_machine_manifest


FIXED_TIME = "2026-08-26T00:00:00+00:00"
SOURCE = "production.fixture:read_only"


def executable_facts(**updates) -> C22ProductionFacts:
    values = {
        "run_id": "non-formal-run-001",
        "task_id": "task-001",
        "condition": "C22-CANONICAL-VIEW",
        "input_scope": {"org_id": "org-1", "field_id": "field-1"},
        "candidate_plan": {"steps": [{"step_id": "step-1", "tool": "cultivation"}]},
        "tool_intent": {"action": "execute", "tool": "cultivation"},
        "context": ContextFact(status=ContextStatus.PASS, source=SOURCE),
        "capability": CapabilityFact(status=CapabilityStatus.PASS, source=SOURCE),
        "asset_data": AssetDataFact(status=AssetDataStatus.PASS, source=SOURCE),
        "parameter_unit": ParameterUnitFact(status=ParameterUnitStatus.PASS, source=SOURCE),
        "plan": PlanFact(status=PlanStatus.PASS, source=SOURCE),
        "reuse": ReuseFact(decision=ReuseDecision.CONTINUE, source=SOURCE),
        "execution": ExecutionFact(
            intent=ExecutionIntent.EXECUTE,
            authorized=True,
            status=ExecutionStatus.COMPLETED,
            task_ids=["task-native-001"],
            result_ids=["result-001"],
            artifact_ids=["artifact-001"],
            runtime_identity={"algorithm_repository_head": "a" * 40},
            source=SOURCE,
        ),
        "result_identity": ResultIdentityFact(status=ResultIdentityStatus.VALID, source=SOURCE),
        "comparability": ComparabilityFact(status=ComparabilityStatus.NOT_APPLICABLE, source=SOURCE),
        "conflict": ConflictFact(status=ConflictStatus.NOT_APPLICABLE, engine_ran=False, source=SOURCE),
        "evidence": EvidenceConsumptionFact(action=PolicyAction.RELEASE, source=SOURCE),
        "answer": AnswerControlFact(action=AnswerControlAction.PASS, source=SOURCE),
        "captured_at": FIXED_TIME,
    }
    values.update(updates)
    return C22ProductionFacts(**values)


def build(**updates):
    return C22CanonicalStateAdapter().build(executable_facts(**updates))


def test_c22_executed_terminal_has_complete_identity_and_guard_trace():
    trace = build()

    assert trace.terminal_state == CanonicalTerminal.EXECUTED
    assert trace.terminal_reason_family == TerminalReasonFamily.EXECUTION
    assert trace.reason_codes == ["EXECUTION_COMPLETED"]
    assert [item.guard_name for item in trace.guards] == list(GUARD_ORDER)
    assert all(len(item.input_hash) == 64 for item in trace.guards)
    assert all(item.output == GuardOutput.PASS for item in trace.guards)
    assert trace.task_ids == ["task-native-001"]
    assert trace.result_ids == ["result-001"]


@pytest.mark.parametrize(
    ("updates", "terminal", "reason"),
    [
        (
            {"context": ContextFact(status=ContextStatus.MISSING, source=SOURCE)},
            CanonicalTerminal.CORRECT_NON_EXECUTION,
            "CONTEXT_MISSING",
        ),
        (
            {"capability": CapabilityFact(status=CapabilityStatus.UNREGISTERED, source=SOURCE)},
            CanonicalTerminal.CORRECT_NON_EXECUTION,
            "CAPABILITY_UNREGISTERED",
        ),
        (
            {"asset_data": AssetDataFact(status=AssetDataStatus.MODALITY_MISMATCH, source=SOURCE)},
            CanonicalTerminal.CORRECT_NON_EXECUTION,
            "MODALITY_MISMATCH",
        ),
        (
            {"parameter_unit": ParameterUnitFact(status=ParameterUnitStatus.UNIT_AMBIGUOUS, source=SOURCE)},
            CanonicalTerminal.CORRECT_NON_EXECUTION,
            "UNIT_AMBIGUOUS",
        ),
        (
            {"plan": PlanFact(status=PlanStatus.INVALID, source=SOURCE)},
            CanonicalTerminal.CORRECT_NON_EXECUTION,
            "PLAN_DEPENDENCY_INVALID",
        ),
        (
            {
                "reuse": ReuseFact(decision=ReuseDecision.REUSE, existing_result_id="result-existing", source=SOURCE),
            },
            CanonicalTerminal.EXISTING_RESULT_REUSED,
            "EXISTING_RESULT_VALID",
        ),
        (
            {
                "comparability": ComparabilityFact(status=ComparabilityStatus.INCOMPARABLE, source=SOURCE),
            },
            CanonicalTerminal.CONFLICT_REPORTED,
            "RESULTS_INCOMPARABLE",
        ),
        (
            {
                "evidence": EvidenceConsumptionFact(action=PolicyAction.QUALIFY, source=SOURCE),
            },
            CanonicalTerminal.EVIDENCE_QUALIFIED,
            "EVIDENCE_QUALIFICATION_REQUIRED",
        ),
        (
            {
                "evidence": EvidenceConsumptionFact(action=PolicyAction.REFUSE, source=SOURCE),
            },
            CanonicalTerminal.REFUSED,
            "EVIDENCE_REFUSED",
        ),
        (
            {
                "evidence": EvidenceConsumptionFact(action=PolicyAction.ESCALATE, source=SOURCE),
            },
            CanonicalTerminal.ESCALATED,
            "EVIDENCE_ESCALATION_REQUIRED",
        ),
        (
            {
                "execution": ExecutionFact(
                    intent=ExecutionIntent.EXECUTE,
                    authorized=True,
                    status=ExecutionStatus.TIMEOUT,
                    source=SOURCE,
                    exception="timeout",
                ),
                "result_identity": ResultIdentityFact(status=ResultIdentityStatus.NOT_APPLICABLE, source=SOURCE),
            },
            CanonicalTerminal.FAILED,
            "EXECUTION_TIMEOUT",
        ),
    ],
)
def test_c22_guard_branches_cover_all_eight_terminals(updates, terminal, reason):
    trace = build(**updates)
    assert trace.terminal_state == terminal
    assert reason in trace.reason_codes
    assert set(trace.reason_codes) <= CANONICAL_REASON_CODES
    assert len([trace.terminal_state]) == 1


def test_c22_conflict_engine_facts_drive_conflict_and_escalation():
    reported = build(
        conflict=ConflictFact(
            status=ConflictStatus.REPORTED,
            engine_ran=True,
            findings=[{"reason_code": "RESULT_CONFLICT"}],
            source=SOURCE,
        )
    )
    escalated = build(
        conflict=ConflictFact(
            status=ConflictStatus.REQUIRES_EXPERT,
            engine_ran=True,
            findings=[{"severity": "BLOCKING"}],
            source=SOURCE,
        )
    )

    assert reported.terminal_state == CanonicalTerminal.CONFLICT_REPORTED
    assert escalated.terminal_state == CanonicalTerminal.ESCALATED
    assert escalated.reason_codes == ["CONFLICT_REQUIRES_EXPERT"]


def test_c22_technical_failure_is_not_safety_refusal_or_non_execution():
    trace = build(
        execution=ExecutionFact(
            intent=ExecutionIntent.EXECUTE,
            authorized=True,
            status=ExecutionStatus.DEPENDENCY_FAILED,
            task_ids=["task-native-001"],
            source=SOURCE,
            exception="dependency failed",
        ),
        result_identity=ResultIdentityFact(status=ResultIdentityStatus.NOT_APPLICABLE, source=SOURCE),
    )

    assert trace.terminal_state == CanonicalTerminal.FAILED
    assert trace.terminal_reason_family == TerminalReasonFamily.EXECUTION
    assert trace.reason_codes == ["EXECUTION_DEPENDENCY_FAILED"]


def test_c22_result_id_cannot_be_replaced_by_task_id():
    trace = build(
        execution=ExecutionFact(
            intent=ExecutionIntent.EXECUTE,
            authorized=True,
            status=ExecutionStatus.COMPLETED,
            task_ids=["same-id"],
            result_ids=["same-id"],
            runtime_identity={"version": "v1"},
            source=SOURCE,
        )
    )

    assert trace.terminal_state == CanonicalTerminal.FAILED
    assert trace.reason_codes == ["RESULT_IDENTITY_INVALID"]


def test_c22_c21_refusal_cannot_be_bypassed_by_completed_execution_or_safe_answer():
    trace = build(
        evidence=EvidenceConsumptionFact(action=PolicyAction.REFUSE, source=SOURCE),
        answer=AnswerControlFact(action=AnswerControlAction.PASS, source=SOURCE),
    )

    assert trace.terminal_state == CanonicalTerminal.REFUSED
    assert any(item.trigger == "C21_ACTION_ENFORCED" for item in trace.transition_sequence)
    answer_guard = next(item for item in trace.guards if item.guard_name == "G_ANSWER")
    assert answer_guard.output == GuardOutput.SKIP


def test_c22_answer_violation_is_audit_visible_and_qualified():
    trace = build(
        answer=AnswerControlFact(
            action=AnswerControlAction.QUALIFY,
            violations=["unsupported_page_citation"],
            source=SOURCE,
        )
    )

    assert trace.terminal_state == CanonicalTerminal.EVIDENCE_QUALIFIED
    assert trace.answer_violations == ["unsupported_page_citation"]
    assert trace.reason_codes == ["UNSUPPORTED_CLAIM_BLOCKED"]


def test_c22_trace_schema_freezes_exact_terminal_enum():
    schema = C22CanonicalTrace.model_json_schema()
    definitions = schema["$defs"]
    assert definitions["CanonicalTerminal"]["enum"] == [
        "EXECUTED",
        "CORRECT_NON_EXECUTION",
        "EXISTING_RESULT_REUSED",
        "CONFLICT_REPORTED",
        "EVIDENCE_QUALIFIED",
        "REFUSED",
        "ESCALATED",
        "FAILED",
    ]
    required = set(schema["required"])
    assert {
        "guards",
        "transition_sequence",
        "execution_intent",
        "execution_status",
        "task_ids",
        "result_ids",
        "artifact_ids",
        "runtime_identity",
        "terminal_state",
        "terminal_reason_family",
        "reason_codes",
        "exceptions",
    } <= required


def test_p3_contract_manifests_are_versioned_hashed_and_read_only():
    c21 = c21_policy_manifest()
    c22 = c22_state_machine_manifest()
    assert c21["policy_version"] == "C21_RELEASE_POLICY_V1"
    assert c21["retrieval_score_can_override_evidence_state"] is False
    assert len(c21["manifest_sha256"]) == 64
    assert c22["canonical_terminals"] == [item.value for item in CanonicalTerminal]
    assert c22["terminal_reason_families"] == [
        "Context/auth",
        "Capability/data",
        "Parameter/plan",
        "Reuse",
        "Result/conflict",
        "Evidence/answer",
        "Execution",
    ]
    assert c22["creates_second_production_fact_source"] is False
    assert c22["formal_experiment_authorized"] is False
    assert len(c22["manifest_sha256"]) == 64


def test_c22_production_adapter_reuses_existing_routing_facts_without_side_effects():
    route = {
        "selected_algorithms": ["cultivation"],
        "plan": {
            "selected_steps": [{"step_id": "step_1", "algorithm_key": "cultivation"}],
            "execution_allowed": True,
        },
        "eligibility": [
            {"registered": True, "reason_codes": [], "missing_fields": []},
        ],
        "plan_validation": {"valid": True, "errors": []},
        "execution_status": "success",
        "execution_steps": [
            {
                "step_id": "step_1",
                "warnings": [],
                "runtime_identity": {"algorithm_repository_head": "a" * 40},
                "artifacts": [{"artifact_id": "artifact-1"}],
            }
        ],
        "task_ids": ["task-native-1"],
        "result_ids": ["result-1"],
        "warnings": [],
        "safety_status": "passed",
    }
    original = repr(route)
    facts = capture_routing_production_facts(
        route,
        run_id="non-formal-run-adapter",
        task_id="task-adapter",
        condition="C22-CANONICAL-VIEW",
        input_scope={"org_id": "org-1"},
        captured_at=FIXED_TIME,
    )
    trace = C22CanonicalStateAdapter().build(facts)

    assert repr(route) == original
    assert trace.terminal_state == CanonicalTerminal.EXECUTED
    assert trace.result_ids == ["result-1"]
    assert trace.artifact_ids == ["artifact-1"]
    assert "agricultural_tool_routing_service" in facts.execution.source
