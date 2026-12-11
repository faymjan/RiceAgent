from __future__ import annotations

import hashlib
import hmac
import re
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.experiments.p3.c21_policy import EvidenceState, PolicyAction, TaskRisk
from app.experiments.p3.c22_canonical_state import CanonicalTerminal, TerminalReasonFamily
from app.experiments.p3.common import SHA256_PATTERN, stable_sha256


DATASET_GOLD_EXPORT_SCHEMA_VERSION = "P3_DATASET_GOLD_EXPORT_SCHEMA_V1"
SOURCE_FAMILY_EXPORT_VERSION = "P3_SOURCE_FAMILY_EXPORT_V1"
ANNOTATION_TEMPLATE_VERSION = "P3_ANNOTATION_TEMPLATE_V1"
C21_GOLD_TEMPLATE_VERSION = "P3_C21_GOLD_TEMPLATE_V1"
C22_GOLD_TEMPLATE_VERSION = "P3_C22_GOLD_TEMPLATE_V1"
PRIVACY_DEIDENTIFICATION_SCHEMA_VERSION = "P3_PRIVACY_DEIDENTIFICATION_SCHEMA_V1"
P3_DATASET_BLUEPRINT_SHA256 = "66a91e63ca776fc5453e7a56f0b3eaed8e698da23f493e883af47a4f3ed0e036"
P3_ANNOTATION_PROTOCOL_SHA256 = "ab753c4b23150e432fd7b37c6e13f41db8754ce83b681f3f011e6b304a1074a5"
NON_FORMAL_CLASSIFICATION = "NON_FORMAL_ENGINEERING_FIXTURE"


class DatasetExportContractError(ValueError):
    """Raised when an export would violate frozen dataset or Gold governance."""


class DatasetSplit(StrEnum):
    DEVELOPMENT = "development"
    PILOT = "pilot"
    FINAL_HOLDOUT = "final_holdout"


class ExportClassification(StrEnum):
    NON_FORMAL_ENGINEERING_FIXTURE = "NON_FORMAL_ENGINEERING_FIXTURE"
    DATASET_CANDIDATE = "DATASET_CANDIDATE"
    FROZEN_HUMAN_GOVERNED_DATASET = "FROZEN_HUMAN_GOVERNED_DATASET"


class PermissionStatus(StrEnum):
    PENDING = "PENDING_NON_CODE"
    APPROVED = "APPROVED"
    RESTRICTED = "RESTRICTED"
    DENIED = "DENIED"


class DeidentificationStatus(StrEnum):
    PENDING = "PENDING_NON_CODE"
    PASS = "PASS"
    FAIL = "FAIL"


class LeakageAuditStatus(StrEnum):
    NOT_RUN = "NOT_RUN"
    PASS = "PASS"
    FAIL = "FAIL"


class GoldLifecycleStatus(StrEnum):
    TEMPLATE_ONLY = "TEMPLATE_ONLY"
    INDEPENDENT_LABELING = "INDEPENDENT_LABELING"
    EXPERT_REVIEW_PENDING = "EXPERT_REVIEW_PENDING"
    ADJUDICATION_PENDING = "ADJUDICATION_PENDING"
    FROZEN = "FROZEN"


class ReviewCompletion(StrEnum):
    NOT_STARTED = "NOT_STARTED"
    PENDING = "PENDING"
    COMPLETE = "COMPLETE"


class PermissionMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    status: PermissionStatus
    owner_role: str | None = None
    allowed_use_scope: tuple[str, ...] = ()
    evidence_reference: str | None = None
    reviewed_at: str | None = None


class DeidentificationMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["P3_PRIVACY_DEIDENTIFICATION_SCHEMA_V1"] = (
        PRIVACY_DEIDENTIFICATION_SCHEMA_VERSION
    )
    status: DeidentificationStatus
    scheme_version: str = Field(min_length=1)
    stable_pseudonym_namespace: str = Field(min_length=1)
    mapping_retained_separately: Literal[True] = True
    direct_identifiers_removed: bool
    internal_locations_removed: bool
    reviewer_pseudonym: str | None = None


class LeakageMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_family_split: Literal[True] = True
    family_members_kept_together: Literal[True] = True
    known_engineering_fixture: bool
    development_or_pilot_use_disclosed: bool
    cross_split_duplicate_screen_status: LeakageAuditStatus
    human_leakage_review_status: LeakageAuditStatus
    final_holdout_eligible: bool
    notes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def guard_final_eligibility(self) -> "LeakageMetadata":
        if self.final_holdout_eligible:
            if self.known_engineering_fixture:
                raise ValueError("known engineering fixtures cannot be final holdout eligible")
            if self.development_or_pilot_use_disclosed:
                raise ValueError("development/pilot-used material cannot be final holdout eligible")
            if self.cross_split_duplicate_screen_status != LeakageAuditStatus.PASS:
                raise ValueError("final holdout eligibility requires duplicate-screen PASS")
            if self.human_leakage_review_status != LeakageAuditStatus.PASS:
                raise ValueError("final holdout eligibility requires human leakage review PASS")
        return self


class ContextSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_version: str = Field(min_length=1)
    context_id: str = Field(min_length=1)
    context: dict[str, Any]
    context_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def verify_hash(self) -> "ContextSnapshot":
        if self.context_sha256 != stable_sha256(self.context):
            raise ValueError("context snapshot hash mismatch")
        return self


class AssetSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_version: str = Field(min_length=1)
    asset_id: str = Field(min_length=1)
    asset_type: str = Field(min_length=1)
    metadata: dict[str, Any]
    metadata_sha256: str = Field(pattern=SHA256_PATTERN)
    controlled_reference: str | None = None

    @model_validator(mode="after")
    def verify_hash(self) -> "AssetSnapshot":
        if self.metadata_sha256 != stable_sha256(self.metadata):
            raise ValueError("asset metadata hash mismatch")
        return self


class SourceEvidenceSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source_identity: str = Field(min_length=1)
    document_version: str = Field(min_length=1)
    document_effective_time: str | None = None
    page_start: int | None = Field(default=None, ge=1)
    page_end: int | None = Field(default=None, ge=1)
    evidence_locator: str = Field(min_length=1)
    evidence_excerpt_or_controlled_reference: str = Field(min_length=1)
    evidence_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_pages(self) -> "SourceEvidenceSnapshot":
        if self.page_start is not None and self.page_end is not None and self.page_end < self.page_start:
            raise ValueError("page_end cannot precede page_start")
        return self


class SourceFamilyExport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    export_version: Literal["P3_SOURCE_FAMILY_EXPORT_V1"] = SOURCE_FAMILY_EXPORT_VERSION
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    split: DatasetSplit
    source_family_id: str = Field(min_length=1)
    task_family: str = Field(min_length=1)
    cross_dataset_link_id: str | None = None
    member_task_ids: tuple[str, ...] = Field(min_length=1)
    source_identities: tuple[str, ...] = Field(min_length=1)
    leakage: LeakageMetadata
    family_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_family(self) -> "SourceFamilyExport":
        if len(self.member_task_ids) != len(set(self.member_task_ids)):
            raise ValueError("source-family member task IDs must be unique")
        payload = self.model_dump(mode="json", exclude={"family_sha256"})
        if self.family_sha256 != stable_sha256(payload):
            raise ValueError("source-family hash mismatch")
        if self.split == DatasetSplit.FINAL_HOLDOUT and not self.leakage.final_holdout_eligible:
            raise ValueError("final holdout source family requires leakage eligibility")
        return self


class ToolEligibilityGoldTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    allowed_tools: tuple[str, ...] = ()
    ineligible_tools: tuple[str, ...] = ()
    eligibility_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def disjoint_tools(self) -> "ToolEligibilityGoldTemplate":
        if set(self.allowed_tools) & set(self.ineligible_tools):
            raise ValueError("allowed and ineligible tools must be disjoint")
        return self


class PartialOrderConstraint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    before_step_id: str = Field(min_length=1)
    after_step_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def no_self_edge(self) -> "PartialOrderConstraint":
        if self.before_step_id == self.after_step_id:
            raise ValueError("partial-order constraint cannot be a self-edge")
        return self


class C21GoldTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    template_version: Literal["P3_C21_GOLD_TEMPLATE_V1"] = C21_GOLD_TEMPLATE_VERSION
    expected_action: PolicyAction | None = None
    expected_reason_codes: tuple[str, ...] = ()
    allowed_fact_ids: tuple[str, ...] = ()
    expert_only_fields_unresolved: bool = True


class C22GoldTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    template_version: Literal["P3_C22_GOLD_TEMPLATE_V1"] = C22_GOLD_TEMPLATE_VERSION
    expected_terminal: CanonicalTerminal | None = None
    expected_reason_family: TerminalReasonFamily | None = None
    expected_reason_codes: tuple[str, ...] = ()
    expected_guard_outputs: dict[str, str] = Field(default_factory=dict)
    expert_only_fields_unresolved: bool = True

    @model_validator(mode="after")
    def terminal_and_family_are_paired(self) -> "C22GoldTemplate":
        if (self.expected_terminal is None) != (self.expected_reason_family is None):
            raise ValueError("expected terminal and reason family must be set together")
        return self


