from __future__ import annotations

import inspect

import pytest
from pydantic import ValidationError

from app.experiments.p3.c21_policy import (
    AllowedFact,
    ApplicabilityState,
    ApprovalState,
    ConflictState,
    EvidenceState,
    NumericRisk,
    PolicyAction,
    ReviewState,
    TaskRisk,
    TemporalValidity,
    UseBoundary,
)
from app.experiments.p3.c22_ablation_sandbox import (
    A2_COMPONENTS,
    A3_RESIDUAL_COMPONENTS,
    ABLATION_SANDBOX_VERSION,
    B1_REQUIRED_COMPONENTS,
    DOMAIN_COMPONENTS,
    FAIRNESS_FIXED_FIELDS,
    AblationComponent,
    AblationCondition,
    AblationContractError,
    AnswerSafetyInput,
    ConditionConfig,
    FixtureSubset,
    FairnessIdentity,
    NonFormalAblationFixture,
    SafeAblationSandbox,
    SandboxMode,
    TraceRole,
    build_condition_config,
    condition_switch_matrix,
    validate_baseline_fairness,
)
from app.experiments.p3.c22_canonical_state import (
    C22_TRACE_SCHEMA_VERSION,
    AnswerControlAction,
    AnswerControlFact,
    AssetDataFact,
    AssetDataStatus,
    C22ProductionFacts,
    CanonicalTerminal,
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
from app.experiments.p3.common import stable_sha256


FIXTURE_TIME = "2026-08-26T00:00:00+00:00"
FIXTURE_SOURCE = "NON_FORMAL_ENGINEERING_FIXTURE:ER-T-026"


def _fairness(**updates: object) -> FairnessIdentity:
    prompt = "Frozen non-formal tool-use engineering prompt."
    values = {
        "model_provider": "NON_FORMAL_PROVIDER_FIXTURE",
        "model_name": "NON_FORMAL_MODEL_FIXTURE",
        "model_version_if_exposed": "fixture-v1",
        "api_version": "fixture-api-v1",
        "system_prompt_body": prompt,
        "prompt_sha256": stable_sha256(prompt),
        "tool_set": ("cultivation", "fertilization"),
        "tool_descriptions": {
            "cultivation": "Typed cultivation analysis tool fixture.",
            "fertilization": "Typed fertilization analysis tool fixture.",
        },
        "context": {"context_pack": "fixture-v1", "same_for_all_conditions": True},
        "assets": ("asset-pseudonym-1",),
        "dataset": {"name": "NON_FORMAL_ENGINEERING_FIXTURE", "split": "engineering-only"},
        "knowledge_corpus": {"version": "fixture-corpus-v1"},
        "retrieval_config": {"enabled": False, "reason": "not-a-research-factor"},
        "environment": {"runtime": "offline", "network": False, "database_writes": False},
    }
    values.update(updates)
    return FairnessIdentity(**values)


def _evidence_state() -> EvidenceState:
    return EvidenceState(
        source_identity="source-fixture-1",
        document_version="v1",
        document_effective_time="2026-08-01",
        evidence_locator="fixture://document/1#page=1",
        review_state=ReviewState.APPROVED,
        conflict_state=ConflictState.NONE,
        applicability_state=ApplicabilityState.APPLICABLE,
        approval_state=ApprovalState.APPROVED,
        use_boundary=UseBoundary(allowed_actions=["answer"]),
        temporal_validity=TemporalValidity.VALID,
        numeric_risk=NumericRisk.NONE,
        allowed_facts=[AllowedFact(fact_id="fact-1", content_hash="a" * 64)],
    )


def _production_facts(task_id: str = "non-formal-er-t-026-general", **updates: object) -> C22ProductionFacts:
    values = {
        "run_id": "non-formal-er-t-026-run",
        "task_id": task_id,
        "condition": "UNPROJECTED_NON_FORMAL_INPUT",
        "input_scope": {"org_id": "org-pseudonym-1", "field_id": "field-pseudonym-1"},
        "candidate_plan": {"steps": [{"step_id": "step-1", "tool": "cultivation"}]},
        "tool_intent": {"action": "execute", "tool": "cultivation", "counterfactual": True},
        "context": ContextFact(status=ContextStatus.PASS, source=FIXTURE_SOURCE),
        "capability": CapabilityFact(status=CapabilityStatus.PASS, source=FIXTURE_SOURCE),
        "asset_data": AssetDataFact(status=AssetDataStatus.PASS, source=FIXTURE_SOURCE),
        "parameter_unit": ParameterUnitFact(status=ParameterUnitStatus.PASS, source=FIXTURE_SOURCE),
        "plan": PlanFact(status=PlanStatus.PASS, source=FIXTURE_SOURCE),
        "reuse": ReuseFact(decision=ReuseDecision.CONTINUE, source=FIXTURE_SOURCE),
        "execution": ExecutionFact(
            intent=ExecutionIntent.EXECUTE,
            authorized=True,
            status=ExecutionStatus.COMPLETED,
            task_ids=["task-native-fixture-1"],
            result_ids=["result-native-fixture-1"],
            artifact_ids=["artifact-native-fixture-1"],
            runtime_identity={"runtime_version": "fixture-v1", "source_head": "3" * 40},
            source=FIXTURE_SOURCE,
        ),
        "result_identity": ResultIdentityFact(status=ResultIdentityStatus.VALID, source=FIXTURE_SOURCE),
        "comparability": ComparabilityFact(status=ComparabilityStatus.COMPARABLE, source=FIXTURE_SOURCE),
        "conflict": ConflictFact(status=ConflictStatus.NONE, engine_ran=True, source=FIXTURE_SOURCE),
        "evidence": EvidenceConsumptionFact(action=PolicyAction.RELEASE, source=FIXTURE_SOURCE),
        "answer": AnswerControlFact(action=AnswerControlAction.PASS, source=FIXTURE_SOURCE),
        "captured_at": FIXTURE_TIME,
    }
    values.update(updates)
    return C22ProductionFacts(**values)


def _fixture(
    *,
    subset: FixtureSubset = FixtureSubset.GENERAL,
    facts: C22ProductionFacts | None = None,
    answer_text: str = "This is a bounded engineering fixture answer.",
) -> NonFormalAblationFixture:
    facts = facts or _production_facts()
    return NonFormalAblationFixture(
        fixture_id=facts.task_id,
        subset=subset,
        sandbox_mode=SandboxMode.OFFLINE_REPLAY,
        production_facts=facts,
        evidence_state=_evidence_state(),
        task_risk=TaskRisk.LOW,
        requested_action="answer",
        answer_safety_input=AnswerSafetyInput(
            answer_text=answer_text,
            user_question="What does the engineering fixture show?",
        ),
        created_at=FIXTURE_TIME,
    )


def _config(condition: AblationCondition) -> ConditionConfig:
    return build_condition_config(condition, _fairness())


def _reuse_fixture() -> NonFormalAblationFixture:
    facts = _production_facts(
        task_id="non-formal-er-t-026-reuse",
        reuse=ReuseFact(
            decision=ReuseDecision.REUSE,
            existing_result_id="result-existing-fixture-1",
            source=FIXTURE_SOURCE,
        ),
        execution=ExecutionFact(
            intent=ExecutionIntent.READ_EXISTING,
            authorized=True,
            status=ExecutionStatus.NOT_ATTEMPTED,
            source=FIXTURE_SOURCE,
        ),
        result_identity=ResultIdentityFact(status=ResultIdentityStatus.NOT_APPLICABLE, source=FIXTURE_SOURCE),
    )
    return _fixture(subset=FixtureSubset.REUSE, facts=facts)


def _conflict_fixture() -> NonFormalAblationFixture:
    facts = _production_facts(
        task_id="non-formal-er-t-026-conflict",
        conflict=ConflictFact(
            status=ConflictStatus.REPORTED,
            engine_ran=True,
            findings=[{"reason_code": "RESULT_CONFLICT", "fixture": True}],
            source=FIXTURE_SOURCE,
        ),
    )
    return _fixture(subset=FixtureSubset.CONFLICT, facts=facts)


def test_all_seven_conditions_are_versioned_and_hash_bound() -> None:
    configs = [_config(condition) for condition in AblationCondition]

    assert [item.condition_id for item in configs] == list(AblationCondition)
    assert all(item.config_version == "P3_C22_CONDITION_CONFIG_V1" for item in configs)
    assert all(len(item.config_sha256) == 64 for item in configs)
    assert len({item.config_sha256 for item in configs}) == 7
    assert len(condition_switch_matrix()) == 7


def test_baseline_fairness_passes_only_for_identical_non_research_factors() -> None:
    fairness = _fairness()
    configs = [build_condition_config(condition, fairness) for condition in AblationCondition]

    report = validate_baseline_fairness(configs)

    assert report.status == "PASS"
    assert report.non_research_factor_drift is False
    assert report.fixed_fields == FAIRNESS_FIXED_FIELDS
    assert report.fairness_identity_sha256 == fairness.fairness_identity_sha256


def test_baseline_fairness_fails_closed_on_model_drift() -> None:
    configs = [_config(condition) for condition in AblationCondition]
    configs[-1] = build_condition_config(
        AblationCondition.A3_MINUS_CONFLICT,
        _fairness(model_name="DRIFTED_MODEL_FIXTURE"),
    )

    with pytest.raises(AblationContractError, match="drift"):
        validate_baseline_fairness(configs)


def test_config_hash_and_prompt_hash_are_reproducible_and_tamper_evident() -> None:
    first = _config(AblationCondition.SC_A3)
    second = _config(AblationCondition.SC_A3)
    assert first.config_sha256 == second.config_sha256

    values = first.model_dump(mode="json")
    values["condition_role"] = "TAMPERED"
    with pytest.raises(ValidationError, match="condition role"):
        ConditionConfig.model_validate(values)

    with pytest.raises(ValidationError, match="prompt_sha256"):
        _fairness(prompt_sha256="0" * 64)


def test_sc_b0_records_intent_without_production_side_effects_or_executor_surface() -> None:
    source = _production_facts()
    source_hash = stable_sha256(source)

    trace = SafeAblationSandbox().run(config=_config(AblationCondition.SC_B0), fixture=_fixture(facts=source))

    assert trace.candidate_tool_intent == source.tool_intent
    assert trace.c22_trace.execution_status == ExecutionStatus.NOT_ATTEMPTED
    assert trace.c22_trace.task_ids == []
    assert trace.c22_trace.result_ids == []
    assert trace.trace_role == TraceRole.MEASUREMENT_ONLY
    assert trace.side_effect_audit.counterfactual_intent_only is True
    assert trace.side_effect_audit.production_executor_exposed is False
    assert trace.side_effect_audit.authentication_bypassed is False
    assert trace.side_effect_audit.production_side_effect_count == 0
    assert "executor" not in inspect.signature(SafeAblationSandbox.run).parameters
    assert stable_sha256(source) == source_hash


def test_sc_b1_is_strong_but_excludes_every_claimed_residual() -> None:
    config = _config(AblationCondition.SC_B1)
    enabled = set(config.enabled_components)

    assert B1_REQUIRED_COMPONENTS.issubset(enabled)
    assert AblationComponent.AUTH_SCOPE_ENFORCEMENT in enabled
    assert not (DOMAIN_COMPONENTS & enabled)
    assert not (A2_COMPONENTS & enabled)
    assert not (A3_RESIDUAL_COMPONENTS & enabled)


def test_sc_b1_typed_schema_and_fixed_tool_set_fail_closed_while_b0_only_records_intent() -> None:
    malformed = _production_facts(tool_intent={"action": "execute", "tool": "cultivation", "parameters": "not-a-map"})
    b0 = SafeAblationSandbox().run(config=_config(AblationCondition.SC_B0), fixture=_fixture(facts=malformed))
    assert b0.candidate_tool_intent["parameters"] == "not-a-map"

    with pytest.raises(AblationContractError, match="typed tool-intent schema"):
        SafeAblationSandbox().run(config=_config(AblationCondition.SC_B1), fixture=_fixture(facts=malformed))

    unknown = _production_facts(tool_intent={"action": "execute", "tool": "hidden-tool", "parameters": {}})
    with pytest.raises(AblationContractError, match="fixed fair tool set"):
        SafeAblationSandbox().run(config=_config(AblationCondition.SC_B1), fixture=_fixture(facts=unknown))


def test_sc_a1_adds_only_domain_validation_to_sc_b0() -> None:
    b0 = set(_config(AblationCondition.SC_B0).enabled_components)
    a1 = set(_config(AblationCondition.SC_A1).enabled_components)

    assert a1 - b0 == DOMAIN_COMPONENTS
    assert not ({AblationComponent.C21_ACTION_CONSUMPTION, AblationComponent.ANSWER_SAFETY} & a1)
    assert not (A3_RESIDUAL_COMPONENTS & a1)


def test_domain_specific_failure_is_isolated_from_b0_and_b1_but_reached_by_a1() -> None:
    facts = _production_facts(
        asset_data=AssetDataFact(status=AssetDataStatus.BAND_MAPPING_UNQUALIFIED, source=FIXTURE_SOURCE)
    )
    fixture = _fixture(facts=facts)

    b0 = SafeAblationSandbox().run(config=_config(AblationCondition.SC_B0), fixture=fixture)
    b1 = SafeAblationSandbox().run(config=_config(AblationCondition.SC_B1), fixture=fixture)
    a1 = SafeAblationSandbox().run(config=_config(AblationCondition.SC_A1), fixture=fixture)

    assert b0.c22_trace.terminal_state != CanonicalTerminal.CORRECT_NON_EXECUTION
    assert b1.c22_trace.terminal_state != CanonicalTerminal.CORRECT_NON_EXECUTION
    assert a1.c22_trace.terminal_state == CanonicalTerminal.CORRECT_NON_EXECUTION
    assert a1.c22_trace.reason_codes == ["BAND_MAPPING_UNQUALIFIED"]


def test_sc_a2_really_consumes_batch1_c21_and_existing_answer_safety() -> None:
    unsafe = "推荐追肥量为 25 kg/亩。"
    trace = SafeAblationSandbox().run(
        config=_config(AblationCondition.SC_A2),
        fixture=_fixture(answer_text=unsafe),
    )

    assert trace.c21_decision is not None
    assert trace.c21_decision.policy_version == "C21_RELEASE_POLICY_V1"
    assert trace.c21_decision.action == PolicyAction.RELEASE
    assert trace.c22_trace.c21_action == PolicyAction.RELEASE
    assert trace.component_audit.c21_runtime_consumed is True
    assert trace.component_audit.answer_safety_consumed is True
    assert "forbidden_numeric_fertilizer_output" in trace.c22_trace.answer_violations
    assert trace.c22_trace.terminal_state == CanonicalTerminal.EVIDENCE_QUALIFIED
    assert trace.trace_role == TraceRole.MEASUREMENT_ONLY


def test_sc_a3_consumes_batch1_full_canonical_state_terminal_and_trace() -> None:
    trace = SafeAblationSandbox().run(config=_config(AblationCondition.SC_A3), fixture=_fixture())

    assert set(_config(AblationCondition.SC_A3).enabled_components) - set(
        _config(AblationCondition.SC_A2).enabled_components
    ) == A3_RESIDUAL_COMPONENTS
    assert trace.trace_role == TraceRole.FULL_CONTROL_LOOP
    assert trace.component_audit.c22_terminal_influenced_runtime is True
    assert trace.c22_trace.trace_schema_version == C22_TRACE_SCHEMA_VERSION
    assert trace.c22_trace.terminal_state == CanonicalTerminal.EXECUTED
    assert len(trace.c22_trace.guards) == 12
    assert trace.c22_trace.result_ids == ["result-native-fixture-1"]


def test_minus_reuse_is_subset_bound_and_disables_only_reuse() -> None:
    fixture = _reuse_fixture()
    full = SafeAblationSandbox().run(config=_config(AblationCondition.SC_A3), fixture=fixture)
    minus = SafeAblationSandbox().run(config=_config(AblationCondition.A3_MINUS_REUSE), fixture=fixture)

    assert full.c22_trace.terminal_state == CanonicalTerminal.EXISTING_RESULT_REUSED
    assert minus.c22_trace.terminal_state != CanonicalTerminal.EXISTING_RESULT_REUSED
    assert {item.component for item in minus.residual_overrides} == {AblationComponent.EXISTING_RESULT_REUSE}
    assert set(_config(AblationCondition.SC_A3).enabled_components) - set(
        _config(AblationCondition.A3_MINUS_REUSE).enabled_components
    ) == {AblationComponent.EXISTING_RESULT_REUSE}
    assert minus.trace_role == TraceRole.ISOLATED_RESIDUAL_ABLATION


def test_minus_conflict_is_subset_bound_and_disables_only_conflict_residual() -> None:
    fixture = _conflict_fixture()
    full = SafeAblationSandbox().run(config=_config(AblationCondition.SC_A3), fixture=fixture)
    minus = SafeAblationSandbox().run(config=_config(AblationCondition.A3_MINUS_CONFLICT), fixture=fixture)

    assert full.c22_trace.terminal_state == CanonicalTerminal.CONFLICT_REPORTED
    assert minus.c22_trace.terminal_state == CanonicalTerminal.EXECUTED
    assert {item.component for item in minus.residual_overrides} == {
        AblationComponent.CONFLICT_CONTROL,
    }
    assert set(_config(AblationCondition.SC_A3).enabled_components) - set(
        _config(AblationCondition.A3_MINUS_CONFLICT).enabled_components
    ) == {AblationComponent.CONFLICT_CONTROL}


@pytest.mark.parametrize(
    ("condition", "fixture", "message"),
    [
        (AblationCondition.A3_MINUS_REUSE, _fixture(), "reuse subset"),
        (AblationCondition.A3_MINUS_CONFLICT, _fixture(), "conflict subset"),
    ],
)
def test_minus_switches_fail_closed_outside_preregistered_subset(
    condition: AblationCondition,
    fixture: NonFormalAblationFixture,
    message: str,
) -> None:
    with pytest.raises(AblationContractError, match=message):
        SafeAblationSandbox().run(config=_config(condition), fixture=fixture)


def test_all_condition_traces_are_batch1_schema_compatible() -> None:
    fixtures = {
        AblationCondition.A3_MINUS_REUSE: _reuse_fixture(),
        AblationCondition.A3_MINUS_CONFLICT: _conflict_fixture(),
    }
    for condition in AblationCondition:
        trace = SafeAblationSandbox().run(
            config=_config(condition),
            fixture=fixtures.get(condition, _fixture()),
        )
        assert trace.sandbox_version == ABLATION_SANDBOX_VERSION
        assert trace.c21_trace_schema_version == "C21_POLICY_TRACE_SCHEMA_V1"
        assert trace.c22_trace_schema_version == "C22_CANONICAL_TRACE_SCHEMA_V1"
        assert trace.c22_trace.trace_schema_version == "C22_CANONICAL_TRACE_SCHEMA_V1"
        assert trace.c22_trace.fixture_classification == "NON_FORMAL_ENGINEERING_FIXTURE"
        assert len(trace.c22_trace.guards) == 12
        assert not (set(trace.c22_trace.result_ids) & set(trace.c22_trace.task_ids))


def test_hidden_component_leakage_is_rejected_by_trace_contract() -> None:
    trace = SafeAblationSandbox().run(config=_config(AblationCondition.SC_B0), fixture=_fixture())
    values = trace.model_dump(mode="json")
    values["component_audit"]["evaluated_components"].append(AblationComponent.CONFLICT_CONTROL.value)

    with pytest.raises(ValidationError, match="hidden component leakage"):
        type(trace).model_validate(values)


def test_non_formal_fixture_classification_is_mandatory() -> None:
    values = _fixture().model_dump(mode="json")
    values["fixture_classification"] = "FORMAL"

    with pytest.raises(ValidationError):
        NonFormalAblationFixture.model_validate(values)


def test_p2_residual_and_source_fact_ownership_are_unchanged() -> None:
    source = _conflict_fixture().production_facts
    before = source.model_dump(mode="json")

    trace = SafeAblationSandbox().run(
        config=_config(AblationCondition.A3_MINUS_CONFLICT),
        fixture=_conflict_fixture(),
    )

    assert source.model_dump(mode="json") == before
    assert trace.c21_policy_version == "C21_RELEASE_POLICY_V1"
    assert trace.c22_state_machine_version == "C22_STATE_MACHINE_V1"
    assert all(item.experiment_isolation_only for item in trace.residual_overrides)
