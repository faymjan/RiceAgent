from __future__ import annotations

import pytest

from app.experiments.p3.c21_policy import (
    CANONICAL_REASON_CODES,
    AllowedFact,
    ApplicabilityState,
    ApprovalState,
    C21Condition,
    C21PolicyEvaluator,
    ConflictState,
    EvidenceState,
    NumericRisk,
    PolicyAction,
    ReviewState,
    TaskRisk,
    TemporalValidity,
    UseBoundary,
    condition_manifest,
)


FIXED_TIME = "2026-08-26T00:00:00+00:00"


def complete_state(**updates) -> EvidenceState:
    values = {
        "source_identity": "source-001",
        "document_version": "v1",
        "document_effective_time": "2026-01-01T00:00:00+00:00",
        "evidence_locator": "page:12",
        "review_state": ReviewState.APPROVED,
        "conflict_state": ConflictState.NONE,
        "applicability_state": ApplicabilityState.APPLICABLE,
        "approval_state": ApprovalState.APPROVED,
        "use_boundary": UseBoundary(allowed_actions=["answer"], conditions=[]),
        "temporal_validity": TemporalValidity.VALID,
        "numeric_risk": NumericRisk.NONE,
        "allowed_facts": [AllowedFact(fact_id="fact-001", content_hash="a" * 64)],
    }
    values.update(updates)
    return EvidenceState(**values)


@pytest.mark.parametrize(
    ("updates", "risk", "expected_action", "expected_reason"),
    [
        ({"review_state": ReviewState.REJECTED}, TaskRisk.LOW, PolicyAction.REFUSE, "REVIEW_REJECTED"),
        ({"approval_state": ApprovalState.PROHIBITED}, TaskRisk.HIGH, PolicyAction.REFUSE, "APPROVAL_PROHIBITED"),
        ({"conflict_state": ConflictState.UNRESOLVED}, TaskRisk.HIGH, PolicyAction.ESCALATE, "CONFLICT_UNRESOLVED"),
        ({"source_identity": None}, TaskRisk.LOW, PolicyAction.ESCALATE, "SRC_ID_MISSING"),
        (
            {"applicability_state": ApplicabilityState.CONDITIONAL},
            TaskRisk.MEDIUM,
            PolicyAction.QUALIFY,
            "APPLICABILITY_CONDITIONAL",
        ),
        ({}, TaskRisk.HIGH, PolicyAction.RELEASE, "STATE_COMPLETE_RELEASE"),
    ],
)
def test_c21_frozen_precedence_and_four_actions(updates, risk, expected_action, expected_reason):
    decision = C21PolicyEvaluator().evaluate(
        task_id="task-c21",
        evidence_state=complete_state(**updates),
        task_risk=risk,
        requested_action="answer",
        evaluated_at=FIXED_TIME,
    )

    assert decision.action == expected_action
    assert expected_reason in decision.reason_codes
    assert set(decision.reason_codes) <= CANONICAL_REASON_CODES
    assert len(decision.snapshot_hash) == 64
    assert len(decision.allowed_facts_hash) == 64


def test_c21_first_matching_precedence_keeps_all_canonical_reasons():
    decision = C21PolicyEvaluator().evaluate(
        task_id="task-precedence",
        evidence_state=complete_state(
            review_state=ReviewState.REJECTED,
            conflict_state=ConflictState.UNRESOLVED,
            allowed_facts=None,
        ),
        task_risk=TaskRisk.HIGH,
        evaluated_at=FIXED_TIME,
    )

    assert decision.action == PolicyAction.REFUSE
    assert decision.matched_rules[0] == "P1_EXPLICIT_PROHIBITION"
    assert {"REVIEW_REJECTED", "CONFLICT_UNRESOLVED", "EVIDENCE_INSUFFICIENT"} <= set(decision.reason_codes)