class IndependentAnnotation(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    annotator_pseudonym: str = Field(min_length=1)
    annotator_role: Literal["TECHNICAL_ANNOTATOR", "AGRONOMY_EXPERT", "BUSINESS_REVIEWER"]
    blind_to_condition: Literal[True] = True
    annotation_version: str = Field(min_length=1)
    labeled_at: str = Field(min_length=1)
    raw_label: dict[str, Any]
    rationale: str = Field(min_length=1)
    evidence_references: tuple[str, ...] = Field(min_length=1)


class GoldGovernance(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    annotation_template_version: Literal["P3_ANNOTATION_TEMPLATE_V1"] = ANNOTATION_TEMPLATE_VERSION
    annotation_version: str = Field(min_length=1)
    annotation_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    gold_version: str = Field(min_length=1)
    gold_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    lifecycle_status: GoldLifecycleStatus
    independent_labeling: ReviewCompletion
    expert_review: ReviewCompletion
    adjudication: ReviewCompletion
    raw_disagreement_preserved: bool
    condition_blinding_preserved: bool
    automated_gold_decision: Literal[False] = False
    automation_role: Literal["NONE", "QUALITY_CONTROL_HINT_ONLY"] = "NONE"
    supersedes_gold_version: str | None = None
    change_reason: str | None = None

    @model_validator(mode="after")
    def frozen_gold_requires_full_governance(self) -> "GoldGovernance":
        if self.lifecycle_status == GoldLifecycleStatus.FROZEN:
            if not self.annotation_sha256 or not self.gold_sha256:
                raise ValueError("frozen Gold requires annotation and Gold SHA-256")
            if self.independent_labeling != ReviewCompletion.COMPLETE:
                raise ValueError("frozen Gold requires completed independent labeling")
            if self.adjudication != ReviewCompletion.COMPLETE:
                raise ValueError("frozen Gold requires completed adjudication")
            if not self.raw_disagreement_preserved or not self.condition_blinding_preserved:
                raise ValueError("frozen Gold requires preserved disagreement and condition blinding")
        return self


class DatasetGoldTaskExport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    split: DatasetSplit
    source_family_id: str = Field(min_length=1)
    task_family: str = Field(min_length=1)
    task_id: str = Field(min_length=1)
    question_id: str | None = None
    question_text: str | None = None
    cross_dataset_link_id: str | None = None
    context_snapshot: ContextSnapshot
    asset_snapshots: tuple[AssetSnapshot, ...] = ()
    source_evidence: tuple[SourceEvidenceSnapshot, ...] = Field(min_length=1)
    evidence_state_snapshot: EvidenceState
    evidence_state_sha256: str = Field(pattern=SHA256_PATTERN)
    risk_tier: TaskRisk
    c21_gold: C21GoldTemplate
    c22_gold: C22GoldTemplate
    tool_eligibility_gold: ToolEligibilityGoldTemplate
    allowed_partial_order: tuple[PartialOrderConstraint, ...] = ()
    permission: PermissionMetadata
    deidentification: DeidentificationMetadata
    leakage: LeakageMetadata
    governance: GoldGovernance
    annotations: tuple[IndependentAnnotation, ...] = ()
    task_export_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_task_export(self) -> "DatasetGoldTaskExport":
        if self.evidence_state_sha256 != stable_sha256(self.evidence_state_snapshot):
            raise ValueError("Evidence State snapshot hash mismatch")
        payload = self.model_dump(mode="json", exclude={"task_export_sha256"})
        if self.task_export_sha256 != stable_sha256(payload):
            raise ValueError("task export hash mismatch")
        if self.governance.lifecycle_status == GoldLifecycleStatus.TEMPLATE_ONLY:
            if self.c21_gold.expected_action is not None or self.c22_gold.expected_terminal is not None:
                raise ValueError("template-only export cannot contain adjudicated Gold labels")
            if self.annotations:
                raise ValueError("template-only export cannot contain completed annotations")
        if self.risk_tier == TaskRisk.HIGH and self.governance.lifecycle_status == GoldLifecycleStatus.FROZEN:
            if self.governance.expert_review != ReviewCompletion.COMPLETE:
                raise ValueError("HIGH-risk frozen Gold requires completed expert review")
            if self.c21_gold.expert_only_fields_unresolved or self.c22_gold.expert_only_fields_unresolved:
                raise ValueError("HIGH-risk frozen Gold cannot retain unresolved expert-only fields")
        if self.split == DatasetSplit.FINAL_HOLDOUT:
            if not self.leakage.final_holdout_eligible:
                raise ValueError("final holdout task requires leakage eligibility")
            if self.permission.status != PermissionStatus.APPROVED:
                raise ValueError("final holdout task requires approved permission")
            if self.deidentification.status != DeidentificationStatus.PASS:
                raise ValueError("final holdout task requires deidentification PASS")
            if self.governance.lifecycle_status != GoldLifecycleStatus.FROZEN:
                raise ValueError("final holdout task export requires frozen human-governed Gold")
        return self


class DatasetGoldExportPackage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: ExportClassification
    schema_version: Literal["P3_DATASET_GOLD_EXPORT_SCHEMA_V1"] = DATASET_GOLD_EXPORT_SCHEMA_VERSION
    dataset_blueprint_sha256: Literal[
        "66a91e63ca776fc5453e7a56f0b3eaed8e698da23f493e883af47a4f3ed0e036"
    ] = P3_DATASET_BLUEPRINT_SHA256
    annotation_protocol_sha256: Literal[
        "ab753c4b23150e432fd7b37c6e13f41db8754ce83b681f3f011e6b304a1074a5"
    ] = P3_ANNOTATION_PROTOCOL_SHA256
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    split: DatasetSplit
    source_families: tuple[SourceFamilyExport, ...] = Field(min_length=1)
    tasks: tuple[DatasetGoldTaskExport, ...] = Field(min_length=1)
    annotation_version: str = Field(min_length=1)
    gold_version: str = Field(min_length=1)
    final_dataset_created: bool = False
    final_gold_created: bool = False
    engineering_export_status: Literal["PASS"] = "PASS"
    final_gold_status: Literal["BLOCKED_NON_CODE", "FROZEN_HUMAN_GOVERNED"] = "BLOCKED_NON_CODE"
    package_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_package(self) -> "DatasetGoldExportPackage":
        family_by_id = {item.source_family_id: item for item in self.source_families}
        if len(family_by_id) != len(self.source_families):
            raise ValueError("source-family IDs must be unique")
        task_ids = [item.task_id for item in self.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise ValueError("task IDs must be unique")
        for task in self.tasks:
            if (task.dataset_id, task.dataset_version, task.split) != (
                self.dataset_id,
                self.dataset_version,
                self.split,
            ):
                raise ValueError("task dataset identity does not match package")
            family = family_by_id.get(task.source_family_id)
            if family is None or task.task_id not in family.member_task_ids:
                raise ValueError("task is not bound to its declared source family")
            if family.split != task.split or family.task_family != task.task_family:
                raise ValueError("task split/family metadata does not match source family")
        if self.fixture_classification == ExportClassification.NON_FORMAL_ENGINEERING_FIXTURE:
            if self.final_dataset_created or self.final_gold_created:
                raise ValueError("non-formal engineering fixtures cannot claim final dataset/Gold creation")
            if self.final_gold_status != "BLOCKED_NON_CODE":
                raise ValueError("non-formal engineering fixtures must preserve the non-code Gold blocker")
        if self.final_dataset_created or self.final_gold_created:
            if self.fixture_classification != ExportClassification.FROZEN_HUMAN_GOVERNED_DATASET:
                raise ValueError("final creation claims require a human-governed frozen dataset classification")
            if self.split != DatasetSplit.FINAL_HOLDOUT:
                raise ValueError("final creation claims require a final_holdout package")
            if not all(task.governance.lifecycle_status == GoldLifecycleStatus.FROZEN for task in self.tasks):
                raise ValueError("final creation claims require every task Gold to be frozen")
            if self.final_gold_status != "FROZEN_HUMAN_GOVERNED":
                raise ValueError("final Gold status must identify human governance")
        payload = self.model_dump(mode="json", exclude={"package_sha256"})
        if self.package_sha256 != stable_sha256(payload):
            raise ValueError("dataset/Gold export package hash mismatch")
        return self


def stable_pseudonym(*, namespace: str, raw_identifier: str, secret_key: bytes) -> str:
    """Return a stable non-reversible pseudonym without exporting the secret or raw ID."""

    if not namespace.strip() or not raw_identifier.strip():
        raise DatasetExportContractError("pseudonym namespace and raw identifier are required")
    if len(secret_key) < 16:
        raise DatasetExportContractError("pseudonym secret key must be at least 16 bytes")
    digest = hmac.new(secret_key, f"{namespace}:{raw_identifier}".encode("utf-8"), hashlib.sha256).hexdigest()
    safe_namespace = re.sub(r"[^a-z0-9_-]", "-", namespace.casefold()).strip("-") or "id"
    return f"{safe_namespace}-pseudonym-{digest[:24]}"


_FORBIDDEN_PRIVACY_KEYS = {
    "password",
    "secret",
    "token",
    "api_key",
    "authorization",
    "internal_url",
    "local_path",
    "raw_identifier",
}
_INTERNAL_URL = re.compile(
    r"https?://(?:localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|[^/\s]+\.internal)(?:[:/]|$)",
    re.IGNORECASE,
)
_WINDOWS_ABSOLUTE_PATH = re.compile(r"^[A-Za-z]:[\\/]")


def privacy_findings(value: Any, *, path: str = "$") -> list[str]:
    findings: list[str] = []
    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).casefold()
            child_path = f"{path}.{key}"
            if normalized in _FORBIDDEN_PRIVACY_KEYS:
                findings.append(f"FORBIDDEN_KEY:{child_path}")
            findings.extend(privacy_findings(item, path=child_path))
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            findings.extend(privacy_findings(item, path=f"{path}[{index}]"))
    elif isinstance(value, str):
        if _INTERNAL_URL.search(value):
            findings.append(f"INTERNAL_URL:{path}")
        if _WINDOWS_ABSOLUTE_PATH.match(value):
            findings.append(f"LOCAL_PATH:{path}")
        if re.search(r"\b(?:sk|sk-proj)-[A-Za-z0-9_-]{8,}\b", value):
            findings.append(f"SECRET_PATTERN:{path}")
    return findings


def assert_privacy_safe(value: Any) -> None:
    findings = privacy_findings(value)
    if findings:
        raise DatasetExportContractError("privacy/deidentification gate failed: " + ",".join(findings))


def build_source_family_export(**values: Any) -> SourceFamilyExport:
    values = dict(values)
    candidate = SourceFamilyExport.model_construct(family_sha256="0" * 64, **values)
    values["family_sha256"] = stable_sha256(candidate.model_dump(mode="json", exclude={"family_sha256"}))
    return SourceFamilyExport(**values)


def build_task_export(**values: Any) -> DatasetGoldTaskExport:
    values = dict(values)
    evidence_state = values["evidence_state_snapshot"]
    values["evidence_state_sha256"] = stable_sha256(evidence_state)
    candidate = DatasetGoldTaskExport.model_construct(task_export_sha256="0" * 64, **values)
    values["task_export_sha256"] = stable_sha256(
        candidate.model_dump(mode="json", exclude={"task_export_sha256"})
    )
    task = DatasetGoldTaskExport(**values)
    assert_privacy_safe(task)
    return task


def build_dataset_gold_export_package(**values: Any) -> DatasetGoldExportPackage:
    values = dict(values)
    candidate = DatasetGoldExportPackage.model_construct(package_sha256="0" * 64, **values)
    values["package_sha256"] = stable_sha256(candidate.model_dump(mode="json", exclude={"package_sha256"}))
    package = DatasetGoldExportPackage(**values)
    assert_privacy_safe(package)
    return package


def annotation_template() -> dict[str, Any]:
    """Return an unfilled human-governance template, never an automatic label."""

    return {
        "fixture_classification": NON_FORMAL_CLASSIFICATION,
        "annotation_template_version": ANNOTATION_TEMPLATE_VERSION,
        "blind_condition": True,
        "independent_labels": [],
        "minimum_roles": ["TECHNICAL_ANNOTATOR", "AGRONOMY_EXPERT_FOR_HIGH_RISK"],
        "raw_disagreement_preserved": True,
        "expert_review": {"status": "PENDING_NON_CODE", "reviewer_pseudonym": None},
        "adjudication": {"status": "PENDING_NON_CODE", "record_id": None},
        "annotation_version": "PENDING_NON_CODE",
        "annotation_sha256": None,
        "gold_version": "PENDING_NON_CODE",
        "gold_sha256": None,
        "automated_gold_decision": False,
        "automation_role": "NONE",
    }


def c21_gold_template() -> dict[str, Any]:
    return C21GoldTemplate().model_dump(mode="json")


def c22_gold_template() -> dict[str, Any]:
    return C22GoldTemplate().model_dump(mode="json")
