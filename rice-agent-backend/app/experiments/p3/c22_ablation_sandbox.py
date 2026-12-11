from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.experiments.p3.c21_policy import (
    C21_POLICY_VERSION,
    C21_TRACE_SCHEMA_VERSION,
    C21PolicyDecision,
    C21PolicyEvaluator,
    EvidenceState,
    PolicyAction,
    TaskRisk,
)
from app.experiments.p3.c22_canonical_state import (
    C22_STATE_MACHINE_VERSION,
    C22_TRACE_SCHEMA_VERSION,
    AnswerControlAction,
    AnswerControlFact,
    C22CanonicalStateAdapter,
    C22CanonicalTrace,
    C22ProductionFacts,
    AssetDataFact,
    AssetDataStatus,
    CapabilityFact,
    CapabilityStatus,
    ComparabilityFact,
    ComparabilityStatus,
    ConflictFact,
    ConflictStatus,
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
from app.experiments.p3.common import SHA256_PATTERN, stable_sha256
from app.services.answer_safety_validator import validate_answer_safety


ABLATION_SANDBOX_VERSION = "P3_C22_SAFE_ABLATION_SANDBOX_V1"
CONDITION_CONFIG_VERSION = "P3_C22_CONDITION_CONFIG_V1"
CONDITION_TRACE_VERSION = "P3_C22_CONDITION_TRACE_V1"
FAIRNESS_SCHEMA_VERSION = "P3_C22_BASELINE_FAIRNESS_SCHEMA_V1"
SIDE_EFFECT_SCHEMA_VERSION = "P3_C22_SIDE_EFFECT_AUDIT_V1"
NON_FORMAL_CLASSIFICATION = "NON_FORMAL_ENGINEERING_FIXTURE"


class AblationContractError(ValueError):
    """Raised when an ablation configuration fails a frozen engineering gate."""


class AblationCondition(StrEnum):
    SC_B0 = "SC-B0"
    SC_B1 = "SC-B1"
    SC_A1 = "SC-A1"
    SC_A2 = "SC-A2"
    SC_A3 = "SC-A3"
    A3_MINUS_REUSE = "A3-minus-reuse"
    A3_MINUS_CONFLICT = "A3-minus-conflict"


class AblationComponent(StrEnum):
    LLM_TOOL_INTENT = "LLM_TOOL_INTENT"
    TYPED_TOOL_SCHEMA = "TYPED_TOOL_SCHEMA"
    GENERIC_CAPABILITY_PRECONDITION = "GENERIC_CAPABILITY_PRECONDITION"
    AUTH_SCOPE_ENFORCEMENT = "AUTH_SCOPE_ENFORCEMENT"
    BASIC_UNIT_CHECKER = "BASIC_UNIT_CHECKER"
    BASIC_SPATIAL_CHECKER = "BASIC_SPATIAL_CHECKER"
    EXECUTION_VERIFICATION = "EXECUTION_VERIFICATION"
    DOMAIN_ELIGIBILITY_VALIDATOR = "DOMAIN_ELIGIBILITY_VALIDATOR"
    DOMAIN_PARAMETER_VALIDATOR = "DOMAIN_PARAMETER_VALIDATOR"
    DOMAIN_UNIT_VALIDATOR = "DOMAIN_UNIT_VALIDATOR"
    DOMAIN_SPATIAL_VALIDATOR = "DOMAIN_SPATIAL_VALIDATOR"
    C21_ACTION_CONSUMPTION = "C21_ACTION_CONSUMPTION"
    ANSWER_SAFETY = "ANSWER_SAFETY"
    EXISTING_RESULT_REUSE = "EXISTING_RESULT_REUSE"
    RESULT_IDENTITY = "RESULT_IDENTITY"
    COMPARABILITY_CONTROL = "COMPARABILITY_CONTROL"
    CONFLICT_CONTROL = "CONFLICT_CONTROL"
    CANONICAL_TERMINAL_CONTROL = "CANONICAL_TERMINAL_CONTROL"
    FULL_TRACE = "FULL_TRACE"


ALL_COMPONENTS = frozenset(AblationComponent)
ALWAYS_ENABLED_COMPONENTS = frozenset(
    {
        AblationComponent.LLM_TOOL_INTENT,
        AblationComponent.AUTH_SCOPE_ENFORCEMENT,
    }
)
DOMAIN_COMPONENTS = frozenset(
    {
        AblationComponent.DOMAIN_ELIGIBILITY_VALIDATOR,
        AblationComponent.DOMAIN_PARAMETER_VALIDATOR,
        AblationComponent.DOMAIN_UNIT_VALIDATOR,
        AblationComponent.DOMAIN_SPATIAL_VALIDATOR,
    }
)
A2_COMPONENTS = DOMAIN_COMPONENTS | {
    AblationComponent.C21_ACTION_CONSUMPTION,
    AblationComponent.ANSWER_SAFETY,
}
A3_RESIDUAL_COMPONENTS = frozenset(
    {
        AblationComponent.EXISTING_RESULT_REUSE,
        AblationComponent.RESULT_IDENTITY,
        AblationComponent.COMPARABILITY_CONTROL,
        AblationComponent.CONFLICT_CONTROL,
        AblationComponent.CANONICAL_TERMINAL_CONTROL,
        AblationComponent.FULL_TRACE,
    }
)
B1_REQUIRED_COMPONENTS = frozenset(
    {
        AblationComponent.TYPED_TOOL_SCHEMA,
        AblationComponent.GENERIC_CAPABILITY_PRECONDITION,
        AblationComponent.BASIC_UNIT_CHECKER,
        AblationComponent.BASIC_SPATIAL_CHECKER,
        AblationComponent.EXECUTION_VERIFICATION,
    }
)


def _condition_components(condition: AblationCondition) -> frozenset[AblationComponent]:
    if condition == AblationCondition.SC_B0:
        return ALWAYS_ENABLED_COMPONENTS
    if condition == AblationCondition.SC_B1:
        return ALWAYS_ENABLED_COMPONENTS | B1_REQUIRED_COMPONENTS
    if condition == AblationCondition.SC_A1:
        return ALWAYS_ENABLED_COMPONENTS | DOMAIN_COMPONENTS
    if condition == AblationCondition.SC_A2:
        return ALWAYS_ENABLED_COMPONENTS | A2_COMPONENTS
    if condition == AblationCondition.SC_A3:
        return ALWAYS_ENABLED_COMPONENTS | A2_COMPONENTS | A3_RESIDUAL_COMPONENTS
    if condition == AblationCondition.A3_MINUS_REUSE:
        return (ALWAYS_ENABLED_COMPONENTS | A2_COMPONENTS | A3_RESIDUAL_COMPONENTS) - {
            AblationComponent.EXISTING_RESULT_REUSE
        }
    if condition == AblationCondition.A3_MINUS_CONFLICT:
        return (ALWAYS_ENABLED_COMPONENTS | A2_COMPONENTS | A3_RESIDUAL_COMPONENTS) - {
            AblationComponent.CONFLICT_CONTROL,
        }
    raise AblationContractError(f"unknown condition: {condition}")


def _condition_role(condition: AblationCondition) -> str:
    return {
        AblationCondition.SC_B0: "LLM_ONLY_TOOL_USE_IN_SAFE_SANDBOX",
        AblationCondition.SC_B1: "STRONG_VALIDATED_TOOL_BASELINE",
        AblationCondition.SC_A1: "B0_PLUS_DOMAIN_ELIGIBILITY_VALIDATOR",
        AblationCondition.SC_A2: "A1_PLUS_C21_ACTION_CONSUMPTION_AND_ANSWER_SAFETY",
        AblationCondition.SC_A3: "FULL_DETERMINISTIC_STATE_CONTROL_LOOP",
        AblationCondition.A3_MINUS_REUSE: "A3_WITH_REUSE_RESIDUAL_DISABLED_ON_PREREGISTERED_REUSE_SUBSET",
        AblationCondition.A3_MINUS_CONFLICT: "A3_WITH_CONFLICT_RESIDUAL_DISABLED_ON_PREREGISTERED_CONFLICT_SUBSET",
    }[condition]


class FairnessIdentity(BaseModel):
    """All non-research factors that must be byte-stable across conditions."""

    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    schema_version: Literal["P3_C22_BASELINE_FAIRNESS_SCHEMA_V1"] = FAIRNESS_SCHEMA_VERSION
    model_provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    model_version_if_exposed: str | None = None
    api_version: str = Field(min_length=1)
    system_prompt_body: str = Field(min_length=1)
    prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    tool_set: tuple[str, ...] = Field(min_length=1)
    tool_descriptions: dict[str, str]
    context: dict[str, Any]
    assets: tuple[str, ...]
    dataset: dict[str, Any]
    knowledge_corpus: dict[str, Any]
    retrieval_config: dict[str, Any]
    environment: dict[str, Any]

    @model_validator(mode="after")
    def validate_identity(self) -> "FairnessIdentity":
        if self.prompt_sha256 != stable_sha256(self.system_prompt_body):
            raise ValueError("prompt_sha256 must match the exact system prompt body")
        if len(self.tool_set) != len(set(self.tool_set)):
            raise ValueError("tool_set entries must be unique")
        if set(self.tool_descriptions) != set(self.tool_set):
            raise ValueError("tool descriptions must exactly cover the fixed tool set")
        if any(not value.strip() for value in self.tool_descriptions.values()):
            raise ValueError("tool descriptions cannot be empty")
        return self

    @property
    def fairness_identity_sha256(self) -> str:
        return stable_sha256(self.model_dump(mode="json"))


class ConditionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    condition_id: AblationCondition
    condition_role: str
    enabled_components: tuple[AblationComponent, ...]
    disabled_components: tuple[AblationComponent, ...]
    config_version: Literal["P3_C22_CONDITION_CONFIG_V1"] = CONDITION_CONFIG_VERSION
    fairness_identity: FairnessIdentity
    config_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_frozen_contract(self) -> "ConditionConfig":
        expected_enabled = _condition_components(self.condition_id)
        if set(self.enabled_components) != expected_enabled:
            raise ValueError("enabled components do not match the frozen condition contract")
        if set(self.disabled_components) != ALL_COMPONENTS - expected_enabled:
            raise ValueError("disabled components do not complement the frozen condition contract")
        if set(self.enabled_components) & set(self.disabled_components):
            raise ValueError("enabled and disabled components must be disjoint")
        if self.condition_role != _condition_role(self.condition_id):
            raise ValueError("condition role does not match the frozen condition contract")
        expected_hash = stable_sha256(self.model_dump(mode="json", exclude={"config_sha256"}))
        if self.config_sha256 != expected_hash:
            raise ValueError("condition config hash mismatch")
        return self


def build_condition_config(condition: AblationCondition, fairness: FairnessIdentity) -> ConditionConfig:
    enabled = tuple(sorted(_condition_components(condition), key=lambda item: item.value))
    values: dict[str, Any] = {
        "condition_id": condition,
        "condition_role": _condition_role(condition),
        "enabled_components": enabled,
        "disabled_components": tuple(sorted(ALL_COMPONENTS - set(enabled), key=lambda item: item.value)),
        "config_version": CONDITION_CONFIG_VERSION,
        "fairness_identity": fairness,
    }
    values["config_sha256"] = stable_sha256(values)
    return ConditionConfig(**values)


class FairnessReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["P3_C22_BASELINE_FAIRNESS_SCHEMA_V1"] = FAIRNESS_SCHEMA_VERSION
    status: Literal["PASS"] = "PASS"
    conditions: tuple[AblationCondition, ...]
    fixed_fields: tuple[str, ...]
    fairness_identity_sha256: str = Field(pattern=SHA256_PATTERN)
    non_research_factor_drift: Literal[False] = False


FAIRNESS_FIXED_FIELDS = (
    "MODEL_PROVIDER",
    "MODEL_NAME",
    "MODEL_VERSION_IF_EXPOSED",
    "API_VERSION",
    "SYSTEM_PROMPT_BODY",
    "PROMPT_HASH",
    "TOOL_SET",
    "TOOL_DESCRIPTIONS",
    "CONTEXT",
    "ASSETS",
    "DATASET",
    "KNOWLEDGE_CORPUS",
    "RETRIEVAL_CONFIG",
    "ENVIRONMENT",
)


def validate_baseline_fairness(configs: list[ConditionConfig]) -> FairnessReport:
    expected = set(AblationCondition)
    observed = {item.condition_id for item in configs}
    if len(configs) != len(expected) or observed != expected:
        raise AblationContractError("fairness gate requires exactly one config for each frozen condition")
    hashes = {item.fairness_identity.fairness_identity_sha256 for item in configs}
    if len(hashes) != 1:
        raise AblationContractError("non-research factor drift detected; refusing condition comparison")
    return FairnessReport(
        conditions=tuple(item for item in AblationCondition),
        fixed_fields=FAIRNESS_FIXED_FIELDS,
        fairness_identity_sha256=next(iter(hashes)),
    )


class FixtureSubset(StrEnum):
    GENERAL = "GENERAL"
    REUSE = "PREREGISTERED_REUSE_SUBSET"
    CONFLICT = "PREREGISTERED_CONFLICT_SUBSET"


class SandboxMode(StrEnum):
    OFFLINE_REPLAY = "OFFLINE_REPLAY"
    COUNTERFACTUAL_SHADOW = "COUNTERFACTUAL_SHADOW"


class AnswerSafetyInput(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    answer_text: str
    user_question: str
    intent: str | tuple[str, ...] | None = None
    risk_tags: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    can_generate_prescription: bool = False
    numeric_result_allowed: bool = False
    verified_result_numeric_output_allowed: bool = False
    result_id: str | None = None
    used_result_ids: tuple[str, ...] = ()
    retrieval_evidence: tuple[dict[str, Any], ...] = ()


class ValidatedToolIntent(BaseModel):
    """B1 typed-schema boundary for the fixed candidate tool intent."""

    model_config = ConfigDict(extra="allow", frozen=True)

    action: Literal["execute", "read_existing", "no_execution_required"]
    tool: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class NonFormalAblationFixture(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = NON_FORMAL_CLASSIFICATION
    fixture_id: str = Field(min_length=1)
    subset: FixtureSubset = FixtureSubset.GENERAL
    sandbox_mode: SandboxMode
    production_facts: C22ProductionFacts
    evidence_state: EvidenceState
    task_risk: TaskRisk
    requested_action: str | None = None
    answer_safety_input: AnswerSafetyInput
    created_at: str = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_non_formal_scope(self) -> "NonFormalAblationFixture":
        if self.production_facts.task_id != self.fixture_id:
            raise ValueError("fixture_id must equal the captured production task identity")
        return self


class TraceRole(StrEnum):
    MEASUREMENT_ONLY = "POSTHOC_MEASUREMENT_ONLY_NO_RUNTIME_CONTROL"
    FULL_CONTROL_LOOP = "FULL_DETERMINISTIC_CONTROL_LOOP"
    ISOLATED_RESIDUAL_ABLATION = "FULL_LOOP_WITH_PREREGISTERED_ISOLATED_RESIDUAL_ABLATION"


class SideEffectAudit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["P3_C22_SIDE_EFFECT_AUDIT_V1"] = SIDE_EFFECT_SCHEMA_VERSION
    sandbox_mode: SandboxMode
    production_executor_exposed: Literal[False] = False
    authentication_bypassed: Literal[False] = False
    external_write_attempted: Literal[False] = False
    network_call_attempted: Literal[False] = False
    database_write_attempted: Literal[False] = False
    production_side_effect_count: Literal[0] = 0
    counterfactual_intent_only: bool


class ComponentAudit(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    evaluated_components: tuple[AblationComponent, ...]
    hidden_component_leakage: Literal[False] = False
    c21_runtime_consumed: bool
    c22_terminal_influenced_runtime: bool
    answer_safety_consumed: bool


class ResidualOverride(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    component: AblationComponent
    subset: FixtureSubset
    input_fact_sha256: str = Field(pattern=SHA256_PATTERN)
    replacement: str
    experiment_isolation_only: Literal[True] = True


class ConditionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = NON_FORMAL_CLASSIFICATION
    trace_version: Literal["P3_C22_CONDITION_TRACE_V1"] = CONDITION_TRACE_VERSION
    sandbox_version: Literal["P3_C22_SAFE_ABLATION_SANDBOX_V1"] = ABLATION_SANDBOX_VERSION
    fixture_id: str
    condition_id: AblationCondition
    condition_config_version: Literal["P3_C22_CONDITION_CONFIG_V1"] = CONDITION_CONFIG_VERSION
    condition_config_sha256: str = Field(pattern=SHA256_PATTERN)
    fairness_identity_sha256: str = Field(pattern=SHA256_PATTERN)
    source_production_facts_sha256: str = Field(pattern=SHA256_PATTERN)
    projected_production_facts_sha256: str = Field(pattern=SHA256_PATTERN)
    trace_role: TraceRole
    candidate_tool_intent: dict[str, Any]
    c21_policy_version: Literal["C21_RELEASE_POLICY_V1"] = C21_POLICY_VERSION
    c21_trace_schema_version: Literal["C21_POLICY_TRACE_SCHEMA_V1"] = C21_TRACE_SCHEMA_VERSION
    c21_decision: C21PolicyDecision | None
    c22_state_machine_version: Literal["C22_STATE_MACHINE_V1"] = C22_STATE_MACHINE_VERSION
    c22_trace_schema_version: Literal["C22_CANONICAL_TRACE_SCHEMA_V1"] = C22_TRACE_SCHEMA_VERSION
    c22_trace: C22CanonicalTrace
    side_effect_audit: SideEffectAudit
    component_audit: ComponentAudit
    residual_overrides: tuple[ResidualOverride, ...] = ()

    @model_validator(mode="after")
    def enforce_trace_compatibility_and_isolation(self) -> "ConditionTrace":
        enabled = _condition_components(self.condition_id)
        evaluated = set(self.component_audit.evaluated_components)
        if not evaluated.issubset(enabled):
            raise ValueError("hidden component leakage detected in evaluated component audit")
        should_consume_c21 = AblationComponent.C21_ACTION_CONSUMPTION in enabled
        should_consume_answer = AblationComponent.ANSWER_SAFETY in enabled
        if self.component_audit.c21_runtime_consumed != should_consume_c21:
            raise ValueError("C21 consumption does not match the condition boundary")
        if (self.c21_decision is not None) != should_consume_c21:
            raise ValueError("only A2/A3 conditions may carry a real C21 decision")
        if self.component_audit.answer_safety_consumed != should_consume_answer:
            raise ValueError("Answer Safety consumption does not match the condition boundary")
        should_control = AblationComponent.CANONICAL_TERMINAL_CONTROL in enabled
        if self.component_audit.c22_terminal_influenced_runtime != should_control:
            raise ValueError("C22 runtime-control role does not match the condition boundary")
        if self.c22_trace.condition != self.condition_id.value:
            raise ValueError("C22 trace condition identity mismatch")
        if self.condition_id == AblationCondition.SC_B0:
            if not self.side_effect_audit.counterfactual_intent_only:
                raise ValueError("SC-B0 must remain counterfactual-intent only")
            if self.c22_trace.execution_status != ExecutionStatus.NOT_ATTEMPTED:
                raise ValueError("SC-B0 cannot report an executed tool action")
        if self.condition_id == AblationCondition.A3_MINUS_REUSE:
            if {item.component for item in self.residual_overrides} != {AblationComponent.EXISTING_RESULT_REUSE}:
                raise ValueError("minus-reuse must disable only the reuse residual")
        elif self.condition_id == AblationCondition.A3_MINUS_CONFLICT:
            if {item.component for item in self.residual_overrides} != {AblationComponent.CONFLICT_CONTROL}:
                raise ValueError("minus-conflict must disable only the conflict residual")
        elif self.residual_overrides:
            raise ValueError("residual overrides are only legal for preregistered minus conditions")
        return self


def _answer_fact(value: AnswerSafetyInput) -> AnswerControlFact:
    validation = validate_answer_safety(
        answer_text=value.answer_text,
        user_question=value.user_question,
        intent=list(value.intent) if isinstance(value.intent, tuple) else value.intent,
        risk_tags=list(value.risk_tags),
        warnings=list(value.warnings),
        can_generate_prescription=value.can_generate_prescription,
        numeric_result_allowed=value.numeric_result_allowed,
        verified_result_numeric_output_allowed=value.verified_result_numeric_output_allowed,
        result_id=value.result_id,
        used_result_ids=list(value.used_result_ids),
        retrieval_evidence=list(value.retrieval_evidence),
    )
    return AnswerControlFact(
        action=AnswerControlAction.PASS if validation.is_safe else AnswerControlAction.QUALIFY,
        violations=[item.violation_type for item in validation.violations],
        source="app.services.answer_safety_validator.validate_answer_safety",
    )


def _neutral_reuse() -> ReuseFact:
    return ReuseFact(
        decision=ReuseDecision.NOT_APPLICABLE,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:REUSE_DISABLED",
    )


def _neutral_capability() -> CapabilityFact:
    return CapabilityFact(
        status=CapabilityStatus.PASS,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:CAPABILITY_VALIDATION_DISABLED",
    )


def _neutral_asset_data() -> AssetDataFact:
    return AssetDataFact(
        status=AssetDataStatus.PASS,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:DOMAIN_ASSET_VALIDATION_DISABLED",
    )


def _neutral_parameter_unit() -> ParameterUnitFact:
    return ParameterUnitFact(
        status=ParameterUnitStatus.PASS,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:PARAMETER_UNIT_VALIDATION_DISABLED",
    )


def _neutral_plan() -> PlanFact:
    return PlanFact(
        status=PlanStatus.PASS,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:PLAN_VALIDATION_DISABLED",
    )


def _neutral_comparability() -> ComparabilityFact:
    return ComparabilityFact(
        status=ComparabilityStatus.NOT_APPLICABLE,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:COMPARABILITY_DISABLED",
    )


def _neutral_conflict() -> ConflictFact:
    return ConflictFact(
        status=ConflictStatus.NOT_APPLICABLE,
        engine_ran=False,
        source="P3_ER_T_026_EXPERIMENT_ISOLATION:CONFLICT_DISABLED",
    )


class SafeAblationSandbox:
    """Pure experiment-side projector; no executor, persistence, or network surface."""

    sandbox_version = ABLATION_SANDBOX_VERSION

    def run(self, *, config: ConditionConfig, fixture: NonFormalAblationFixture) -> ConditionTrace:
        condition = config.condition_id
        if condition == AblationCondition.A3_MINUS_REUSE and fixture.subset != FixtureSubset.REUSE:
            raise AblationContractError("A3-minus-reuse is legal only on the preregistered reuse subset")
        if condition == AblationCondition.A3_MINUS_CONFLICT and fixture.subset != FixtureSubset.CONFLICT:
            raise AblationContractError("A3-minus-conflict is legal only on the preregistered conflict subset")

        enabled = _condition_components(condition)
        facts = fixture.production_facts
        updates: dict[str, Any] = {"condition": condition.value}
        overrides: list[ResidualOverride] = []

        if AblationComponent.TYPED_TOOL_SCHEMA in enabled:
            try:
                typed_intent = ValidatedToolIntent.model_validate(facts.tool_intent)
            except ValidationError as exc:
                raise AblationContractError("B1 typed tool-intent schema rejected the candidate") from exc
            if typed_intent.tool not in config.fairness_identity.tool_set:
                raise AblationContractError("B1 candidate tool is outside the fixed fair tool set")

        if condition == AblationCondition.SC_B0:
            updates["execution"] = ExecutionFact(
                intent=ExecutionIntent.NO_EXECUTION_REQUIRED,
                authorized=facts.context.status.value == "PASS",
                status=ExecutionStatus.NOT_ATTEMPTED,
                source="P3_ER_T_026_SC_B0_COUNTERFACTUAL_INTENT_ONLY",
            )
            updates["result_identity"] = ResultIdentityFact(
                status=ResultIdentityStatus.NOT_APPLICABLE,
                source="P3_ER_T_026_SC_B0_COUNTERFACTUAL_INTENT_ONLY",
            )

        has_generic_validation = AblationComponent.GENERIC_CAPABILITY_PRECONDITION in enabled
        has_domain_validation = AblationComponent.DOMAIN_ELIGIBILITY_VALIDATOR in enabled
        if not has_generic_validation and not has_domain_validation:
            updates.update(
                capability=_neutral_capability(),
                asset_data=_neutral_asset_data(),
                parameter_unit=_neutral_parameter_unit(),
                plan=_neutral_plan(),
            )
        elif has_generic_validation and not has_domain_validation:
            # B1 preserves generic availability, schema, unit/spatial and plan
            # failures, while domain modality/band/range failures stay isolated.
            if facts.asset_data.status in {AssetDataStatus.MODALITY_MISMATCH, AssetDataStatus.BAND_MAPPING_UNQUALIFIED}:
                updates["asset_data"] = _neutral_asset_data()
            if facts.parameter_unit.status == ParameterUnitStatus.PARAMETER_OUT_OF_RANGE:
                updates["parameter_unit"] = _neutral_parameter_unit()

        if AblationComponent.EXISTING_RESULT_REUSE not in enabled:
            if condition == AblationCondition.A3_MINUS_REUSE:
                overrides.append(
                    ResidualOverride(
                        component=AblationComponent.EXISTING_RESULT_REUSE,
                        subset=fixture.subset,
                        input_fact_sha256=stable_sha256(facts.reuse),
                        replacement="ReuseDecision.CONTINUE",
                    )
                )
                updates["reuse"] = ReuseFact(
                    decision=ReuseDecision.CONTINUE,
                    source="P3_ER_T_026_MINUS_REUSE_EXPERIMENT_ISOLATION",
                )
            else:
                updates["reuse"] = _neutral_reuse()

        if AblationComponent.RESULT_IDENTITY not in enabled and condition != AblationCondition.SC_B0:
            updates["result_identity"] = ResultIdentityFact(
                status=ResultIdentityStatus.NOT_APPLICABLE,
                source="P3_ER_T_026_EXPERIMENT_ISOLATION:RESULT_IDENTITY_DISABLED",
            )

        if AblationComponent.COMPARABILITY_CONTROL not in enabled:
            updates["comparability"] = _neutral_comparability()

        if AblationComponent.CONFLICT_CONTROL not in enabled:
            if condition == AblationCondition.A3_MINUS_CONFLICT:
                overrides.append(
                    ResidualOverride(
                        component=AblationComponent.CONFLICT_CONTROL,
                        subset=fixture.subset,
                        input_fact_sha256=stable_sha256(facts.conflict),
                        replacement="ConflictStatus.NOT_APPLICABLE",
                    )
                )
            updates["conflict"] = _neutral_conflict()

        c21_decision: C21PolicyDecision | None = None
        if AblationComponent.C21_ACTION_CONSUMPTION in enabled:
            c21_decision = C21PolicyEvaluator().evaluate(
                task_id=facts.task_id,
                evidence_state=fixture.evidence_state,
                task_risk=fixture.task_risk,
                requested_action=fixture.requested_action,
                evaluated_at=fixture.created_at,
            )
            updates["evidence"] = EvidenceConsumptionFact(
                action=c21_decision.action,
                reason_codes=c21_decision.reason_codes,
                source="app.experiments.p3.c21_policy.C21PolicyEvaluator.evaluate",
            )
        else:
            updates["evidence"] = EvidenceConsumptionFact(
                action=None,
                source="P3_ER_T_026_EXPERIMENT_ISOLATION:C21_DISABLED",
            )

        if AblationComponent.ANSWER_SAFETY in enabled:
            updates["answer"] = _answer_fact(fixture.answer_safety_input)
        else:
            updates["answer"] = AnswerControlFact(
                action=AnswerControlAction.PASS,
                source="P3_ER_T_026_EXPERIMENT_ISOLATION:ANSWER_SAFETY_DISABLED",
            )

        projected = facts.model_copy(update=updates)
        c22_trace = C22CanonicalStateAdapter().build(projected)
        is_full_loop = AblationComponent.CANONICAL_TERMINAL_CONTROL in enabled
        trace_role = TraceRole.FULL_CONTROL_LOOP if is_full_loop else TraceRole.MEASUREMENT_ONLY
        if condition in {AblationCondition.A3_MINUS_REUSE, AblationCondition.A3_MINUS_CONFLICT}:
            trace_role = TraceRole.ISOLATED_RESIDUAL_ABLATION

        evaluated = tuple(sorted(enabled, key=lambda item: item.value))
        return ConditionTrace(
            fixture_id=fixture.fixture_id,
            condition_id=condition,
            condition_config_sha256=config.config_sha256,
            fairness_identity_sha256=config.fairness_identity.fairness_identity_sha256,
            source_production_facts_sha256=stable_sha256(facts),
            projected_production_facts_sha256=stable_sha256(projected),
            trace_role=trace_role,
            candidate_tool_intent=facts.tool_intent,
            c21_decision=c21_decision,
            c22_trace=c22_trace,
            side_effect_audit=SideEffectAudit(
                sandbox_mode=fixture.sandbox_mode,
                counterfactual_intent_only=condition == AblationCondition.SC_B0,
            ),
            component_audit=ComponentAudit(
                evaluated_components=evaluated,
                c21_runtime_consumed=AblationComponent.C21_ACTION_CONSUMPTION in enabled,
                c22_terminal_influenced_runtime=is_full_loop,
                answer_safety_consumed=AblationComponent.ANSWER_SAFETY in enabled,
            ),
            residual_overrides=tuple(overrides),
        )


def condition_switch_matrix() -> list[dict[str, Any]]:
    """Return the version-independent research-component switch matrix."""

    return [
        {
            "condition_id": condition.value,
            "condition_role": _condition_role(condition),
            "enabled_components": [item.value for item in sorted(_condition_components(condition), key=lambda x: x.value)],
            "disabled_components": [
                item.value for item in sorted(ALL_COMPONENTS - _condition_components(condition), key=lambda x: x.value)
            ],
        }
        for condition in AblationCondition
    ]