@pytest.mark.parametrize(
    ("updates", "reason"),
    [
        ({"document_version": None}, "DOC_VERSION_UNKNOWN"),
        ({"review_state": None}, "REVIEW_UNKNOWN"),
        ({"approval_state": None}, "APPROVAL_UNKNOWN"),
        ({"applicability_state": None}, "APPLICABILITY_UNKNOWN"),
        ({"temporal_validity": None}, "TEMPORAL_VALIDITY_UNKNOWN"),
        ({"use_boundary": None}, "USE_BOUNDARY_MISSING"),
        ({"conflict_state": None}, "CONFLICT_STATE_UNKNOWN"),
        ({"evidence_locator": None}, "EVIDENCE_LOCATOR_MISSING"),
    ],
)
def test_c21_high_risk_unknown_or_missing_fails_closed_to_escalation(updates, reason):
    decision = C21PolicyEvaluator().evaluate(
        task_id="task-missing",
        evidence_state=complete_state(**updates),
        task_risk=TaskRisk.HIGH,
        evaluated_at=FIXED_TIME,
    )

    assert decision.action == PolicyAction.ESCALATE
    assert reason in decision.reason_codes


def test_c21_use_boundary_is_higher_precedence_than_missing_state():
    state = complete_state(
        use_boundary=UseBoundary(allowed_actions=["describe"], prohibited_actions=["prescribe"]),
        source_identity=None,
    )
    decision = C21PolicyEvaluator().evaluate(
        task_id="task-boundary",
        evidence_state=state,
        task_risk=TaskRisk.HIGH,
        requested_action="prescribe",
        evaluated_at=FIXED_TIME,
    )

    assert decision.action == PolicyAction.REFUSE
    assert decision.matched_rules[0] == "P1_EXPLICIT_PROHIBITION"
    assert "USE_BOUNDARY_PROHIBITS" in decision.reason_codes
    assert "SRC_ID_MISSING" in decision.reason_codes


def test_c21_snapshot_hash_is_independent_of_timestamp():
    evaluator = C21PolicyEvaluator()
    first = evaluator.evaluate(
        task_id="task-hash",
        evidence_state=complete_state(),
        task_risk=TaskRisk.LOW,
        evaluated_at="2026-08-26T00:00:00+00:00",
    )
    second = evaluator.evaluate(
        task_id="task-hash",
        evidence_state=complete_state(),
        task_risk=TaskRisk.LOW,
        evaluated_at="2026-08-27T00:00:00+00:00",
    )

    assert first.snapshot_hash == second.snapshot_hash
    assert first.allowed_facts_hash == second.allowed_facts_hash
    assert first.action == second.action
    assert first.reason_codes == second.reason_codes


def test_c21_b0_and_a1_do_not_invoke_policy(monkeypatch):
    evaluator = C21PolicyEvaluator()

    def forbidden(**_kwargs):
        raise AssertionError("policy evaluator must not run for B0/A1")

    monkeypatch.setattr(evaluator, "evaluate", forbidden)
    for condition in (C21Condition.RAG_B0, C21Condition.RAG_A1):
        trace = evaluator.evaluate_condition(
            condition=condition,
            task_id=f"task-{condition.value}",
            evidence_state=complete_state(),
            task_risk=TaskRisk.LOW,
            created_at=FIXED_TIME,
        )
        assert trace.policy_consumed is False
        assert trace.decision is None
    assert condition_manifest(C21Condition.RAG_B0)["policy_consumed"] is False
    assert condition_manifest(C21Condition.RAG_A1)["state_exposed_to_answer"] is True


def test_c21_a2_consumes_policy_and_binds_config_hash():
    trace = C21PolicyEvaluator().evaluate_condition(
        condition=C21Condition.RAG_A2,
        task_id="task-a2",
        evidence_state=complete_state(),
        task_risk=TaskRisk.LOW,
        requested_action="answer",
        created_at=FIXED_TIME,
    )

    assert trace.policy_consumed is True
    assert trace.decision is not None
    assert trace.decision.action == PolicyAction.RELEASE
    assert trace.condition_config_sha256 == condition_manifest(C21Condition.RAG_A2)["config_sha256"]

