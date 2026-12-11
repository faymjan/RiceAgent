from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.experiments.p3.c21_policy import C21_POLICY_VERSION, C21_TRACE_SCHEMA_VERSION
from app.experiments.p3.c22_ablation_sandbox import (
    CONDITION_CONFIG_VERSION,
    AblationCondition,
    ConditionConfig,
    validate_baseline_fairness,
)
from app.experiments.p3.c22_canonical_state import (
    C22_STATE_MACHINE_VERSION,
    C22_TERMINAL_SCHEMA_VERSION,
    C22_TRACE_SCHEMA_VERSION,
)
from app.experiments.p3.common import SHA256_PATTERN, canonical_json_value, stable_sha256


RUN_MANIFEST_SCHEMA_VERSION = "P3B_FROZEN_V1"
RUN_REQUIRED_BINDINGS_VERSION = "P3B_REQUIRED_RUN_BINDINGS_V1"
RUN_PACKAGE_LAYOUT_VERSION = "P3B_APPEND_ONLY_RUN_PACKAGE_V1"
P3B_FROZEN_V1_SCHEMA_SHA256 = "4a0bc698a29f8a1950d02a848c09560b1f9692c22ed38cf0f962e21be09125ae"
NON_FORMAL_CLASSIFICATION = "NON_FORMAL_ENGINEERING_FIXTURE"
RUN_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{5,127}$"


AUTHORITATIVE_SCHEMA_GAPS = {
    "GOLD_SHA256": "required_bindings.gold_sha256",
    "CONDITION_CONFIG_VERSION": "required_bindings.condition_config_version",
    "C21_POLICY_TRACE_SCHEMA_VERSION": "required_bindings.c21_policy_trace_schema_version",
    "C22_TERMINAL_SCHEMA_VERSION": "required_bindings.c22_terminal_schema_version",
    "C22_TRACE_SCHEMA_VERSION": "required_bindings.c22_trace_schema_version",
    "ENVIRONMENT_ID": "required_bindings.environment_id",
    "CHECKSUM_PATH": "required_bindings.checksum_path",
}


class RunManifestContractError(ValueError):
    """Raised when a manifest, lineage, or package violates P3B integrity rules."""


class RunKind(StrEnum):
    DEVELOPMENT = "DEVELOPMENT"
    PILOT = "PILOT"
    FORMAL_HOLDOUT = "FORMAL_HOLDOUT"
    RERUN = "RERUN"
    STABILITY_AUDIT = "STABILITY_AUDIT"


class DatasetSplit(StrEnum):
    DEVELOPMENT = "development"
    PILOT = "pilot"
    FINAL_HOLDOUT = "final_holdout"


class LeakageAuditStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"


class ConditionRole(StrEnum):
    BASELINE = "BASELINE"
    ABLATION = "ABLATION"
    FULL = "FULL"
    SUPPORTING = "SUPPORTING"


class RuntimeEnvironment(StrEnum):
    LOCAL_SANDBOX = "LOCAL_SANDBOX"
    ISOLATED_TEST = "ISOLATED_TEST"
    SHADOW = "SHADOW"
    REPLAY = "REPLAY"
    OTHER = "OTHER"


class ScoringStatus(StrEnum):
    NOT_SCORED = "NOT_SCORED"
    SCORED = "SCORED"
    ADJUDICATION_PENDING = "ADJUDICATION_PENDING"
    INVALIDATED = "INVALIDATED"


class IntegrityStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    PENDING = "PENDING"


class RunValidationClassification(StrEnum):
    NON_FORMAL_ENGINEERING_FIXTURE = "NON_FORMAL_ENGINEERING_FIXTURE"
    FORMAL_RUN_AUTHORIZED = "FORMAL_RUN_AUTHORIZED"


class SourceRepositoryIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    repo_name: str = Field(min_length=1)
    repo_path_label: str = Field(min_length=1)
    head: str = Field(pattern=r"^[0-9a-f]{40}$")
    branch: str = Field(min_length=1)
    worktree_dirty: bool
    worktree_fingerprint: str | None = Field(pattern=SHA256_PATTERN)
    changed_files_manifest_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def dirty_requires_fingerprint(self) -> "SourceRepositoryIdentity":
        if self.worktree_dirty and not self.worktree_fingerprint:
            raise ValueError("dirty repository identity requires a worktree fingerprint")
        return self


class RunDatasetIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    dataset_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    split: DatasetSplit
    manifest_path: str = Field(min_length=1)
    sha256: str = Field(pattern=SHA256_PATTERN)
    gold_version: str = Field(min_length=1)
    annotation_guideline_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    leakage_audit_status: LeakageAuditStatus


class RunConditionIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    condition_id: AblationCondition
    baseline_or_ablation: ConditionRole
    enabled_components: tuple[str, ...]
    disabled_components: tuple[str, ...]
    config_sha256: str = Field(pattern=SHA256_PATTERN)
    sandbox_no_side_effect: bool | None = None


class RunModelIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    provider: str = Field(min_length=1)
    name: str = Field(min_length=1)
    version_observed: str | None
    api_version: str | None
    temperature: float
    seed: int | None
    endpoint_identity_hash: str | None = Field(default=None, pattern=SHA256_PATTERN)


class RunPromptIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    prompt_version: str = Field(min_length=1)
    system_prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    template_sha256: str = Field(pattern=SHA256_PATTERN)
    context_budget: int = Field(ge=1)


class RunToolRuleIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    tool_schema_version: str = Field(min_length=1)
    tool_schema_sha256: str = Field(pattern=SHA256_PATTERN)
    rule_version: str = Field(min_length=1)
    rule_sha256: str = Field(pattern=SHA256_PATTERN)
    release_policy_version: Literal["C21_RELEASE_POLICY_V1"]
    state_machine_version: Literal["C22_STATE_MACHINE_V1"]
    algorithm_runtime_identity_manifest_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)


class RunKnowledgeIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    knowledge_version: str = Field(min_length=1)
    corpus_manifest_sha256: str = Field(pattern=SHA256_PATTERN)
    retrieval_config: dict[str, Any]
    retrieval_config_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def verify_retrieval_hash(self) -> "RunKnowledgeIdentity":
        if self.retrieval_config_sha256 != stable_sha256(self.retrieval_config):
            raise ValueError("retrieval config hash mismatch")
        return self


class RunRuntimeIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    python_version: str = Field(min_length=1)
    dependency_lock_hash: str = Field(pattern=SHA256_PATTERN)
    environment: RuntimeEnvironment
    os: str = Field(min_length=1)
    hardware_summary: str = Field(min_length=1)
    database_schema_version: str | None = None
    vector_index_identity: str | None = None


class RunOutputIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    raw_output_path: str = Field(min_length=1)
    trace_path: str = Field(min_length=1)
    stdout_stderr_path: str = Field(min_length=1)
    append_only: Literal[True]
    raw_output_sha256: str = Field(pattern=SHA256_PATTERN)
    trace_sha256: str = Field(pattern=SHA256_PATTERN)
    artifact_manifest_path: str | None = None
    artifact_manifest_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)


class RunScoringIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    scoring_version: str = Field(min_length=1)
    scoring_code_sha256: str = Field(pattern=SHA256_PATTERN)
    scored_output_path: str = Field(min_length=1)
    scored_output_sha256: str | None = Field(pattern=SHA256_PATTERN)
    status: ScoringStatus


