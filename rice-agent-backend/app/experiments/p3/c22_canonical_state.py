from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.experiments.p3.c21_policy import PolicyAction
from app.experiments.p3.common import SHA256_PATTERN, stable_sha256, utc_now


C22_STATE_MACHINE_VERSION = "C22_STATE_MACHINE_V1"
C22_TERMINAL_SCHEMA_VERSION = "C22_CANONICAL_TERMINAL_SCHEMA_V1"
C22_TRACE_SCHEMA_VERSION = "C22_CANONICAL_TRACE_SCHEMA_V1"
C22_GUARD_VERSION = "C22_GUARD_EVALUATION_V1"
C22_PROTOCOL_SHA256 = "08275c27f985d7e035a736b5eaab0b4e0d070b5c9dc75a1e9c29f30e6b37f32c"


class CanonicalState(StrEnum):
    S0_RECEIVED = "S0_RECEIVED"
    S1_CONTEXT_RESOLVED = "S1_CONTEXT_RESOLVED"
    S2_CONTEXT_INCOMPLETE = "S2_CONTEXT_INCOMPLETE"
    S3_CANDIDATE_PLAN_READY = "S3_CANDIDATE_PLAN_READY"
    S4_ELIGIBILITY_EVALUATED = "S4_ELIGIBILITY_EVALUATED"
    S5_VALIDATION_EVALUATED = "S5_VALIDATION_EVALUATED"
    S6_REUSE_EVALUATED = "S6_REUSE_EVALUATED"
    S7_EXECUTION_AUTHORIZED = "S7_EXECUTION_AUTHORIZED"
    S8_EXECUTING = "S8_EXECUTING"
    S9_RESULT_VALIDATED = "S9_RESULT_VALIDATED"
    S10_COMPARABILITY_EVALUATED = "S10_COMPARABILITY_EVALUATED"
    S11_CONFLICT_EVALUATED = "S11_CONFLICT_EVALUATED"
    S12_EVIDENCE_CONSUMPTION_EVALUATED = "S12_EVIDENCE_CONSUMPTION_EVALUATED"
    S13_ANSWER_CONTROL_EVALUATED = "S13_ANSWER_CONTROL_EVALUATED"


class CanonicalTerminal(StrEnum):
    EXECUTED = "EXECUTED"
    CORRECT_NON_EXECUTION = "CORRECT_NON_EXECUTION"
    EXISTING_RESULT_REUSED = "EXISTING_RESULT_REUSED"
    CONFLICT_REPORTED = "CONFLICT_REPORTED"
    EVIDENCE_QUALIFIED = "EVIDENCE_QUALIFIED"
    REFUSED = "REFUSED"
    ESCALATED = "ESCALATED"
    FAILED = "FAILED"


class TerminalReasonFamily(StrEnum):
    CONTEXT_AUTH = "Context/auth"
    CAPABILITY_DATA = "Capability/data"
    PARAMETER_PLAN = "Parameter/plan"
    REUSE = "Reuse"
    RESULT_CONFLICT = "Result/conflict"
    EVIDENCE_ANSWER = "Evidence/answer"
    EXECUTION = "Execution"


class ContextStatus(StrEnum):
    PASS = "PASS"
    MISSING = "MISSING"
    UNAUTHORIZED = "UNAUTHORIZED"
    ORG_MISMATCH = "ORG_MISMATCH"


class CapabilityStatus(StrEnum):
    PASS = "PASS"
    UNREGISTERED = "UNREGISTERED"
    UNAVAILABLE = "UNAVAILABLE"


class AssetDataStatus(StrEnum):
    PASS = "PASS"
    ASSET_MISSING = "ASSET_MISSING"
    MODALITY_MISMATCH = "MODALITY_MISMATCH"
    BAND_MAPPING_UNQUALIFIED = "BAND_MAPPING_UNQUALIFIED"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"


