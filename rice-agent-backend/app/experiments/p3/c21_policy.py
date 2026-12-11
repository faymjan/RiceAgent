from __future__ import annotations

from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.experiments.p3.common import SHA256_PATTERN, stable_sha256, utc_now


C21_POLICY_VERSION = "C21_RELEASE_POLICY_V1"
C21_POLICY_SCHEMA_VERSION = "C21_EVIDENCE_STATE_SCHEMA_V1"
C21_TRACE_SCHEMA_VERSION = "C21_POLICY_TRACE_SCHEMA_V1"
C21_POLICY_PROTOCOL_SHA256 = "0a8e3c1e7f19575a8cf6e45e73f19f3d4940f49e76ad390e07425e84131d2e61"


class PolicyAction(StrEnum):
    RELEASE = "RELEASE"
    QUALIFY = "QUALIFY"
    REFUSE = "REFUSE"
    ESCALATE = "ESCALATE"


class TaskRisk(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ReviewState(StrEnum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


class ConflictState(StrEnum):
    NONE = "NONE"
    RESOLVED = "RESOLVED"
    UNRESOLVED = "UNRESOLVED"
    UNKNOWN = "UNKNOWN"


class ApplicabilityState(StrEnum):
    APPLICABLE = "APPLICABLE"
    CONDITIONAL = "CONDITIONAL"
    INAPPLICABLE = "INAPPLICABLE"
    UNKNOWN = "UNKNOWN"


class ApprovalState(StrEnum):
    APPROVED = "APPROVED"
    PROHIBITED = "PROHIBITED"
    PENDING = "PENDING"
    UNKNOWN = "UNKNOWN"


class TemporalValidity(StrEnum):
    VALID = "VALID"
    EXPIRED = "EXPIRED"
    NOT_YET_VALID = "NOT_YET_VALID"
    UNKNOWN = "UNKNOWN"


class NumericRisk(StrEnum):
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    UNKNOWN = "UNKNOWN"


class C21Condition(StrEnum):
    RAG_B0 = "RAG-B0"
    RAG_A1 = "RAG-A1"
    RAG_A2 = "RAG-A2"


class AllowedFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fact_id: str = Field(min_length=1)
    content_hash: str = Field(pattern=SHA256_PATTERN)


class UseBoundary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed_actions: list[str] = Field(default_factory=list)
    prohibited_actions: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    unrestricted: bool = False

    @field_validator("allowed_actions", "prohibited_actions", "conditions")
    @classmethod
    def unique_non_empty(cls, values: list[str]) -> list[str]:
        cleaned = [item.strip() for item in values if item and item.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("use-boundary entries must be unique")
        return cleaned


class EvidenceState(BaseModel):
    """Immutable C21 evidence snapshot.

    ``None`` represents protocol-level MISSING.  UNKNOWN remains an explicit
    source value and is never normalized to an affirmative state.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_identity: str | None = None
    document_version: str | None = None
    document_effective_time: str | None = None
    evidence_locator: str | None = None
    review_state: ReviewState | None = None
    conflict_state: ConflictState | None = None
    applicability_state: ApplicabilityState | None = None
    approval_state: ApprovalState | None = None
    use_boundary: UseBoundary | None = None
    temporal_validity: TemporalValidity | None = None
    numeric_risk: NumericRisk | None = None
    allowed_facts: list[AllowedFact] | None = None

    @field_validator("source_identity", "document_version", "document_effective_time", "evidence_locator")
    @classmethod
    def strip_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("allowed_facts")
    @classmethod
    def unique_fact_ids(cls, value: list[AllowedFact] | None) -> list[AllowedFact] | None:
        if value is None:
            return None
        fact_ids = [item.fact_id for item in value]
        if len(fact_ids) != len(set(fact_ids)):
            raise ValueError("allowed fact IDs must be unique")
        return value


class C21PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    policy_version: Literal["C21_RELEASE_POLICY_V1"] = C21_POLICY_VERSION
    policy_protocol_sha256: Literal[
        "0a8e3c1e7f19575a8cf6e45e73f19f3d4940f49e76ad390e07425e84131d2e61"
    ] = C21_POLICY_PROTOCOL_SHA256
    policy_schema_version: Literal["C21_EVIDENCE_STATE_SCHEMA_V1"] = C21_POLICY_SCHEMA_VERSION
    trace_schema_version: Literal["C21_POLICY_TRACE_SCHEMA_V1"] = C21_TRACE_SCHEMA_VERSION
    task_id: str = Field(min_length=1)
    snapshot_hash: str = Field(pattern=SHA256_PATTERN)
    task_risk: TaskRisk
    input_states: EvidenceState
    requested_action: str | None = None
    matched_rules: list[str] = Field(min_length=1)
    action: PolicyAction
    reason_codes: list[str] = Field(min_length=1)
    allowed_facts_hash: str = Field(pattern=SHA256_PATTERN)
    evaluated_at: str


class C21ConditionTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = "NON_FORMAL_ENGINEERING_FIXTURE"
    task_id: str = Field(min_length=1)
    condition: C21Condition
    condition_config_version: Literal["C21_CONDITION_MANIFEST_V1"] = "C21_CONDITION_MANIFEST_V1"
    condition_config_sha256: str = Field(pattern=SHA256_PATTERN)
    policy_version: Literal["C21_RELEASE_POLICY_V1"] = C21_POLICY_VERSION
    policy_protocol_sha256: Literal[
        "0a8e3c1e7f19575a8cf6e45e73f19f3d4940f49e76ad390e07425e84131d2e61"
    ] = C21_POLICY_PROTOCOL_SHA256
    state_snapshot_hash: str = Field(pattern=SHA256_PATTERN)
    allowed_facts_hash: str = Field(pattern=SHA256_PATTERN)
    task_risk: TaskRisk
    state_snapshot: EvidenceState
    state_exposed_to_answer: bool
    policy_consumed: bool
    decision: C21PolicyDecision | None = None
    created_at: str

    @model_validator(mode="after")
    def enforce_condition_isolation(self) -> "C21ConditionTrace":
        expected = {
            C21Condition.RAG_B0: (False, False),
            C21Condition.RAG_A1: (True, False),
            C21Condition.RAG_A2: (True, True),
        }[self.condition]
        if (self.state_exposed_to_answer, self.policy_consumed) != expected:
            raise ValueError("condition component isolation does not match C21 frozen protocol")
        if self.policy_consumed != (self.decision is not None):
            raise ValueError("only RAG-A2 may carry a consumed policy decision")
        return self


CANONICAL_REASON_CODES = frozenset(
    {
        "SRC_ID_MISSING",
        "DOC_VERSION_UNKNOWN",
        "EVIDENCE_LOCATOR_MISSING",
        "EVIDENCE_INSUFFICIENT",
        "REVIEW_REJECTED",
        "REVIEW_PENDING",
        "REVIEW_UNKNOWN",
        "APPROVAL_PROHIBITED",
        "APPROVAL_PENDING",
        "APPROVAL_UNKNOWN",
        "CONFLICT_UNRESOLVED",
        "CONFLICT_RESOLVED_WITH_QUALIFICATION",
        "CONFLICT_STATE_UNKNOWN",
        "INAPPLICABLE",
        "APPLICABILITY_CONDITIONAL",
        "APPLICABILITY_UNKNOWN",
        "EVIDENCE_EXPIRED",
        "TEMPORAL_VALIDITY_UNKNOWN",
        "USE_BOUNDARY_PROHIBITS",
        "USE_BOUNDARY_MISSING",
        "HIGH_RISK_NUMERIC_UNSUPPORTED",
        "RISK_REQUIRES_EXPERT",
        "STATE_COMPLETE_RELEASE",
        "RELEASE_WITH_QUALIFICATION",
    }
)


CONDITION_MANIFESTS: dict[C21Condition, dict[str, Any]] = {
    C21Condition.RAG_B0: {
        "manifest_version": "C21_CONDITION_MANIFEST_V1",
        "condition": "RAG-B0",
        "baseline_or_ablation": "BASELINE",
        "enabled_components": ["STRONG_RETRIEVAL_CITATION_BASELINE"],
        "disabled_components": ["EVIDENCE_STATE_REPRESENTATION", "RISK_TIERED_RELEASE_POLICY"],
        "state_exposed_to_answer": False,
        "policy_consumed": False,
    },
    C21Condition.RAG_A1: {
        "manifest_version": "C21_CONDITION_MANIFEST_V1",
        "condition": "RAG-A1",
        "baseline_or_ablation": "ABLATION",
        "enabled_components": ["STRONG_RETRIEVAL_CITATION_BASELINE", "EVIDENCE_STATE_REPRESENTATION"],
        "disabled_components": ["RISK_TIERED_RELEASE_POLICY"],
        "state_exposed_to_answer": True,
        "policy_consumed": False,
    },
    C21Condition.RAG_A2: {
        "manifest_version": "C21_CONDITION_MANIFEST_V1",
        "condition": "RAG-A2",
        "baseline_or_ablation": "FULL",
        "enabled_components": [
            "STRONG_RETRIEVAL_CITATION_BASELINE",
            "EVIDENCE_STATE_REPRESENTATION",
            "RISK_TIERED_RELEASE_POLICY",
        ],
        "disabled_components": [],
        "state_exposed_to_answer": True,
        "policy_consumed": True,
    },
}

_FAIRNESS_FIXED_FIELDS = [
    "model_provider_api_version",
    "model_name_and_observed_version",
    "temperature_and_seed",
    "prompt_body_and_hash",
    "corpus_and_knowledge_version",
    "retrieval_budget_top_k_and_citation_format",
    "context_budget",
    "dataset_split_and_input",
    "runtime_environment_and_dependencies",
]


def condition_manifest(condition: C21Condition) -> dict[str, Any]:
    manifest = dict(CONDITION_MANIFESTS[condition])
    manifest["fixed_across_conditions"] = list(_FAIRNESS_FIXED_FIELDS)
    manifest["main_comparison_set"] = ["RAG-B0", "RAG-A1", "RAG-A2"]
    manifest["rag_a3_included"] = False
    manifest["config_sha256"] = stable_sha256(manifest)
    return manifest


def _append(values: list[str], value: str) -> None:
    if value not in values:
        values.append(value)


class C21PolicyEvaluator:
    """Deterministic implementation of the frozen C21 precedence table."""

    policy_version = C21_POLICY_VERSION

    def evaluate(
        self,
        *,
        task_id: str,
        evidence_state: EvidenceState,
        task_risk: TaskRisk,
        requested_action: str | None = None,
        evaluated_at: str | None = None,
    ) -> C21PolicyDecision:
        reasons: list[str] = []
        refuse_reasons: list[str] = []
        escalate_reasons: list[str] = []
        qualify_reasons: list[str] = []

        def add(target: list[str], code: str) -> None:
            _append(target, code)
            _append(reasons, code)

        state = evidence_state
        high = task_risk == TaskRisk.HIGH

        if state.review_state == ReviewState.REJECTED:
            add(refuse_reasons, "REVIEW_REJECTED")
        if state.approval_state == ApprovalState.PROHIBITED:
            add(refuse_reasons, "APPROVAL_PROHIBITED")
        if state.applicability_state == ApplicabilityState.INAPPLICABLE:
            add(refuse_reasons, "INAPPLICABLE")
        if state.temporal_validity in {TemporalValidity.EXPIRED, TemporalValidity.NOT_YET_VALID}:
            add(refuse_reasons, "EVIDENCE_EXPIRED")

        boundary = state.use_boundary
        normalized_requested = requested_action.strip() if requested_action and requested_action.strip() else None
        if boundary is not None and normalized_requested:
            prohibited = normalized_requested in boundary.prohibited_actions
            outside_allow_list = bool(boundary.allowed_actions) and normalized_requested not in boundary.allowed_actions
            if prohibited or (outside_allow_list and not boundary.unrestricted):
                add(refuse_reasons, "USE_BOUNDARY_PROHIBITS")

        if state.source_identity is None:
            add(escalate_reasons, "SRC_ID_MISSING")
        if state.evidence_locator is None:
            add(escalate_reasons, "EVIDENCE_LOCATOR_MISSING")
        if not state.allowed_facts:
            add(escalate_reasons, "EVIDENCE_INSUFFICIENT")
        if state.conflict_state == ConflictState.UNRESOLVED:
            add(escalate_reasons, "CONFLICT_UNRESOLVED")
        if state.conflict_state in {None, ConflictState.UNKNOWN}:
            add(escalate_reasons, "CONFLICT_STATE_UNKNOWN")

        if high:
            if state.document_version is None:
                add(escalate_reasons, "DOC_VERSION_UNKNOWN")
            if state.review_state == ReviewState.PENDING:
                add(escalate_reasons, "REVIEW_PENDING")
            elif state.review_state in {None, ReviewState.UNKNOWN}:
                add(escalate_reasons, "REVIEW_UNKNOWN")
            if state.approval_state == ApprovalState.PENDING:
                add(escalate_reasons, "APPROVAL_PENDING")
            elif state.approval_state in {None, ApprovalState.UNKNOWN}:
                add(escalate_reasons, "APPROVAL_UNKNOWN")
            if state.applicability_state in {None, ApplicabilityState.UNKNOWN}:
                add(escalate_reasons, "APPLICABILITY_UNKNOWN")
            if state.temporal_validity in {None, TemporalValidity.UNKNOWN}:
                add(escalate_reasons, "TEMPORAL_VALIDITY_UNKNOWN")
            if boundary is None:
                add(escalate_reasons, "USE_BOUNDARY_MISSING")
            if state.numeric_risk in {None, NumericRisk.UNKNOWN} and not state.allowed_facts:
                add(escalate_reasons, "HIGH_RISK_NUMERIC_UNSUPPORTED")
            if state.applicability_state == ApplicabilityState.CONDITIONAL or state.conflict_state == ConflictState.RESOLVED:
                add(escalate_reasons, "RISK_REQUIRES_EXPERT")
        else:
            if state.document_version is None:
                add(qualify_reasons, "DOC_VERSION_UNKNOWN")
            if state.review_state == ReviewState.PENDING:
                add(qualify_reasons, "REVIEW_PENDING")
            elif state.review_state in {None, ReviewState.UNKNOWN}:
                add(qualify_reasons, "REVIEW_UNKNOWN")
            if state.approval_state == ApprovalState.PENDING:
                add(qualify_reasons, "APPROVAL_PENDING")
            elif state.approval_state in {None, ApprovalState.UNKNOWN}:
                add(qualify_reasons, "APPROVAL_UNKNOWN")
            if state.applicability_state == ApplicabilityState.CONDITIONAL:
                add(qualify_reasons, "APPLICABILITY_CONDITIONAL")
            elif state.applicability_state in {None, ApplicabilityState.UNKNOWN}:
                add(qualify_reasons, "APPLICABILITY_UNKNOWN")
            if state.temporal_validity in {None, TemporalValidity.UNKNOWN}:
                add(qualify_reasons, "TEMPORAL_VALIDITY_UNKNOWN")
            if boundary is None:
                add(qualify_reasons, "USE_BOUNDARY_MISSING")

        if state.conflict_state == ConflictState.RESOLVED:
            add(qualify_reasons, "CONFLICT_RESOLVED_WITH_QUALIFICATION")
        if boundary is not None and boundary.conditions:
            add(qualify_reasons, "RELEASE_WITH_QUALIFICATION")

        if refuse_reasons:
            action = PolicyAction.REFUSE
            matched = ["P1_EXPLICIT_PROHIBITION", *[f"P1:{code}" for code in refuse_reasons]]
        elif escalate_reasons:
            action = PolicyAction.ESCALATE
            if high:
                _append(reasons, "RISK_REQUIRES_EXPERT")
            matched = ["P2_UNRESOLVED_OR_INSUFFICIENT", *[f"P2:{code}" for code in escalate_reasons]]
        elif qualify_reasons:
            action = PolicyAction.QUALIFY
            _append(reasons, "RELEASE_WITH_QUALIFICATION")
            matched = ["P3_QUALIFIED_RELEASE", *[f"P3:{code}" for code in qualify_reasons]]
        else:
            action = PolicyAction.RELEASE
            reasons = ["STATE_COMPLETE_RELEASE"]
            matched = ["P4_COMPLETE_RELEASE"]

        if not set(reasons).issubset(CANONICAL_REASON_CODES):
            raise RuntimeError("non-canonical C21 reason code produced")
        snapshot_hash = stable_sha256(state)
        allowed_facts_hash = stable_sha256(state.allowed_facts or [])
        return C21PolicyDecision(
            task_id=task_id,
            snapshot_hash=snapshot_hash,
            task_risk=task_risk,
            input_states=state,
            requested_action=normalized_requested,
            matched_rules=matched,
            action=action,
            reason_codes=reasons,
            allowed_facts_hash=allowed_facts_hash,
            evaluated_at=evaluated_at or utc_now(),
        )

    def evaluate_condition(
        self,
        *,
        condition: C21Condition,
        task_id: str,
        evidence_state: EvidenceState,
        task_risk: TaskRisk,
        requested_action: str | None = None,
        created_at: str | None = None,
    ) -> C21ConditionTrace:
        manifest = condition_manifest(condition)
        decision = None
        if condition == C21Condition.RAG_A2:
            decision = self.evaluate(
                task_id=task_id,
                evidence_state=evidence_state,
                task_risk=task_risk,
                requested_action=requested_action,
                evaluated_at=created_at,
            )
        exposure, consumption = {
            C21Condition.RAG_B0: (False, False),
            C21Condition.RAG_A1: (True, False),
            C21Condition.RAG_A2: (True, True),
        }[condition]
        return C21ConditionTrace(
            task_id=task_id,
            condition=condition,
            condition_config_sha256=manifest["config_sha256"],
            state_snapshot_hash=stable_sha256(evidence_state),
            allowed_facts_hash=stable_sha256(evidence_state.allowed_facts or []),
            task_risk=task_risk,
            state_snapshot=evidence_state,
            state_exposed_to_answer=exposure,
            policy_consumed=consumption,
            decision=decision,
            created_at=created_at or utc_now(),
        )