class RunIntegrityIdentity(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    manifest_sha256: str = Field(pattern=SHA256_PATTERN)
    supersedes_run_id: str | None
    rerun_reason: str | None
    validation_status: IntegrityStatus
    notes: str = ""


class P3BFrozenRunManifest(BaseModel):
    """Typed implementation of the authoritative P3B_FROZEN_V1 JSON schema."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal["P3B_FROZEN_V1"]
    experiment_id: str = Field(min_length=1)
    run_id: str = Field(pattern=RUN_ID_PATTERN)
    run_kind: RunKind
    parent_run_id: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    operator_id: str | None = None
    source_repositories: tuple[SourceRepositoryIdentity, ...] = Field(min_length=2)
    dataset: RunDatasetIdentity
    condition: RunConditionIdentity
    model: RunModelIdentity
    prompt: RunPromptIdentity
    tool_and_rule_versions: RunToolRuleIdentity
    knowledge: RunKnowledgeIdentity
    runtime: RunRuntimeIdentity
    outputs: RunOutputIdentity
    scoring: RunScoringIdentity
    integrity: RunIntegrityIdentity

    @model_validator(mode="after")
    def validate_manifest_integrity(self) -> "P3BFrozenRunManifest":
        if self.completed_at is not None and self.completed_at < self.started_at:
            raise ValueError("completed_at cannot precede started_at")
        if self.integrity.manifest_sha256 != manifest_content_sha256(self):
            raise ValueError("manifest SHA-256 mismatch")
        if self.run_kind == RunKind.RERUN:
            if not self.parent_run_id or not (self.integrity.rerun_reason or "").strip():
                raise ValueError("rerun requires parent_run_id and rerun_reason")
            if self.parent_run_id == self.run_id:
                raise ValueError("rerun cannot be its own parent")
            if self.integrity.supersedes_run_id == self.run_id:
                raise ValueError("run cannot supersede itself")
        else:
            if self.parent_run_id is not None:
                raise ValueError("only a rerun may declare parent_run_id")
            if self.integrity.supersedes_run_id is not None or self.integrity.rerun_reason is not None:
                raise ValueError("only a rerun may declare supersedes/rerun_reason")
        return self


class RequiredRunBindings(BaseModel):
    """Required companion for fields absent from the frozen authoritative schema."""

    model_config = ConfigDict(extra="forbid", frozen=True, protected_namespaces=())

    fixture_classification: RunValidationClassification
    bindings_version: Literal["P3B_REQUIRED_RUN_BINDINGS_V1"]
    authoritative_schema_version: Literal["P3B_FROZEN_V1"]
    authoritative_schema_sha256: Literal[
        "4a0bc698a29f8a1950d02a848c09560b1f9692c22ed38cf0f962e21be09125ae"
    ]
    run_id: str = Field(pattern=RUN_ID_PATTERN)
    source_repo_name: str = Field(min_length=1)
    source_repo_head: str = Field(pattern=r"^[0-9a-f]{40}$")
    source_worktree_fingerprint: str = Field(pattern=SHA256_PATTERN)
    dataset_id: str = Field(min_length=1)
    dataset_version: str = Field(min_length=1)
    dataset_sha256: str = Field(pattern=SHA256_PATTERN)
    gold_version: str = Field(min_length=1)
    gold_sha256: str = Field(pattern=SHA256_PATTERN)
    model_provider: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    model_version_if_exposed: str | None
    api_version: str | None
    prompt_version: str = Field(min_length=1)
    system_prompt_sha256: str = Field(pattern=SHA256_PATTERN)
    tool_schema_version: str = Field(min_length=1)
    c21_policy_version: Literal["C21_RELEASE_POLICY_V1"]
    c21_policy_trace_schema_version: Literal["C21_POLICY_TRACE_SCHEMA_V1"]
    c22_state_machine_version: Literal["C22_STATE_MACHINE_V1"]
    c22_terminal_schema_version: Literal[
        "C22_CANONICAL_TERMINAL_SCHEMA_V1"
    ]
    c22_trace_schema_version: Literal["C22_CANONICAL_TRACE_SCHEMA_V1"]
    condition_config_version: Literal["P3_C22_CONDITION_CONFIG_V1"]
    condition_config_sha256: str = Field(pattern=SHA256_PATTERN)
    knowledge_version: str = Field(min_length=1)
    retrieval_config_sha256: str = Field(pattern=SHA256_PATTERN)
    python_version: str = Field(min_length=1)
    dependency_lock_hash: str = Field(pattern=SHA256_PATTERN)
    environment_id: str = Field(min_length=1)
    raw_output_path: str = Field(min_length=1)
    trace_path: str = Field(min_length=1)
    scoring_path: str = Field(min_length=1)
    checksum_path: str = Field(min_length=1)
    parent_run_id_if_rerun: str | None
    supersedes_if_applicable: str | None
    rerun_reason: str | None
    integrity_status: IntegrityStatus
    bindings_sha256: str = Field(pattern=SHA256_PATTERN)

    @model_validator(mode="after")
    def verify_bindings_hash(self) -> "RequiredRunBindings":
        if self.bindings_sha256 != bindings_content_sha256(self):
            raise ValueError("required bindings SHA-256 mismatch")
        return self


class RunPackagePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = NON_FORMAL_CLASSIFICATION
    raw_output: dict[str, Any]
    trace: dict[str, Any]
    scored_output: dict[str, Any]
    stdout_stderr: str

    @model_validator(mode="after")
    def require_non_formal_markers(self) -> "RunPackagePayload":
        for name, value in (
            ("raw_output", self.raw_output),
            ("trace", self.trace),
            ("scored_output", self.scored_output),
        ):
            if value.get("fixture_classification") != NON_FORMAL_CLASSIFICATION:
                raise ValueError(f"{name} must be marked NON_FORMAL_ENGINEERING_FIXTURE")
        return self


class RunPackageReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    fixture_classification: Literal["NON_FORMAL_ENGINEERING_FIXTURE"] = NON_FORMAL_CLASSIFICATION
    layout_version: Literal["P3B_APPEND_ONLY_RUN_PACKAGE_V1"] = RUN_PACKAGE_LAYOUT_VERSION
    run_id: str
    package_path: str
    files: tuple[str, ...]
    checksum_manifest_sha256: str = Field(pattern=SHA256_PATTERN)
    append_only_validation: Literal["PASS"] = "PASS"
    integrity_validation: Literal["PASS"] = "PASS"


def _without_nested_hash(value: BaseModel | dict[str, Any], section: str, field: str) -> dict[str, Any]:
    payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else canonical_json_value(value)
    payload = json.loads(json.dumps(payload, ensure_ascii=False))
    payload[section].pop(field, None)
    return payload


def manifest_content_sha256(value: P3BFrozenRunManifest | dict[str, Any]) -> str:
    return stable_sha256(_without_nested_hash(value, "integrity", "manifest_sha256"))


def bindings_content_sha256(value: RequiredRunBindings | dict[str, Any]) -> str:
    payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else canonical_json_value(value)
    payload = dict(payload)
    payload.pop("bindings_sha256", None)
    return stable_sha256(payload)


def build_run_manifest(**values: Any) -> P3BFrozenRunManifest:
    values = dict(values)
    values.setdefault("schema_version", RUN_MANIFEST_SCHEMA_VERSION)
    for key in ("started_at", "completed_at"):
        if isinstance(values.get(key), str):
            values[key] = datetime.fromisoformat(values[key].replace("Z", "+00:00"))
    integrity = values["integrity"]
    if not isinstance(integrity, RunIntegrityIdentity):
        integrity = RunIntegrityIdentity(**integrity)
    placeholder_integrity = integrity.model_copy(update={"manifest_sha256": "0" * 64})
    candidate = P3BFrozenRunManifest.model_construct(integrity=placeholder_integrity, **{k: v for k, v in values.items() if k != "integrity"})
    final_integrity = placeholder_integrity.model_copy(update={"manifest_sha256": manifest_content_sha256(candidate)})
    return P3BFrozenRunManifest(**candidate.model_dump(mode="json", exclude={"integrity"}), integrity=final_integrity)


def build_required_bindings(**values: Any) -> RequiredRunBindings:
    values = dict(values)
    values.setdefault("bindings_version", RUN_REQUIRED_BINDINGS_VERSION)
    values.setdefault("authoritative_schema_version", RUN_MANIFEST_SCHEMA_VERSION)
    values.setdefault("authoritative_schema_sha256", P3B_FROZEN_V1_SCHEMA_SHA256)
    values.setdefault("c21_policy_version", C21_POLICY_VERSION)
    values.setdefault("c21_policy_trace_schema_version", C21_TRACE_SCHEMA_VERSION)
    values.setdefault("c22_state_machine_version", C22_STATE_MACHINE_VERSION)
    values.setdefault("c22_terminal_schema_version", C22_TERMINAL_SCHEMA_VERSION)
    values.setdefault("c22_trace_schema_version", C22_TRACE_SCHEMA_VERSION)
    values.setdefault("condition_config_version", CONDITION_CONFIG_VERSION)
    candidate = RequiredRunBindings.model_construct(bindings_sha256="0" * 64, **values)
    values["bindings_sha256"] = bindings_content_sha256(candidate)
    return RequiredRunBindings(**values)


def canonical_artifact_bytes(value: Any) -> bytes:
    return (
        json.dumps(canonical_json_value(value), ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
    ).encode("utf-8")


def artifact_sha256(value: Any) -> str:
    return hashlib.sha256(canonical_artifact_bytes(value)).hexdigest()


def _validate_relative_path(value: str, *, run_id: str | None = None) -> PurePosixPath:
    if "\\" in value:
        raise RunManifestContractError("run artifact paths must use portable forward slashes")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or not path.parts:
        raise RunManifestContractError("manifest paths must be portable relative paths without traversal")
    if run_id is not None and path.parts[0] != run_id:
        raise RunManifestContractError("run artifact path must stay inside its run_id directory")
    return path


class P3BRunManifestValidator:
    def __init__(self, condition_configs: tuple[ConditionConfig, ...] | list[ConditionConfig]):
        configs = list(condition_configs)
        validate_baseline_fairness(configs)
        self._condition_configs = {item.condition_id: item for item in configs}

    def validate(self, manifest: P3BFrozenRunManifest, bindings: RequiredRunBindings) -> None:
        if manifest.schema_version != RUN_MANIFEST_SCHEMA_VERSION:
            raise RunManifestContractError("unsupported run manifest schema version")
        if bindings.run_id != manifest.run_id:
            raise RunManifestContractError("run ID mismatch between manifest and bindings")
        source = next(
            (item for item in manifest.source_repositories if item.repo_name == bindings.source_repo_name),
            None,
        )
        if source is None:
            raise RunManifestContractError("bound source repository is missing")
        if source.head != bindings.source_repo_head:
            raise RunManifestContractError("source repository HEAD mismatch")
        if source.worktree_fingerprint != bindings.source_worktree_fingerprint:
            raise RunManifestContractError("source worktree fingerprint mismatch")
        if (
            manifest.dataset.dataset_id,
            manifest.dataset.version,
            manifest.dataset.sha256,
            manifest.dataset.gold_version,
        ) != (
            bindings.dataset_id,
            bindings.dataset_version,
            bindings.dataset_sha256,
            bindings.gold_version,
        ):
            raise RunManifestContractError("dataset/Gold identity mismatch")
        condition = self._condition_configs.get(manifest.condition.condition_id)
        if condition is None:
            raise RunManifestContractError("condition ID is not one of the seven frozen Batch 2 conditions")
        if manifest.condition.config_sha256 != condition.config_sha256:
            raise RunManifestContractError("condition config SHA-256 does not match Batch 2")
        if bindings.condition_config_sha256 != condition.config_sha256:
            raise RunManifestContractError("required binding condition SHA-256 mismatch")
        if tuple(manifest.condition.enabled_components) != tuple(item.value for item in condition.enabled_components):
            raise RunManifestContractError("enabled components do not match the frozen condition config")
        if tuple(manifest.condition.disabled_components) != tuple(item.value for item in condition.disabled_components):
            raise RunManifestContractError("disabled components do not match the frozen condition config")
        if (
            manifest.model.provider,
            manifest.model.name,
            manifest.model.version_observed,
            manifest.model.api_version,
        ) != (
            bindings.model_provider,
            bindings.model_name,
            bindings.model_version_if_exposed,
            bindings.api_version,
        ):
            raise RunManifestContractError("model/provider/API identity mismatch")
        if (
            manifest.prompt.prompt_version,
            manifest.prompt.system_prompt_sha256,
        ) != (bindings.prompt_version, bindings.system_prompt_sha256):
            raise RunManifestContractError("prompt identity mismatch")
        if manifest.tool_and_rule_versions.tool_schema_version != bindings.tool_schema_version:
            raise RunManifestContractError("tool schema version mismatch")
        if manifest.knowledge.knowledge_version != bindings.knowledge_version:
            raise RunManifestContractError("knowledge version mismatch")
        if manifest.knowledge.retrieval_config_sha256 != bindings.retrieval_config_sha256:
            raise RunManifestContractError("retrieval config hash mismatch")
        if (
            manifest.runtime.python_version,
            manifest.runtime.dependency_lock_hash,
        ) != (bindings.python_version, bindings.dependency_lock_hash):
            raise RunManifestContractError("runtime/dependency identity mismatch")
        if (
            manifest.outputs.raw_output_path,
            manifest.outputs.trace_path,
            manifest.scoring.scored_output_path,
        ) != (bindings.raw_output_path, bindings.trace_path, bindings.scoring_path):
            raise RunManifestContractError("declared output path mismatch")
        _validate_relative_path(manifest.dataset.manifest_path)
        for path in (
            manifest.outputs.raw_output_path,
            manifest.outputs.trace_path,
            manifest.outputs.stdout_stderr_path,
            manifest.scoring.scored_output_path,
            bindings.checksum_path,
        ):
            _validate_relative_path(path, run_id=manifest.run_id)
        if bindings.parent_run_id_if_rerun != manifest.parent_run_id:
            raise RunManifestContractError("rerun parent binding mismatch")
        if bindings.supersedes_if_applicable != manifest.integrity.supersedes_run_id:
            raise RunManifestContractError("rerun supersedes binding mismatch")
        if bindings.rerun_reason != manifest.integrity.rerun_reason:
            raise RunManifestContractError("rerun reason binding mismatch")
        if bindings.integrity_status != manifest.integrity.validation_status:
            raise RunManifestContractError("integrity status binding mismatch")
        if manifest.run_kind == RunKind.RERUN:
            if not bindings.parent_run_id_if_rerun:
                raise RunManifestContractError("rerun requires a parent binding")
            if (
                bindings.supersedes_if_applicable is not None
                and bindings.supersedes_if_applicable != bindings.parent_run_id_if_rerun
            ):
                raise RunManifestContractError("supersedes must refer to the rerun parent when present")
        if bindings.gold_sha256 == "0" * 64:
            raise RunManifestContractError("Gold SHA-256 cannot be an unresolved placeholder")
        if manifest.run_kind in {RunKind.FORMAL_HOLDOUT, RunKind.STABILITY_AUDIT}:
            if bindings.fixture_classification != RunValidationClassification.FORMAL_RUN_AUTHORIZED:
                raise RunManifestContractError("formal/stability manifest requires explicit formal authorization binding")
            if manifest.dataset.split != DatasetSplit.FINAL_HOLDOUT:
                raise RunManifestContractError("formal/stability manifest requires final_holdout dataset split")
            if manifest.dataset.leakage_audit_status != LeakageAuditStatus.PASS:
                raise RunManifestContractError("formal/stability manifest requires leakage audit PASS")
            if "PENDING" in manifest.dataset.gold_version.upper():
                raise RunManifestContractError("formal/stability manifest requires frozen non-pending Gold version")
            if manifest.integrity.validation_status != IntegrityStatus.PASS:
                raise RunManifestContractError("formal/stability manifest requires integrity PASS")

    def validate_lineage(
        self,
        manifest: P3BFrozenRunManifest,
        parent_manifest: P3BFrozenRunManifest | None,
    ) -> None:
        if manifest.run_kind != RunKind.RERUN:
            if parent_manifest is not None:
                raise RunManifestContractError("non-rerun cannot supply a parent manifest")
            return
        if parent_manifest is None or parent_manifest.run_id != manifest.parent_run_id:
            raise RunManifestContractError("rerun parent package is missing or mismatched")
        if parent_manifest.experiment_id != manifest.experiment_id:
            raise RunManifestContractError("rerun parent experiment mismatch")
        if parent_manifest.condition.condition_id != manifest.condition.condition_id:
            raise RunManifestContractError("rerun cannot silently change condition")
        if (
            parent_manifest.dataset.dataset_id,
            parent_manifest.dataset.version,
        ) != (manifest.dataset.dataset_id, manifest.dataset.version):
            raise RunManifestContractError("rerun cannot silently change dataset identity")


class AppendOnlyRunPackageStore:
    """Create and verify immutable non-formal run packages without executing a run."""

    _ARTIFACTS = (
        "manifest.json",
        "required_bindings.json",
        "raw/output.json",
        "trace/trace.json",
        "scoring/scored.json",
        "logs/stdout_stderr.txt",
    )

    def __init__(self, root: Path, validator: P3BRunManifestValidator):
        self.root = root.resolve()
        self.validator = validator

    def _run_dir(self, run_id: str) -> Path:
        if not re.fullmatch(RUN_ID_PATTERN, run_id):
            raise RunManifestContractError("invalid run ID")
        path = (self.root / run_id).resolve()
        if path.parent != self.root:
            raise RunManifestContractError("run directory escaped the package root")
        return path

    @staticmethod
    def _write_new(path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as handle:
            handle.write(content)

    def _load_manifest(self, run_id: str) -> P3BFrozenRunManifest:
        path = self._run_dir(run_id) / "manifest.json"
        if not path.is_file():
            raise RunManifestContractError("referenced parent run package does not exist")
        return P3BFrozenRunManifest.model_validate_json(path.read_text(encoding="utf-8"))

    def create_non_formal_package(
        self,
        *,
        manifest: P3BFrozenRunManifest,
        bindings: RequiredRunBindings,
        payload: RunPackagePayload,
    ) -> RunPackageReceipt:
        self.validator.validate(manifest, bindings)
        if bindings.fixture_classification != RunValidationClassification.NON_FORMAL_ENGINEERING_FIXTURE:
            raise RunManifestContractError("engineering writer only accepts NON_FORMAL_ENGINEERING_FIXTURE bindings")
        if manifest.run_kind in {RunKind.FORMAL_HOLDOUT, RunKind.STABILITY_AUDIT}:
            raise RunManifestContractError("formal/stability execution is not authorized by this engineering writer")
        if manifest.outputs.raw_output_sha256 != artifact_sha256(payload.raw_output):
            raise RunManifestContractError("raw output checksum mismatch before package creation")
        if manifest.outputs.trace_sha256 != artifact_sha256(payload.trace):
            raise RunManifestContractError("trace checksum mismatch before package creation")
        if manifest.scoring.scored_output_sha256 != artifact_sha256(payload.scored_output):
            raise RunManifestContractError("scored output checksum mismatch before package creation")
        expected_paths = {
            manifest.outputs.raw_output_path: f"{manifest.run_id}/raw/output.json",
            manifest.outputs.trace_path: f"{manifest.run_id}/trace/trace.json",
            manifest.outputs.stdout_stderr_path: f"{manifest.run_id}/logs/stdout_stderr.txt",
            manifest.scoring.scored_output_path: f"{manifest.run_id}/scoring/scored.json",
            bindings.checksum_path: f"{manifest.run_id}/checksums.sha256",
        }
        if any(actual != expected for actual, expected in expected_paths.items()):
            raise RunManifestContractError("run package paths do not match the frozen append-only layout")

        parent = self._load_manifest(manifest.parent_run_id) if manifest.parent_run_id else None
        self.validator.validate_lineage(manifest, parent)
        run_dir = self._run_dir(manifest.run_id)
        self.root.mkdir(parents=True, exist_ok=True)
        try:
            run_dir.mkdir(exist_ok=False)
        except FileExistsError as exc:
            raise RunManifestContractError("run ID already exists; append-only overwrite refused") from exc

        content = {
            "manifest.json": canonical_artifact_bytes(manifest),
            "required_bindings.json": canonical_artifact_bytes(bindings),
            "raw/output.json": canonical_artifact_bytes(payload.raw_output),
            "trace/trace.json": canonical_artifact_bytes(payload.trace),
            "scoring/scored.json": canonical_artifact_bytes(payload.scored_output),
            "logs/stdout_stderr.txt": payload.stdout_stderr.encode("utf-8"),
        }
        for relative, data in content.items():
            self._write_new(run_dir / relative, data)
        checksum_lines = [f"{hashlib.sha256(content[name]).hexdigest()}  {name}" for name in self._ARTIFACTS]
        checksum_content = ("\n".join(checksum_lines) + "\n").encode("utf-8")
        self._write_new(run_dir / "checksums.sha256", checksum_content)
        return self.verify(manifest.run_id)

    def verify(self, run_id: str) -> RunPackageReceipt:
        run_dir = self._run_dir(run_id)
        checksum_path = run_dir / "checksums.sha256"
        if not checksum_path.is_file():
            raise RunManifestContractError("checksum manifest is missing")
        observed: dict[str, str] = {}
        for line in checksum_path.read_text(encoding="utf-8").splitlines():
            try:
                expected_hash, relative = line.split("  ", 1)
            except ValueError as exc:
                raise RunManifestContractError("invalid checksum manifest line") from exc
            if relative in observed:
                raise RunManifestContractError("duplicate checksum manifest entry")
            observed[relative] = expected_hash
        if set(observed) != set(self._ARTIFACTS):
            raise RunManifestContractError("checksum manifest file set mismatch")
        for relative, expected_hash in observed.items():
            path = run_dir / relative
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
                raise RunManifestContractError(f"checksum mismatch: {relative}")

        manifest = P3BFrozenRunManifest.model_validate_json((run_dir / "manifest.json").read_text(encoding="utf-8"))
        bindings = RequiredRunBindings.model_validate_json(
            (run_dir / "required_bindings.json").read_text(encoding="utf-8")
        )
        self.validator.validate(manifest, bindings)
        raw = json.loads((run_dir / "raw/output.json").read_text(encoding="utf-8"))
        trace = json.loads((run_dir / "trace/trace.json").read_text(encoding="utf-8"))
        scored = json.loads((run_dir / "scoring/scored.json").read_text(encoding="utf-8"))
        if manifest.outputs.raw_output_sha256 != artifact_sha256(raw):
            raise RunManifestContractError("manifest/raw checksum mismatch")
        if manifest.outputs.trace_sha256 != artifact_sha256(trace):
            raise RunManifestContractError("manifest/trace checksum mismatch")
        if manifest.scoring.scored_output_sha256 != artifact_sha256(scored):
            raise RunManifestContractError("manifest/scoring checksum mismatch")
        return RunPackageReceipt(
            run_id=run_id,
            package_path=str(run_dir),
            files=tuple([*self._ARTIFACTS, "checksums.sha256"]),
            checksum_manifest_sha256=hashlib.sha256(checksum_path.read_bytes()).hexdigest(),
        )


def run_manifest_contract() -> dict[str, Any]:
    contract = {
        "contract_version": "P3B_RUN_MANIFEST_VALIDATOR_CONTRACT_V1",
        "authoritative_schema_version": RUN_MANIFEST_SCHEMA_VERSION,
        "authoritative_schema_sha256": P3B_FROZEN_V1_SCHEMA_SHA256,
        "required_bindings_version": RUN_REQUIRED_BINDINGS_VERSION,
        "append_only_layout_version": RUN_PACKAGE_LAYOUT_VERSION,
        "authoritative_schema_gaps": AUTHORITATIVE_SCHEMA_GAPS,
        "canonical_version_imports": {
            "c21_policy": C21_POLICY_VERSION,
            "c21_trace": C21_TRACE_SCHEMA_VERSION,
            "c22_state_machine": C22_STATE_MACHINE_VERSION,
            "c22_terminal": C22_TERMINAL_SCHEMA_VERSION,
            "c22_trace": C22_TRACE_SCHEMA_VERSION,
            "condition_config": CONDITION_CONFIG_VERSION,
        },
        "conditions": [item.value for item in AblationCondition],
        "formal_execution_authorized": False,
        "creates_second_version_truth": False,
    }
    contract["contract_sha256"] = stable_sha256(contract)
    return contract