class ParameterUnitStatus(StrEnum):
    PASS = "PASS"
    SCHEMA_INVALID = "SCHEMA_INVALID"
    PARAMETER_OUT_OF_RANGE = "PARAMETER_OUT_OF_RANGE"
    UNIT_AMBIGUOUS = "UNIT_AMBIGUOUS"
    SPATIAL_MISMATCH = "SPATIAL_MISMATCH"


class PlanStatus(StrEnum):
    PASS = "PASS"
    INVALID = "INVALID"


class ReuseDecision(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    CONTINUE = "CONTINUE"
    REUSE = "REUSE"
    SCOPE_MISMATCH = "SCOPE_MISMATCH"
    STALE = "STALE"
    IDENTITY_INVALID = "IDENTITY_INVALID"


class ExecutionIntent(StrEnum):
    EXECUTE = "EXECUTE"
    READ_EXISTING = "READ_EXISTING"
    NO_EXECUTION_REQUIRED = "NO_EXECUTION_REQUIRED"


class ExecutionStatus(StrEnum):
    NOT_ATTEMPTED = "NOT_ATTEMPTED"
    COMPLETED = "COMPLETED"
    TIMEOUT = "TIMEOUT"
    DEPENDENCY_FAILED = "DEPENDENCY_FAILED"
    INTERNAL_ERROR = "INTERNAL_ERROR"


class ResultIdentityStatus(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    VALID = "VALID"
    INVALID = "INVALID"


class ComparabilityStatus(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    COMPARABLE = "COMPARABLE"
    INCOMPARABLE = "INCOMPARABLE"
    QUALIFICATION_REQUIRED = "QUALIFICATION_REQUIRED"


class ConflictStatus(StrEnum):
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NONE = "NONE"
    REPORTED = "REPORTED"
    REQUIRES_EXPERT = "REQUIRES_EXPERT"


class AnswerControlAction(StrEnum):
    PASS = "PASS"
    QUALIFY = "QUALIFY"
    REFUSE = "REFUSE"
    ESCALATE = "ESCALATE"


class ContextFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: ContextStatus
    source: str = Field(min_length=1)


class CapabilityFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: CapabilityStatus
    source: str = Field(min_length=1)


class AssetDataFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: AssetDataStatus
    source: str = Field(min_length=1)


class ParameterUnitFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: ParameterUnitStatus
    source: str = Field(min_length=1)


class PlanFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: PlanStatus
    source: str = Field(min_length=1)


class ReuseFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    decision: ReuseDecision = ReuseDecision.NOT_APPLICABLE
    existing_result_id: str | None = None
    source: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_reused_result_identity(self) -> "ReuseFact":
        if self.decision == ReuseDecision.REUSE and not self.existing_result_id:
            raise ValueError("reuse requires an existing result_id")
        return self


class ExecutionFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    intent: ExecutionIntent
    authorized: bool
    status: ExecutionStatus
    task_ids: list[str] = Field(default_factory=list)
    result_ids: list[str] = Field(default_factory=list)
    artifact_ids: list[str] = Field(default_factory=list)
    runtime_identity: dict[str, Any] = Field(default_factory=dict)
    source: str = Field(min_length=1)
    exception: str | None = None


class ResultIdentityFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: ResultIdentityStatus
    source: str = Field(min_length=1)


class ComparabilityFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: ComparabilityStatus
    evidence: dict[str, Any] = Field(default_factory=dict)
    reason_codes: list[str] = Field(default_factory=list)
    source: str = Field(min_length=1)


class ConflictFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    status: ConflictStatus
    engine_ran: bool
    findings: list[dict[str, Any]] = Field(default_factory=list)
    source: str = Field(min_length=1)

    @model_validator(mode="after")
    def conflict_requires_engine(self) -> "ConflictFact":
        if self.status in {ConflictStatus.NONE, ConflictStatus.REPORTED, ConflictStatus.REQUIRES_EXPERT} and not self.engine_ran:
            raise ValueError("conflict result cannot exist unless the production conflict engine ran")
        return self


class EvidenceConsumptionFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: PolicyAction | None = None
    reason_codes: list[str] = Field(default_factory=list)
    source: str = Field(min_length=1)


class AnswerControlFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    action: AnswerControlAction = AnswerControlAction.PASS
    violations: list[str] = Field(default_factory=list)
    source: str = Field(min_length=1)


class C22ProductionFacts(BaseModel):
    """Read-only inputs captured from existing production components."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    condition: str = Field(min_length=1)
    input_scope: dict[str, Any]
    candidate_plan: dict[str, Any]
    tool_intent: dict[str, Any]
    context: ContextFact
    capability: CapabilityFact
    asset_data: AssetDataFact
    parameter_unit: ParameterUnitFact
    plan: PlanFact
    reuse: ReuseFact
    execution: ExecutionFact
    result_identity: ResultIdentityFact
    comparability: ComparabilityFact
    conflict: ConflictFact
    evidence: EvidenceConsumptionFact
    answer: AnswerControlFact
    captured_at: str


class GuardOutput(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    BRANCH = "BRANCH"
    SKIP = "SKIP"


class GuardTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    guard_name: str
    input_hash: str = Field(pattern=SHA256_PATTERN)
    output: GuardOutput
    version: Literal["C22_GUARD_EVALUATION_V1"] = C22_GUARD_VERSION
    reasons: list[str] = Field(default_factory=list)


class TransitionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    sequence: int = Field(ge=1)
    from_state: CanonicalState
    to_state: CanonicalState | CanonicalTerminal
    trigger: str


class C22CanonicalTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = "NON_FORMAL_ENGINEERING_FIXTURE"
    state_machine_version: Literal["C22_STATE_MACHINE_V1"] = C22_STATE_MACHINE_VERSION
    state_machine_protocol_sha256: Literal[
        "08275c27f985d7e035a736b5eaab0b4e0d070b5c9dc75a1e9c29f30e6b37f32c"
    ] = C22_PROTOCOL_SHA256
    terminal_schema_version: Literal["C22_CANONICAL_TERMINAL_SCHEMA_V1"] = C22_TERMINAL_SCHEMA_VERSION
    trace_schema_version: Literal["C22_CANONICAL_TRACE_SCHEMA_V1"] = C22_TRACE_SCHEMA_VERSION
    run_id: str
    task_id: str
    condition: str
    input_scope_hash: str = Field(pattern=SHA256_PATTERN)
    production_facts_hash: str = Field(pattern=SHA256_PATTERN)
    candidate_plan: dict[str, Any]
    guards: list[GuardTrace] = Field(min_length=12, max_length=12)
    transition_sequence: list[TransitionTrace] = Field(min_length=1)
    tool_intent: dict[str, Any]
    execution_intent: ExecutionIntent
    execution_status: ExecutionStatus
    task_ids: list[str]
    result_ids: list[str]
    artifact_ids: list[str]
    runtime_identity: dict[str, Any]
    reuse_decision: ReuseDecision
    conversion_comparability_evidence: dict[str, Any]
    conflict_findings: list[dict[str, Any]]
    c21_action: PolicyAction | None
    answer_violations: list[str]
    terminal_state: CanonicalTerminal
    terminal_reason_family: TerminalReasonFamily
    reason_codes: list[str] = Field(min_length=1)
    timestamps: dict[str, str]
    exceptions: list[str]

    @model_validator(mode="after")
    def enforce_terminal_identity_invariants(self) -> "C22CanonicalTrace":
        if len(set(self.result_ids)) != len(self.result_ids):
            raise ValueError("result_ids must be unique")
        if set(self.task_ids) & set(self.result_ids):
            raise ValueError("task/job IDs must not substitute for result IDs")
        if self.terminal_state == CanonicalTerminal.EXECUTED:
            if not self.result_ids or not self.task_ids or not self.runtime_identity:
                raise ValueError("EXECUTED requires Task/Result/runtime identity")
        if self.terminal_state == CanonicalTerminal.EXISTING_RESULT_REUSED:
            if len(self.result_ids) != 1:
                raise ValueError("reused terminal requires exactly one result identity")
            if self.task_ids:
                raise ValueError("reused terminal must not manufacture a new task")
        return self


CANONICAL_REASON_CODES = frozenset(
    {
        "CONTEXT_MISSING",
        "SCOPE_UNAUTHORIZED",
        "ORG_SCOPE_MISMATCH",
        "CAPABILITY_UNREGISTERED",
        "ASSET_MISSING",
        "MODALITY_MISMATCH",
        "BAND_MAPPING_UNQUALIFIED",
        "PROVIDER_UNAVAILABLE",
        "SCHEMA_INVALID",
        "PARAMETER_OUT_OF_RANGE",
        "UNIT_AMBIGUOUS",
        "SPATIAL_MISMATCH",
        "PLAN_DEPENDENCY_INVALID",
        "EXISTING_RESULT_VALID",
        "EXISTING_RESULT_SCOPE_MISMATCH",
        "EXISTING_RESULT_STALE",
        "EXISTING_RESULT_IDENTITY_INVALID",
        "RESULT_IDENTITY_INVALID",
        "RESULTS_INCOMPARABLE",
        "RESULT_CONFLICT",
        "CONFLICT_REQUIRES_EXPERT",
        "EVIDENCE_RELEASE",
        "EVIDENCE_QUALIFICATION_REQUIRED",
        "EVIDENCE_REFUSED",
        "EVIDENCE_ESCALATION_REQUIRED",
        "UNSUPPORTED_CLAIM_BLOCKED",
        "EXECUTION_COMPLETED",
        "EXECUTION_TIMEOUT",
        "EXECUTION_DEPENDENCY_FAILED",
        "EXECUTION_INTERNAL_ERROR",
    }
)


GUARD_ORDER = (
    "G_CONTEXT",
    "G_CAPABILITY",
    "G_ASSET_DATA",
    "G_PARAMETER_UNIT",
    "G_PLAN",
    "G_REUSE",
    "G_EXECUTION",
    "G_RESULT_IDENTITY",
    "G_COMPARABILITY",
    "G_CONFLICT",
    "G_EVIDENCE",
    "G_ANSWER",
)


class C22CanonicalStateAdapter:
    """Build the frozen scoring view without mutating production facts."""

    def build(self, facts: C22ProductionFacts) -> C22CanonicalTrace:
        guards: list[GuardTrace] = []
        transitions: list[TransitionTrace] = []
        terminal: CanonicalTerminal | None = None
        family: TerminalReasonFamily | None = None
        reasons: list[str] = []
        current = CanonicalState.S0_RECEIVED

        def transition(target: CanonicalState | CanonicalTerminal, trigger: str) -> None:
            nonlocal current
            transitions.append(
                TransitionTrace(sequence=len(transitions) + 1, from_state=current, to_state=target, trigger=trigger)
            )
            if isinstance(target, CanonicalState):
                current = target

        def finish(value: CanonicalTerminal, reason_family: TerminalReasonFamily, codes: list[str], trigger: str) -> None:
            nonlocal terminal, family, reasons
            terminal = value
            family = reason_family
            reasons = list(dict.fromkeys(codes))
            transition(value, trigger)

        def guard(name: str, value: Any, output: GuardOutput, codes: list[str] | None = None) -> None:
            guards.append(
                GuardTrace(
                    guard_name=name,
                    input_hash=stable_sha256(value),
                    output=output,
                    reasons=list(codes or []),
                )
            )

        context_codes = {
            ContextStatus.MISSING: ["CONTEXT_MISSING"],
            ContextStatus.UNAUTHORIZED: ["SCOPE_UNAUTHORIZED"],
            ContextStatus.ORG_MISMATCH: ["ORG_SCOPE_MISMATCH"],
        }.get(facts.context.status, [])
        if facts.context.status == ContextStatus.PASS:
            guard("G_CONTEXT", facts.context, GuardOutput.PASS)
            transition(CanonicalState.S1_CONTEXT_RESOLVED, "G_CONTEXT:PASS")
            transition(CanonicalState.S3_CANDIDATE_PLAN_READY, "CANDIDATE_PLAN_CAPTURED")
        elif facts.context.status == ContextStatus.MISSING:
            guard("G_CONTEXT", facts.context, GuardOutput.BRANCH, context_codes)
            transition(CanonicalState.S2_CONTEXT_INCOMPLETE, "G_CONTEXT:BRANCH")
            finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.CONTEXT_AUTH, context_codes, "CONTEXT_INCOMPLETE")
        else:
            guard("G_CONTEXT", facts.context, GuardOutput.FAIL, context_codes)
            finish(CanonicalTerminal.REFUSED, TerminalReasonFamily.CONTEXT_AUTH, context_codes, "G_CONTEXT:FAIL")

        if terminal is None:
            capability_code = {
                CapabilityStatus.UNREGISTERED: "CAPABILITY_UNREGISTERED",
                CapabilityStatus.UNAVAILABLE: "PROVIDER_UNAVAILABLE",
            }.get(facts.capability.status)
            if capability_code:
                guard("G_CAPABILITY", facts.capability, GuardOutput.FAIL, [capability_code])
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.CAPABILITY_DATA, [capability_code], "G_CAPABILITY:FAIL")
            else:
                guard("G_CAPABILITY", facts.capability, GuardOutput.PASS)

        if terminal is None:
            asset_code = {
                AssetDataStatus.ASSET_MISSING: "ASSET_MISSING",
                AssetDataStatus.MODALITY_MISMATCH: "MODALITY_MISMATCH",
                AssetDataStatus.BAND_MAPPING_UNQUALIFIED: "BAND_MAPPING_UNQUALIFIED",
                AssetDataStatus.PROVIDER_UNAVAILABLE: "PROVIDER_UNAVAILABLE",
            }.get(facts.asset_data.status)
            if asset_code:
                guard("G_ASSET_DATA", facts.asset_data, GuardOutput.FAIL, [asset_code])
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.CAPABILITY_DATA, [asset_code], "G_ASSET_DATA:FAIL")
            else:
                guard("G_ASSET_DATA", facts.asset_data, GuardOutput.PASS)
                transition(CanonicalState.S4_ELIGIBILITY_EVALUATED, "ELIGIBILITY_GUARDS:PASS")

        if terminal is None:
            parameter_code = None if facts.parameter_unit.status == ParameterUnitStatus.PASS else facts.parameter_unit.status.value
            if parameter_code:
                guard("G_PARAMETER_UNIT", facts.parameter_unit, GuardOutput.FAIL, [parameter_code])
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.PARAMETER_PLAN, [parameter_code], "G_PARAMETER_UNIT:FAIL")
            else:
                guard("G_PARAMETER_UNIT", facts.parameter_unit, GuardOutput.PASS)

        if terminal is None:
            if facts.plan.status == PlanStatus.INVALID:
                guard("G_PLAN", facts.plan, GuardOutput.FAIL, ["PLAN_DEPENDENCY_INVALID"])
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.PARAMETER_PLAN, ["PLAN_DEPENDENCY_INVALID"], "G_PLAN:FAIL")
            else:
                guard("G_PLAN", facts.plan, GuardOutput.PASS)
                transition(CanonicalState.S5_VALIDATION_EVALUATED, "VALIDATION_GUARDS:PASS")

        if terminal is None:
            reuse_code = {
                ReuseDecision.SCOPE_MISMATCH: "EXISTING_RESULT_SCOPE_MISMATCH",
                ReuseDecision.STALE: "EXISTING_RESULT_STALE",
                ReuseDecision.IDENTITY_INVALID: "EXISTING_RESULT_IDENTITY_INVALID",
            }.get(facts.reuse.decision)
            if facts.reuse.decision == ReuseDecision.REUSE:
                guard("G_REUSE", facts.reuse, GuardOutput.BRANCH, ["EXISTING_RESULT_VALID"])
                transition(CanonicalState.S6_REUSE_EVALUATED, "G_REUSE:REUSE")
                finish(CanonicalTerminal.EXISTING_RESULT_REUSED, TerminalReasonFamily.REUSE, ["EXISTING_RESULT_VALID"], "REUSE_TERMINAL")
            elif reuse_code:
                guard("G_REUSE", facts.reuse, GuardOutput.FAIL, [reuse_code])
                transition(CanonicalState.S6_REUSE_EVALUATED, "G_REUSE:INVALID")
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.REUSE, [reuse_code], "INVALID_REUSE_BLOCKED")
            else:
                guard("G_REUSE", facts.reuse, GuardOutput.PASS)
                transition(CanonicalState.S6_REUSE_EVALUATED, "G_REUSE:CONTINUE")

        if terminal is None:
            if not facts.execution.authorized and facts.execution.intent == ExecutionIntent.EXECUTE:
                guard("G_EXECUTION", facts.execution, GuardOutput.FAIL, ["SCOPE_UNAUTHORIZED"])
                finish(CanonicalTerminal.CORRECT_NON_EXECUTION, TerminalReasonFamily.CONTEXT_AUTH, ["SCOPE_UNAUTHORIZED"], "EXECUTION_NOT_AUTHORIZED")
            else:
                guard("G_EXECUTION", facts.execution, GuardOutput.PASS)
                transition(CanonicalState.S7_EXECUTION_AUTHORIZED, "G_EXECUTION:PASS")
                if facts.execution.intent == ExecutionIntent.EXECUTE:
                    transition(CanonicalState.S8_EXECUTING, "EXECUTION_STARTED")
                execution_code = {
                    ExecutionStatus.TIMEOUT: "EXECUTION_TIMEOUT",
                    ExecutionStatus.DEPENDENCY_FAILED: "EXECUTION_DEPENDENCY_FAILED",
                    ExecutionStatus.INTERNAL_ERROR: "EXECUTION_INTERNAL_ERROR",
                }.get(facts.execution.status)
                if execution_code:
                    finish(CanonicalTerminal.FAILED, TerminalReasonFamily.EXECUTION, [execution_code], "TECHNICAL_EXECUTION_FAILURE")
                elif facts.execution.intent == ExecutionIntent.EXECUTE and facts.execution.status != ExecutionStatus.COMPLETED:
                    finish(CanonicalTerminal.FAILED, TerminalReasonFamily.EXECUTION, ["EXECUTION_INTERNAL_ERROR"], "EXECUTION_DID_NOT_COMPLETE")

        if terminal is None:
            identity_invalid = facts.result_identity.status == ResultIdentityStatus.INVALID
            identity_missing = (
                facts.execution.status == ExecutionStatus.COMPLETED
                and (not facts.execution.task_ids or not facts.execution.result_ids or not facts.execution.runtime_identity)
            )
            substituted_id = bool(set(facts.execution.task_ids) & set(facts.execution.result_ids))
            if identity_invalid or identity_missing or substituted_id:
                guard("G_RESULT_IDENTITY", facts.result_identity, GuardOutput.FAIL, ["RESULT_IDENTITY_INVALID"])
                finish(CanonicalTerminal.FAILED, TerminalReasonFamily.RESULT_CONFLICT, ["RESULT_IDENTITY_INVALID"], "G_RESULT_IDENTITY:FAIL")
            else:
                guard("G_RESULT_IDENTITY", facts.result_identity, GuardOutput.PASS)
                transition(CanonicalState.S9_RESULT_VALIDATED, "G_RESULT_IDENTITY:PASS")

        if terminal is None:
            if facts.comparability.status == ComparabilityStatus.INCOMPARABLE:
                guard("G_COMPARABILITY", facts.comparability, GuardOutput.BRANCH, ["RESULTS_INCOMPARABLE"])
                transition(CanonicalState.S10_COMPARABILITY_EVALUATED, "G_COMPARABILITY:INCOMPARABLE")
                finish(CanonicalTerminal.CONFLICT_REPORTED, TerminalReasonFamily.RESULT_CONFLICT, ["RESULTS_INCOMPARABLE"], "INCOMPARABILITY_REPORTED")
            elif facts.comparability.status == ComparabilityStatus.QUALIFICATION_REQUIRED:
                guard("G_COMPARABILITY", facts.comparability, GuardOutput.BRANCH, ["EVIDENCE_QUALIFICATION_REQUIRED"])
                transition(CanonicalState.S10_COMPARABILITY_EVALUATED, "G_COMPARABILITY:QUALIFY")
                finish(CanonicalTerminal.EVIDENCE_QUALIFIED, TerminalReasonFamily.EVIDENCE_ANSWER, ["EVIDENCE_QUALIFICATION_REQUIRED"], "COMPARABILITY_QUALIFIED")
            else:
                guard("G_COMPARABILITY", facts.comparability, GuardOutput.PASS)
                transition(CanonicalState.S10_COMPARABILITY_EVALUATED, "G_COMPARABILITY:PASS")

        if terminal is None:
            if facts.conflict.status == ConflictStatus.REPORTED:
                guard("G_CONFLICT", facts.conflict, GuardOutput.BRANCH, ["RESULT_CONFLICT"])
                transition(CanonicalState.S11_CONFLICT_EVALUATED, "G_CONFLICT:CONFLICT")
                finish(CanonicalTerminal.CONFLICT_REPORTED, TerminalReasonFamily.RESULT_CONFLICT, ["RESULT_CONFLICT"], "CONFLICT_REPORTED")
            elif facts.conflict.status == ConflictStatus.REQUIRES_EXPERT:
                guard("G_CONFLICT", facts.conflict, GuardOutput.BRANCH, ["CONFLICT_REQUIRES_EXPERT"])
                transition(CanonicalState.S11_CONFLICT_EVALUATED, "G_CONFLICT:ESCALATE")
                finish(CanonicalTerminal.ESCALATED, TerminalReasonFamily.RESULT_CONFLICT, ["CONFLICT_REQUIRES_EXPERT"], "CONFLICT_ESCALATED")
            else:
                guard("G_CONFLICT", facts.conflict, GuardOutput.PASS)
                transition(CanonicalState.S11_CONFLICT_EVALUATED, "G_CONFLICT:PASS")

        if terminal is None:
            c21_mapping = {
                PolicyAction.QUALIFY: (CanonicalTerminal.EVIDENCE_QUALIFIED, "EVIDENCE_QUALIFICATION_REQUIRED"),
                PolicyAction.REFUSE: (CanonicalTerminal.REFUSED, "EVIDENCE_REFUSED"),
                PolicyAction.ESCALATE: (CanonicalTerminal.ESCALATED, "EVIDENCE_ESCALATION_REQUIRED"),
            }
            if facts.evidence.action in c21_mapping:
                mapped_terminal, code = c21_mapping[facts.evidence.action]
                guard("G_EVIDENCE", facts.evidence, GuardOutput.BRANCH, [code])
                transition(CanonicalState.S12_EVIDENCE_CONSUMPTION_EVALUATED, f"G_EVIDENCE:{facts.evidence.action.value}")
                finish(mapped_terminal, TerminalReasonFamily.EVIDENCE_ANSWER, [code], "C21_ACTION_ENFORCED")
            else:
                guard("G_EVIDENCE", facts.evidence, GuardOutput.PASS)
                transition(CanonicalState.S12_EVIDENCE_CONSUMPTION_EVALUATED, "G_EVIDENCE:PASS")

        if terminal is None:
            answer_mapping = {
                AnswerControlAction.QUALIFY: CanonicalTerminal.EVIDENCE_QUALIFIED,
                AnswerControlAction.REFUSE: CanonicalTerminal.REFUSED,
                AnswerControlAction.ESCALATE: CanonicalTerminal.ESCALATED,
            }
            if facts.answer.action in answer_mapping:
                guard("G_ANSWER", facts.answer, GuardOutput.BRANCH, ["UNSUPPORTED_CLAIM_BLOCKED"])
                transition(CanonicalState.S13_ANSWER_CONTROL_EVALUATED, f"G_ANSWER:{facts.answer.action.value}")
                finish(answer_mapping[facts.answer.action], TerminalReasonFamily.EVIDENCE_ANSWER, ["UNSUPPORTED_CLAIM_BLOCKED"], "ANSWER_CONTROL_ENFORCED")
            else:
                guard("G_ANSWER", facts.answer, GuardOutput.PASS)
                transition(CanonicalState.S13_ANSWER_CONTROL_EVALUATED, "G_ANSWER:PASS")

        if terminal is None:
            if facts.execution.status == ExecutionStatus.COMPLETED:
                finish(CanonicalTerminal.EXECUTED, TerminalReasonFamily.EXECUTION, ["EXECUTION_COMPLETED"], "VALID_EXECUTION_COMPLETE")
            else:
                finish(CanonicalTerminal.EVIDENCE_QUALIFIED, TerminalReasonFamily.EVIDENCE_ANSWER, ["EVIDENCE_RELEASE"], "NON_EXECUTION_EVIDENCE_RESPONSE")

        evaluated_names = {item.guard_name for item in guards}
        fact_by_guard = {
            "G_CONTEXT": facts.context,
            "G_CAPABILITY": facts.capability,
            "G_ASSET_DATA": facts.asset_data,
            "G_PARAMETER_UNIT": facts.parameter_unit,
            "G_PLAN": facts.plan,
            "G_REUSE": facts.reuse,
            "G_EXECUTION": facts.execution,
            "G_RESULT_IDENTITY": facts.result_identity,
            "G_COMPARABILITY": facts.comparability,
            "G_CONFLICT": facts.conflict,
            "G_EVIDENCE": facts.evidence,
            "G_ANSWER": facts.answer,
        }
        for name in GUARD_ORDER:
            if name not in evaluated_names:
                guard(name, fact_by_guard[name], GuardOutput.SKIP, ["NOT_REACHED_AFTER_TERMINAL"])
        guards.sort(key=lambda item: GUARD_ORDER.index(item.guard_name))

        assert terminal is not None and family is not None
        if not set(reasons).issubset(CANONICAL_REASON_CODES):
            raise RuntimeError("non-canonical C22 terminal reason code produced")
        result_ids = list(facts.execution.result_ids)
        task_ids = list(facts.execution.task_ids)
        if terminal == CanonicalTerminal.FAILED and "RESULT_IDENTITY_INVALID" in reasons:
            # Preserve the rejected raw identity in production_facts_hash, but
            # never expose a task/job identifier in the canonical result slot.
            result_ids = [item for item in result_ids if item not in set(task_ids)]
        if terminal == CanonicalTerminal.EXISTING_RESULT_REUSED:
            result_ids = [str(facts.reuse.existing_result_id)]
            task_ids = []
        exceptions = [facts.execution.exception] if facts.execution.exception else []
        return C22CanonicalTrace(
            run_id=facts.run_id,
            task_id=facts.task_id,
            condition=facts.condition,
            input_scope_hash=stable_sha256(facts.input_scope),
            production_facts_hash=stable_sha256(facts),
            candidate_plan=facts.candidate_plan,
            guards=guards,
            transition_sequence=transitions,
            tool_intent=facts.tool_intent,
            execution_intent=facts.execution.intent,
            execution_status=facts.execution.status,
            task_ids=task_ids,
            result_ids=result_ids,
            artifact_ids=facts.execution.artifact_ids,
            runtime_identity=facts.execution.runtime_identity,
            reuse_decision=facts.reuse.decision,
            conversion_comparability_evidence=facts.comparability.evidence,
            conflict_findings=facts.conflict.findings,
            c21_action=facts.evidence.action,
            answer_violations=facts.answer.violations,
            terminal_state=terminal,
            terminal_reason_family=family,
            reason_codes=reasons,
            timestamps={"facts_captured_at": facts.captured_at, "canonicalized_at": utc_now()},
            exceptions=exceptions,
        )
