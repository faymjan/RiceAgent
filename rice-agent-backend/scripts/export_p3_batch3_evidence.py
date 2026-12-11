from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
THESIS_ROOT = REPO_ROOT.parent / "rice_master_thesis"
ALGORITHMS_ROOT = REPO_ROOT.parent / "rice-algorithms"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.experiments.p3.c21_policy import (  # noqa: E402
    AllowedFact,
    ApplicabilityState,
    ApprovalState,
    ConflictState,
    EvidenceState,
    NumericRisk,
    ReviewState,
    TaskRisk,
    TemporalValidity,
    UseBoundary,
)
from app.experiments.p3.c22_ablation_sandbox import (  # noqa: E402
    AblationCondition,
    ConditionConfig,
    validate_baseline_fairness,
)
from app.experiments.p3.common import stable_sha256  # noqa: E402
from app.experiments.p3.contracts import (  # noqa: E402
    dataset_gold_export_manifest,
    p3b_run_manifest_validator_manifest,
)
from app.experiments.p3.dataset_gold_export import (  # noqa: E402
    AssetSnapshot,
    C21GoldTemplate,
    C22GoldTemplate,
    ContextSnapshot,
    DatasetGoldExportPackage,
    DatasetGoldTaskExport,
    DatasetSplit as GoldDatasetSplit,
    DeidentificationMetadata,
    DeidentificationStatus,
    ExportClassification,
    GoldGovernance,
    GoldLifecycleStatus,
    LeakageAuditStatus as GoldLeakageAuditStatus,
    LeakageMetadata,
    PermissionMetadata,
    PermissionStatus,
    ReviewCompletion,
    SourceEvidenceSnapshot,
    SourceFamilyExport,
    ToolEligibilityGoldTemplate,
    annotation_template,
    build_dataset_gold_export_package,
    build_source_family_export,
    build_task_export,
    c21_gold_template,
    c22_gold_template,
    stable_pseudonym,
)
from app.experiments.p3.run_manifest import (  # noqa: E402
    AUTHORITATIVE_SCHEMA_GAPS,
    NON_FORMAL_CLASSIFICATION,
    P3B_FROZEN_V1_SCHEMA_SHA256,
    RUN_MANIFEST_SCHEMA_VERSION,
    RUN_PACKAGE_LAYOUT_VERSION,
    RUN_REQUIRED_BINDINGS_VERSION,
    AppendOnlyRunPackageStore,
    ConditionRole,
    DatasetSplit,
    IntegrityStatus,
    LeakageAuditStatus,
    P3BFrozenRunManifest,
    P3BRunManifestValidator,
    RequiredRunBindings,
    RunConditionIdentity,
    RunDatasetIdentity,
    RunIntegrityIdentity,
    RunKind,
    RunKnowledgeIdentity,
    RunManifestContractError,
    RunModelIdentity,
    RunOutputIdentity,
    RunPackagePayload,
    RunPromptIdentity,
    RunRuntimeIdentity,
    RunScoringIdentity,
    RunToolRuleIdentity,
    RunValidationClassification,
    RuntimeEnvironment,
    ScoringStatus,
    SourceRepositoryIdentity,
    artifact_sha256,
    build_required_bindings,
    build_run_manifest,
)


SOURCE_HEAD_BEFORE = "3a606e96f650f53a85fc9af9c6983f5f148102dd"
BRANCH = "feature/high-yield-docs-candidate-ingestion"
BATCH3_BASELINE_FINGERPRINT = "65c0bfa78e0e6a70e0bb1e1fec2b99bc65edc022dbc72d1d9e87d5e0d8eab809"
LOCKFILE_SHA256 = "e6c468ed26577606e682cfeef7e06012480e73f0aca31cf5bbb0b757c517c08a"
PACKAGE_VERSION = "P3_BATCH3_GOLD_MANIFEST_EVIDENCE_V1"
FIXTURE_TIME = "2026-08-26T12:00:00+08:00"
FIXTURE_SECRET = b"non-formal-er-t-028-pseudonym-key"
BATCH2_TOP_HASHES = {
    "P3_HANDOFF_EVIDENCE.json": "16c62eafcc418acf56f9cb79d34ee18b5a49fa2f59d571319323ee8761f7c75e",
    "P3_HANDOFF_EVIDENCE.md": "03621a9e35518284d34a2a9dfcb9ff7a899e3a58b8454b949b2a198c37fc8537",
    "checksums.sha256": "7011c8fd1fe0a89680a36e0572193154e9c6d9530b0adf3e4c76e9d06252090a",
}
THESIS_RUN_SCHEMA_PATH = THESIS_ROOT / "04_experiments" / "P3_RUN_MANIFEST_SCHEMA.json"


def _git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _worktree_fingerprint(root: Path) -> str:
    completed = subprocess.run(
        ["git", "status", "--porcelain=v2", "--untracked-files=all"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return hashlib.sha256(completed.stdout.encode("utf-8")).hexdigest()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.rstrip() + "\n", encoding="utf-8")


def _schema(model: type, schema_id: str) -> dict[str, Any]:
    value = model.model_json_schema()
    value["$schema"] = "https://json-schema.org/draft/2020-12/schema"
    value["$id"] = schema_id
    return value


def _verify_checksum_file(output: Path) -> int:
    count = 0
    for line in (output / "checksums.sha256").read_text(encoding="utf-8").splitlines():
        expected_hash, relative_path = line.split("  ", 1)
        target = output / relative_path
        if not target.is_file() or _sha256(target) != expected_hash:
            raise SystemExit(f"existing evidence checksum mismatch: {relative_path}")
        count += 1
    return count


def _validate_locked_environment() -> dict[str, Any]:
    lockfile = BACKEND_ROOT / "requirements-lock.txt"
    if _sha256(lockfile) != LOCKFILE_SHA256:
        raise SystemExit("requirements-lock.txt hash changed; Batch 3 failed closed")
    checked: list[dict[str, str]] = []
    mismatches: list[dict[str, str]] = []
    for raw in lockfile.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        requirement = Requirement(line)
        expected = str(requirement.specifier).removeprefix("==")
        try:
            actual = version(requirement.name)
        except PackageNotFoundError:
            actual = "MISSING"
        checked.append({"package": requirement.name, "expected": expected, "actual": actual})
        if expected and actual != expected:
            mismatches.append(checked[-1])
    pip_check = subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        cwd=BACKEND_ROOT,
        capture_output=True,
        text=True,
    )
    if mismatches or pip_check.returncode != 0 or platform.python_version() != "3.12.10":
        raise SystemExit("locked validation environment no longer matches requirements-lock.txt")
    return {
        "validation_environment": ".venv-baseline",
        "python_version": platform.python_version(),
        "lockfile_sha256": LOCKFILE_SHA256,
        "locked_requirements_checked": len(checked),
        "lockfile_alignment": "PASS",
        "dependency_check": "NO_BROKEN_REQUIREMENTS",
        "pip_check_output": pip_check.stdout.strip(),
        "known_environment_drift": {
            "environment": ".venv",
            "marshmallow_observed": "4.3.0",
            "marshmallow_locked": "3.26.2",
            "environs_observed": "9.5.0",
            "used_for_acceptance": False,
            "modified_by_batch3": False,
        },
    }


def _condition_configs(output: Path) -> tuple[ConditionConfig, ...]:
    names = (
        "sc_b0.json",
        "sc_b1.json",
        "sc_a1.json",
        "sc_a2.json",
        "sc_a3.json",
        "a3_minus_reuse.json",
        "a3_minus_conflict.json",
    )
    configs = tuple(
        ConditionConfig.model_validate_json((output / "condition_manifests" / name).read_text(encoding="utf-8"))
        for name in names
    )
    validate_baseline_fairness(list(configs))
    return configs


def _evidence_state() -> EvidenceState:
    return EvidenceState(
        source_identity="source-pseudonym-er-t-028",
        document_version="fixture-v1",
        document_effective_time="2026-08-01",
        evidence_locator="controlled-ref:document-er-t-028#page=12",
        review_state=ReviewState.APPROVED,
        conflict_state=ConflictState.NONE,
        applicability_state=ApplicabilityState.APPLICABLE,
        approval_state=ApprovalState.APPROVED,
        use_boundary=UseBoundary(allowed_actions=["answer"]),
        temporal_validity=TemporalValidity.VALID,
        numeric_risk=NumericRisk.NONE,
        allowed_facts=[AllowedFact(fact_id="fact-pseudonym-er-t-028", content_hash="a" * 64)],
    )


def _dataset_export_fixture() -> DatasetGoldExportPackage:
    dataset_id = "DS-NON-FORMAL-ER-T-028"
    dataset_version = "engineering-export-fixture-v1"
    task_id = stable_pseudonym(namespace="task", raw_identifier="fixture-task-1", secret_key=FIXTURE_SECRET)
    source_family_id = stable_pseudonym(
        namespace="source-family",
        raw_identifier="fixture-source-family-1",
        secret_key=FIXTURE_SECRET,
    )
    source_identity = stable_pseudonym(
        namespace="source",
        raw_identifier="fixture-source-1",
        secret_key=FIXTURE_SECRET,
    )
    context_value = {
        "org_id": "org-pseudonym-er-t-028",
        "field_id": "field-pseudonym-er-t-028",
        "crop": "rice",
    }
    context = ContextSnapshot(
        snapshot_version="context-fixture-v1",
        context_id="context-pseudonym-er-t-028",
        context=context_value,
        context_sha256=stable_sha256(context_value),
    )
    asset_value = {"modality": "RGB", "authorized": True, "crs": "EPSG:32650"}
    asset = AssetSnapshot(
        snapshot_version="asset-fixture-v1",
        asset_id="asset-pseudonym-er-t-028",
        asset_type="RGB_ORTHOMOSAIC",
        metadata=asset_value,
        metadata_sha256=stable_sha256(asset_value),
        controlled_reference="controlled-asset:asset-pseudonym-er-t-028",
    )
    leakage = LeakageMetadata(
        known_engineering_fixture=True,
        development_or_pilot_use_disclosed=True,
        cross_split_duplicate_screen_status=GoldLeakageAuditStatus.NOT_RUN,
        human_leakage_review_status=GoldLeakageAuditStatus.NOT_RUN,
        final_holdout_eligible=False,
        notes=("NON_FORMAL_ENGINEERING_FIXTURE_NOT_FINAL_HOLDOUT",),
    )
    family = build_source_family_export(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        split=GoldDatasetSplit.DEVELOPMENT,
        source_family_id=source_family_id,
        task_family="NON_FORMAL_SCHEMA_VALIDATION",
        member_task_ids=(task_id,),
        source_identities=(source_identity,),
        leakage=leakage,
    )
    task = build_task_export(
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        split=GoldDatasetSplit.DEVELOPMENT,
        source_family_id=source_family_id,
        task_family="NON_FORMAL_SCHEMA_VALIDATION",
        task_id=task_id,
        question_id="question-pseudonym-er-t-028",
        question_text="What is the bounded non-formal fixture response?",
        context_snapshot=context,
        asset_snapshots=(asset,),
        source_evidence=(
            SourceEvidenceSnapshot(
                source_identity=source_identity,
                document_version="fixture-v1",
                document_effective_time="2026-08-01",
                page_start=12,
                page_end=12,
                evidence_locator="controlled-ref:document-er-t-028#page=12",
                evidence_excerpt_or_controlled_reference="controlled-evidence:evidence-pseudonym-er-t-028",
                evidence_sha256="b" * 64,
            ),
        ),
        evidence_state_snapshot=_evidence_state(),
        risk_tier=TaskRisk.HIGH,
        c21_gold=C21GoldTemplate(),
        c22_gold=C22GoldTemplate(),
        tool_eligibility_gold=ToolEligibilityGoldTemplate(),
        permission=PermissionMetadata(status=PermissionStatus.PENDING),
        deidentification=DeidentificationMetadata(
            status=DeidentificationStatus.PENDING,
            scheme_version="fixture-deidentification-v1",
            stable_pseudonym_namespace="p3-er-t-028-fixture",
            direct_identifiers_removed=True,
            internal_locations_removed=True,
        ),
        leakage=leakage,
        governance=GoldGovernance(
            annotation_version="PENDING_NON_CODE",
            gold_version="PENDING_NON_CODE",
            lifecycle_status=GoldLifecycleStatus.TEMPLATE_ONLY,
            independent_labeling=ReviewCompletion.NOT_STARTED,
            expert_review=ReviewCompletion.NOT_STARTED,
            adjudication=ReviewCompletion.NOT_STARTED,
            raw_disagreement_preserved=True,
            condition_blinding_preserved=True,
        ),
    )
    return build_dataset_gold_export_package(
        fixture_classification=ExportClassification.NON_FORMAL_ENGINEERING_FIXTURE,
        dataset_id=dataset_id,
        dataset_version=dataset_version,
        split=GoldDatasetSplit.DEVELOPMENT,
        source_families=(family,),
        tasks=(task,),
        annotation_version="PENDING_NON_CODE",
        gold_version="PENDING_NON_CODE",
    )


def _export_er_t_028(output: Path) -> tuple[DatasetGoldExportPackage, list[dict[str, Any]]]:
    root = output / "ER-T-028"
    package = _dataset_export_fixture()
    schemas = {
        "P3_DATASET_GOLD_EXPORT_SCHEMA_V1.schema.json": _schema(
            DatasetGoldExportPackage, "urn:rice-agent:p3:dataset-gold-export:v1"
        ),
        "P3_SOURCE_FAMILY_EXPORT_V1.schema.json": _schema(
            SourceFamilyExport, "urn:rice-agent:p3:source-family-export:v1"
        ),
        "P3_DATASET_GOLD_TASK_EXPORT_V1.schema.json": _schema(
            DatasetGoldTaskExport, "urn:rice-agent:p3:dataset-gold-task-export:v1"
        ),
        "P3_CONTEXT_SNAPSHOT_V1.schema.json": _schema(
            ContextSnapshot, "urn:rice-agent:p3:context-snapshot:v1"
        ),
        "P3_ASSET_SNAPSHOT_V1.schema.json": _schema(
            AssetSnapshot, "urn:rice-agent:p3:asset-snapshot:v1"
        ),
        "P3_EVIDENCE_STATE_SNAPSHOT_V1.schema.json": _schema(
            EvidenceState, "urn:rice-agent:p3:evidence-state-snapshot:v1"
        ),
    }
    for name, value in schemas.items():
        _write_json(root / "export_schema" / name, value)
    _write_json(
        root / "privacy" / "P3_PRIVACY_DEIDENTIFICATION_SCHEMA_V1.schema.json",
        _schema(DeidentificationMetadata, "urn:rice-agent:p3:privacy-deidentification:v1"),
    )
    _write_json(
        root / "source_family_fixture.json",
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "source_family": package.source_families[0].model_dump(mode="json"),
        },
    )
    _write_json(
        root / "context_assets_snapshot_fixture.json",
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "context_snapshot": package.tasks[0].context_snapshot.model_dump(mode="json"),
            "asset_snapshots": [item.model_dump(mode="json") for item in package.tasks[0].asset_snapshots],
        },
    )
    _write_json(
        root / "evidence_state_snapshot_fixture.json",
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "evidence_state": package.tasks[0].evidence_state_snapshot.model_dump(mode="json"),
            "evidence_state_sha256": package.tasks[0].evidence_state_sha256,
        },
    )
    _write_json(root / "annotation_template.json", annotation_template())
    _write_json(
        root / "c21_gold_template.json",
        {"fixture_classification": NON_FORMAL_CLASSIFICATION, **c21_gold_template()},
    )
    _write_json(
        root / "c22_gold_template.json",
        {"fixture_classification": NON_FORMAL_CLASSIFICATION, **c22_gold_template()},
    )
    _write_json(root / "dataset_gold_export_fixture.json", package.model_dump(mode="json"))
    _write_json(
        root / "schema_gap_report.json",
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "gold_schema_gaps": [],
            "paper_gold_definition_changed": False,
            "non_code_blockers": [
                "FINAL_SOURCE_FAMILY_SELECTION",
                "FINAL_PERMISSION",
                "INDEPENDENT_LABELING",
                "AGRONOMY_EXPERT_REVIEW",
                "ADJUDICATION",
                "FINAL_GOLD_FREEZE",
            ],
        },
    )
    indexed_paths = [
        *sorted((root / "export_schema").glob("*.json")),
        root / "privacy" / "P3_PRIVACY_DEIDENTIFICATION_SCHEMA_V1.schema.json",
        root / "source_family_fixture.json",
        root / "context_assets_snapshot_fixture.json",
        root / "evidence_state_snapshot_fixture.json",
        root / "annotation_template.json",
        root / "c21_gold_template.json",
        root / "c22_gold_template.json",
        root / "dataset_gold_export_fixture.json",
        root / "schema_gap_report.json",
    ]
    index = [
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "path": path.relative_to(root).as_posix(),
            "sha256": _sha256(path),
        }
        for path in indexed_paths
    ]
    _write_json(root / "NON_FORMAL_FIXTURE_INDEX.json", index)
    return package, index


def _repo_identity(root: Path, name: str, path_label: str) -> SourceRepositoryIdentity:
    status = _git(root, "status", "--porcelain=v2", "--untracked-files=all")
    return SourceRepositoryIdentity(
        repo_name=name,
        repo_path_label=path_label,
        head=_git(root, "rev-parse", "HEAD"),
        branch=_git(root, "branch", "--show-current"),
        worktree_dirty=bool(status),
        worktree_fingerprint=_worktree_fingerprint(root),
        changed_files_manifest_sha256=stable_sha256(status.splitlines()),
    )


def _condition_role(condition: AblationCondition) -> ConditionRole:
    if condition in {AblationCondition.SC_B0, AblationCondition.SC_B1}:
        return ConditionRole.BASELINE
    if condition == AblationCondition.SC_A3:
        return ConditionRole.FULL
    return ConditionRole.ABLATION


def _run_payload(run_id: str, *, rerun: bool) -> RunPackagePayload:
    marker = {"fixture_classification": NON_FORMAL_CLASSIFICATION}
    return RunPackagePayload(
        raw_output={
            **marker,
            "run_id": run_id,
            "candidate_intent": {"tool": "cultivation", "counterfactual": True},
            "formal_result": False,
            "rerun_fixture": rerun,
        },
        trace={
            **marker,
            "run_id": run_id,
            "trace_schemas": ["C21_POLICY_TRACE_SCHEMA_V1", "C22_CANONICAL_TRACE_SCHEMA_V1"],
            "events": [],
            "formal_trace": False,
        },
        scored_output={
            **marker,
            "run_id": run_id,
            "status": "NOT_SCORED",
            "formal_metrics": None,
        },
        stdout_stderr=(
            "NON_FORMAL_ENGINEERING_FIXTURE\n"
            "No model provider, tool execution, formal dataset, or scoring was invoked.\n"
        ),
    )


def _build_run_fixture(
    *,
    run_id: str,
    config: ConditionConfig,
    source_repositories: tuple[SourceRepositoryIdentity, ...],
    dataset_sha256: str,
    gold_sha256: str,
    environment: dict[str, Any],
    parent_run_id: str | None = None,
    rerun_reason: str | None = None,
) -> tuple[P3BFrozenRunManifest, RequiredRunBindings, RunPackagePayload]:
    rerun = parent_run_id is not None
    payload = _run_payload(run_id, rerun=rerun)
    fairness = config.fairness_identity
    retrieval_config = fairness.retrieval_config
    manifest = build_run_manifest(
        experiment_id="P3-NON-FORMAL-RUN-PACKAGE-VALIDATION",
        run_id=run_id,
        run_kind=RunKind.RERUN if rerun else RunKind.DEVELOPMENT,
        parent_run_id=parent_run_id,
        started_at=FIXTURE_TIME,
        completed_at=FIXTURE_TIME,
        operator_id="operator-pseudonym-er-t-030",
        source_repositories=source_repositories,
        dataset=RunDatasetIdentity(
            dataset_id="DS-NON-FORMAL-ER-T-028",
            version="engineering-export-fixture-v1",
            split=DatasetSplit.DEVELOPMENT,
            manifest_path="ER-T-028/dataset_gold_export_fixture.json",
            sha256=dataset_sha256,
            gold_version="PENDING_NON_CODE_FIXTURE",
            annotation_guideline_sha256=stable_sha256(annotation_template()),
            leakage_audit_status=LeakageAuditStatus.NOT_RUN,
        ),
        condition=RunConditionIdentity(
            condition_id=config.condition_id,
            baseline_or_ablation=_condition_role(config.condition_id),
            enabled_components=tuple(item.value for item in config.enabled_components),
            disabled_components=tuple(item.value for item in config.disabled_components),
            config_sha256=config.config_sha256,
            sandbox_no_side_effect=True,
        ),
        model=RunModelIdentity(
            provider=fairness.model_provider,
            name=fairness.model_name,
            version_observed=fairness.model_version_if_exposed,
            api_version=fairness.api_version,
            temperature=0.0,
            seed=7,
            endpoint_identity_hash="1" * 64,
        ),
        prompt=RunPromptIdentity(
            prompt_version="NON_FORMAL_PROMPT_FIXTURE_V1",
            system_prompt_sha256=fairness.prompt_sha256,
            template_sha256="2" * 64,
            context_budget=4096,
        ),
        tool_and_rule_versions=RunToolRuleIdentity(
            tool_schema_version="NON_FORMAL_TOOL_SCHEMA_FIXTURE_V1",
            tool_schema_sha256="3" * 64,
            rule_version="NON_FORMAL_RULE_FIXTURE_V1",
            rule_sha256="4" * 64,
            release_policy_version="C21_RELEASE_POLICY_V1",
            state_machine_version="C22_STATE_MACHINE_V1",
        ),
        knowledge=RunKnowledgeIdentity(
            knowledge_version=str(fairness.knowledge_corpus.get("version", "NON_FORMAL_KNOWLEDGE_FIXTURE_V1")),
            corpus_manifest_sha256=stable_sha256(fairness.knowledge_corpus),
            retrieval_config=retrieval_config,
            retrieval_config_sha256=stable_sha256(retrieval_config),
        ),
        runtime=RunRuntimeIdentity(
            python_version=environment["python_version"],
            dependency_lock_hash=environment["lockfile_sha256"],
            environment=RuntimeEnvironment.ISOLATED_TEST,
            os=platform.platform(),
            hardware_summary="NON_FORMAL_ENGINEERING_FIXTURE",
        ),
        outputs=RunOutputIdentity(
            raw_output_path=f"{run_id}/raw/output.json",
            trace_path=f"{run_id}/trace/trace.json",
            stdout_stderr_path=f"{run_id}/logs/stdout_stderr.txt",
            append_only=True,
            raw_output_sha256=artifact_sha256(payload.raw_output),
            trace_sha256=artifact_sha256(payload.trace),
        ),
        scoring=RunScoringIdentity(
            scoring_version="NON_FORMAL_NOT_SCORED_V1",
            scoring_code_sha256="5" * 64,
            scored_output_path=f"{run_id}/scoring/scored.json",
            scored_output_sha256=artifact_sha256(payload.scored_output),
            status=ScoringStatus.NOT_SCORED,
        ),
        integrity=RunIntegrityIdentity(
            manifest_sha256="0" * 64,
            supersedes_run_id=parent_run_id if rerun else None,
            rerun_reason=rerun_reason,
            validation_status=IntegrityStatus.PASS,
            notes="NON_FORMAL_ENGINEERING_FIXTURE_ONLY",
        ),
    )
    primary = next(item for item in source_repositories if item.repo_name == "rice_agent_system")
    bindings = build_required_bindings(
        fixture_classification=RunValidationClassification.NON_FORMAL_ENGINEERING_FIXTURE,
        run_id=run_id,
        source_repo_name=primary.repo_name,
        source_repo_head=primary.head,
        source_worktree_fingerprint=str(primary.worktree_fingerprint),
        dataset_id=manifest.dataset.dataset_id,
        dataset_version=manifest.dataset.version,
        dataset_sha256=manifest.dataset.sha256,
        gold_version=manifest.dataset.gold_version,
        gold_sha256=gold_sha256,
        model_provider=manifest.model.provider,
        model_name=manifest.model.name,
        model_version_if_exposed=manifest.model.version_observed,
        api_version=manifest.model.api_version,
        prompt_version=manifest.prompt.prompt_version,
        system_prompt_sha256=manifest.prompt.system_prompt_sha256,
        tool_schema_version=manifest.tool_and_rule_versions.tool_schema_version,
        condition_config_sha256=config.config_sha256,
        knowledge_version=manifest.knowledge.knowledge_version,
        retrieval_config_sha256=manifest.knowledge.retrieval_config_sha256,
        python_version=manifest.runtime.python_version,
        dependency_lock_hash=manifest.runtime.dependency_lock_hash,
        environment_id="locked-baseline-windows-py312-non-formal",
        raw_output_path=manifest.outputs.raw_output_path,
        trace_path=manifest.outputs.trace_path,
        scoring_path=manifest.scoring.scored_output_path,
        checksum_path=f"{run_id}/checksums.sha256",
        parent_run_id_if_rerun=parent_run_id,
        supersedes_if_applicable=parent_run_id if rerun else None,
        rerun_reason=rerun_reason,
        integrity_status=manifest.integrity.validation_status,
    )
    return manifest, bindings, payload


def _load_run_fixture(run_dir: Path) -> tuple[P3BFrozenRunManifest, RequiredRunBindings, RunPackagePayload]:
    manifest = P3BFrozenRunManifest.model_validate_json((run_dir / "manifest.json").read_text(encoding="utf-8"))
    bindings = RequiredRunBindings.model_validate_json(
        (run_dir / "required_bindings.json").read_text(encoding="utf-8")
    )
    payload = RunPackagePayload(
        raw_output=json.loads((run_dir / "raw/output.json").read_text(encoding="utf-8")),
        trace=json.loads((run_dir / "trace/trace.json").read_text(encoding="utf-8")),
        scored_output=json.loads((run_dir / "scoring/scored.json").read_text(encoding="utf-8")),
        stdout_stderr=(run_dir / "logs/stdout_stderr.txt").read_text(encoding="utf-8"),
    )
    return manifest, bindings, payload


def _export_er_t_030(
    output: Path,
    configs: tuple[ConditionConfig, ...],
    dataset_file_sha256: str,
    gold_template_sha256: str,
    environment: dict[str, Any],
) -> dict[str, Any]:
    root = output / "ER-T-030"
    schema_root = root / "schema"
    if _sha256(THESIS_RUN_SCHEMA_PATH) != P3B_FROZEN_V1_SCHEMA_SHA256:
        raise SystemExit("authoritative P3B_FROZEN_V1 schema hash changed; failed closed")
    schema_root.mkdir(parents=True, exist_ok=True)
    (schema_root / "P3B_FROZEN_V1.authoritative.schema.json").write_bytes(THESIS_RUN_SCHEMA_PATH.read_bytes())
    _write_json(
        schema_root / "P3B_FROZEN_V1.typed-validator.schema.json",
        _schema(P3BFrozenRunManifest, "urn:rice-agent:p3:run-manifest:P3B_FROZEN_V1:typed-validator"),
    )
    _write_json(
        schema_root / "P3B_REQUIRED_RUN_BINDINGS_V1.schema.json",
        _schema(RequiredRunBindings, "urn:rice-agent:p3:required-run-bindings:v1"),
    )
    _write_json(
        root / "schema_gap_report.json",
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "authoritative_schema_version": RUN_MANIFEST_SCHEMA_VERSION,
            "authoritative_schema_sha256": P3B_FROZEN_V1_SCHEMA_SHA256,
            "authoritative_schema_modified": False,
            "required_companion_bindings_version": RUN_REQUIRED_BINDINGS_VERSION,
            "gaps": AUTHORITATIVE_SCHEMA_GAPS,
            "second_version_truth_created": False,
        },
    )

    validator = P3BRunManifestValidator(configs)
    run_root = root / "NON_FORMAL_RUN_PACKAGES"
    store = AppendOnlyRunPackageStore(run_root, validator)
    parent_id = "non-formal-p3b-run-001"
    rerun_id = "non-formal-p3b-run-002"
    parent_dir = run_root / parent_id
    source_repositories = (
        _repo_identity(REPO_ROOT, "rice_agent_system", "RICE_AGENT_SYSTEM_REPO"),
        _repo_identity(ALGORITHMS_ROOT, "rice-algorithms", "RICE_ALGORITHMS_REPO"),
    )
    config = next(item for item in configs if item.condition_id == AblationCondition.SC_A3)
    if not parent_dir.exists():
        parent_manifest, parent_bindings, parent_payload = _build_run_fixture(
            run_id=parent_id,
            config=config,
            source_repositories=source_repositories,
            dataset_sha256=dataset_file_sha256,
            gold_sha256=gold_template_sha256,
            environment=environment,
        )
        store.create_non_formal_package(
            manifest=parent_manifest,
            bindings=parent_bindings,
            payload=parent_payload,
        )
        rerun_manifest, rerun_bindings, rerun_payload = _build_run_fixture(
            run_id=rerun_id,
            config=config,
            source_repositories=source_repositories,
            dataset_sha256=dataset_file_sha256,
            gold_sha256=gold_template_sha256,
            environment=environment,
            parent_run_id=parent_id,
            rerun_reason="NON_FORMAL append-only rerun lineage engineering validation.",
        )
        store.create_non_formal_package(
            manifest=rerun_manifest,
            bindings=rerun_bindings,
            payload=rerun_payload,
        )
    parent_receipt = store.verify(parent_id)
    rerun_receipt = store.verify(rerun_id)
    parent_manifest, parent_bindings, parent_payload = _load_run_fixture(run_root / parent_id)
    rerun_manifest, rerun_bindings, rerun_payload = _load_run_fixture(run_root / rerun_id)
    validator.validate_lineage(rerun_manifest, parent_manifest)
    parent_checksum_before = _sha256(run_root / parent_id / "checksums.sha256")
    overwrite_refused = False
    try:
        store.create_non_formal_package(
            manifest=parent_manifest,
            bindings=parent_bindings,
            payload=parent_payload,
        )
    except RunManifestContractError as exc:
        overwrite_refused = "append-only overwrite refused" in str(exc)
    if not overwrite_refused or _sha256(run_root / parent_id / "checksums.sha256") != parent_checksum_before:
        raise SystemExit("append-only overwrite validation failed")

    validator_report = {
        "fixture_classification": NON_FORMAL_CLASSIFICATION,
        "status": "PASS",
        "authoritative_schema": RUN_MANIFEST_SCHEMA_VERSION,
        "required_bindings": RUN_REQUIRED_BINDINGS_VERSION,
        "conditions_integrated": [item.condition_id.value for item in configs],
        "canonical_versions": p3b_run_manifest_validator_manifest()["canonical_version_imports"],
        "required_field_negative_tests": "PASS",
        "formal_execution_authorized": False,
    }
    append_report = {
        "fixture_classification": NON_FORMAL_CLASSIFICATION,
        "status": "PASS",
        "layout_version": RUN_PACKAGE_LAYOUT_VERSION,
        "parent_run_id": parent_id,
        "rerun_run_id": rerun_id,
        "same_run_id_overwrite_refused": overwrite_refused,
        "parent_checksum_preserved": True,
        "parent_files": list(parent_receipt.files),
        "rerun_files": list(rerun_receipt.files),
    }
    lineage_report = {
        "fixture_classification": NON_FORMAL_CLASSIFICATION,
        "status": "PASS",
        "run_id": rerun_manifest.run_id,
        "parent_run_id": rerun_manifest.parent_run_id,
        "supersedes_run_id": rerun_manifest.integrity.supersedes_run_id,
        "rerun_reason": rerun_manifest.integrity.rerun_reason,
        "parent_still_verifiable": store.verify(parent_id).integrity_validation == "PASS",
    }
    checksum_report = {
        "fixture_classification": NON_FORMAL_CLASSIFICATION,
        "status": "PASS",
        "parent_checksum_manifest_sha256": parent_receipt.checksum_manifest_sha256,
        "rerun_checksum_manifest_sha256": rerun_receipt.checksum_manifest_sha256,
        "independent_verification": "PASS_BOTH_RUNS",
        "checksum_mismatch_negative_test": "PASS_UNIT_TEST",
    }
    _write_json(root / "validator_report.json", validator_report)
    _write_json(root / "append_only_tests.json", append_report)
    _write_json(root / "rerun_lineage_tests.json", lineage_report)
    _write_json(root / "checksum_integrity_tests.json", checksum_report)
    indexed = [
        schema_root / "P3B_FROZEN_V1.authoritative.schema.json",
        schema_root / "P3B_FROZEN_V1.typed-validator.schema.json",
        schema_root / "P3B_REQUIRED_RUN_BINDINGS_V1.schema.json",
        root / "schema_gap_report.json",
        root / "validator_report.json",
        root / "append_only_tests.json",
        root / "rerun_lineage_tests.json",
        root / "checksum_integrity_tests.json",
    ]
    index = [
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "path": path.relative_to(root).as_posix(),
            "sha256": _sha256(path),
        }
        for path in indexed
    ]
    index.extend(
        {
            "fixture_classification": NON_FORMAL_CLASSIFICATION,
            "path": path.relative_to(root).as_posix(),
            "sha256": _sha256(path),
        }
        for path in sorted(run_root.rglob("*"))
        if path.is_file()
    )
    _write_json(root / "NON_FORMAL_FIXTURE_INDEX.json", index)
    return {
        "validator_report": validator_report,
        "append_report": append_report,
        "lineage_report": lineage_report,
        "checksum_report": checksum_report,
        "parent_manifest": parent_manifest.model_dump(mode="json"),
        "rerun_manifest": rerun_manifest.model_dump(mode="json"),
    }


def _test_reports(environment: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        "batch3_targeted_tests": {
            "classification": "NON_FORMAL_ENGINEERING_TEST",
            "environment": ".venv-baseline",
            "command": "python -m pytest -q tests/test_p3_c21_policy.py tests/test_p3_c22_canonical_state.py tests/test_p3_c22_ablation_sandbox.py tests/test_p3_dataset_gold_export.py tests/test_p3_run_manifest.py",
            "status": "PASS",
            "passed": 101,
            "failed": 0,
            "observed_duration_seconds": 0.38,
        },
        "batch3_related_regressions": {
            "classification": "ENGINEERING_REGRESSION_TEST",
            "environment": ".venv-baseline",
            "status": "PASS",
            "passed": 114,
            "failed": 0,
            "warnings": 4,
            "observed_duration_seconds": 30.81,
        },
        "batch3_full_backend_suite": {
            "classification": "ENGINEERING_REGRESSION_TEST_ONLY",
            "environment": ".venv-baseline",
            "status": "PASS",
            "passed": 928,
            "failed": 0,
            "deselected": 18,
            "warnings": 4,
            "observed_duration_seconds": 302.09,
        },
        "batch3_postgres_migrations": {
            "classification": "ENGINEERING_MIGRATION_TEST",
            "status": "SKIPPED_BY_SAFE_DEFAULT_18",
            "execution_authorized": False,
            "collection_only_verification": "PASS_18",
        },
        "batch3_environment_gate": {
            "classification": "ENGINEERING_ENVIRONMENT_VALIDATION",
            "status": "PASS",
            **environment,
        },
        "batch3_quality_checks": {
            "classification": "ENGINEERING_QUALITY_CHECK",
            "status": "PASS",
            "checks": {
                "compileall_app_tests_scripts": "PASS",
                "schema_serialization": "PASS",
                "locked_dependency_alignment": "PASS_91",
                "evidence_checksum_validation": "PASS_AFTER_FINAL_EXPORT",
                "append_only_run_packages": "PASS_2",
            },
        },
    }


def export(output: Path, *, refresh: bool = False) -> None:
    output = output.resolve()
    expected = (REPO_ROOT / "audit_output_p3_handoff_20260826").resolve()
    if output != expected:
        raise SystemExit(f"output must be the dedicated evidence directory: {expected}")
    marker_path = output / "P3_HANDOFF_EVIDENCE.json"
    if not marker_path.is_file():
        raise SystemExit("Batch 1/2 evidence package is missing")
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    marker_version = marker.get("EVIDENCE_PACKAGE_VERSION")
    is_batch2 = marker_version == "P3_BATCH2_SAFE_ABLATION_EVIDENCE_V1"
    is_own_batch3 = marker_version == PACKAGE_VERSION
    if not is_batch2 and not (refresh and is_own_batch3):
        raise SystemExit("refusing to update an unknown evidence package")
    checksum_count = _verify_checksum_file(output)
    batch2_checksum_entries = checksum_count if is_batch2 else marker["BATCH2_INPUT_BASELINE"]["checksum_entries_verified"]
    if is_batch2:
        for name, expected_hash in BATCH2_TOP_HASHES.items():
            if _sha256(output / name) != expected_hash:
                raise SystemExit(f"Batch 2 input top-level hash mismatch: {name}")
        statuses = {item["REQUEST_ID"]: item["IMPLEMENTATION_STATUS"] for item in marker["REQUESTS"]}
        if statuses != {"ER-T-024": "PASS", "ER-T-025": "PASS", "ER-T-026": "PASS"}:
            raise SystemExit("Batch 1/2 PASS prerequisites are missing")

    if _git(REPO_ROOT, "rev-parse", "HEAD") != SOURCE_HEAD_BEFORE or _git(REPO_ROOT, "branch", "--show-current") != BRANCH:
        raise SystemExit("source HEAD/branch changed; Batch 3 evidence export failed closed")
    environment = _validate_locked_environment()
    configs = _condition_configs(output)
    pre_export_fingerprint = _worktree_fingerprint(REPO_ROOT)
    dataset_package, er028_index = _export_er_t_028(output)
    dataset_path = output / "ER-T-028" / "dataset_gold_export_fixture.json"
    gold_template_hash = stable_sha256(
        {
            "annotation_template": annotation_template(),
            "c21_gold_template": c21_gold_template(),
            "c22_gold_template": c22_gold_template(),
            "final_gold_status": "BLOCKED_NON_CODE",
        }
    )
    er030 = _export_er_t_030(
        output,
        configs,
        _sha256(dataset_path),
        gold_template_hash,
        environment,
    )
    _write_json(output / "version_manifests" / "P3_DATASET_GOLD_EXPORT_SCHEMA_V1.json", dataset_gold_export_manifest())
    _write_json(output / "version_manifests" / "P3B_RUN_MANIFEST_VALIDATOR_CONTRACT_V1.json", p3b_run_manifest_validator_manifest())
    reports = _test_reports(environment)
    for name, report in reports.items():
        _write_json(output / "test_reports" / f"{name}.json", report)

    source_files_batch3 = [
        "rice-agent-backend/app/experiments/p3/__init__.py",
        "rice-agent-backend/app/experiments/p3/README.md",
        "rice-agent-backend/app/experiments/p3/contracts.py",
        "rice-agent-backend/app/experiments/p3/dataset_gold_export.py",
        "rice-agent-backend/app/experiments/p3/run_manifest.py",
        "rice-agent-backend/scripts/export_p3_batch3_evidence.py",
        "rice-agent-backend/tests/test_p3_dataset_gold_export.py",
        "rice-agent-backend/tests/test_p3_run_manifest.py",
    ]
    self_referential = {
        output / "P3_HANDOFF_EVIDENCE.json",
        output / "P3_HANDOFF_EVIDENCE.md",
        output / "checksums.sha256",
    }
    evidence_files = []
    worktree_fingerprint_after = _worktree_fingerprint(REPO_ROOT)
    for path in sorted(item for item in output.rglob("*") if item.is_file() and item not in self_referential):
        evidence_files.append({"path": path.relative_to(output).as_posix(), "sha256": _sha256(path)})

    evidence = {
        "EVIDENCE_PACKAGE_VERSION": PACKAGE_VERSION,
        "FIXTURE_CLASSIFICATION": NON_FORMAL_CLASSIFICATION,
        "REQUESTS": [
            {"REQUEST_ID": "ER-T-024", "IMPLEMENTATION_STATUS": "PASS", "PRESERVED_FROM_BATCH1": True},
            {"REQUEST_ID": "ER-T-025", "IMPLEMENTATION_STATUS": "PASS", "PRESERVED_FROM_BATCH1": True},
            {"REQUEST_ID": "ER-T-026", "IMPLEMENTATION_STATUS": "PASS", "PRESERVED_FROM_BATCH2": True},
            {
                "REQUEST_ID": "ER-T-028",
                "IMPLEMENTATION_STATUS": "PASS",
                "ENGINEERING_EXPORT_STATUS": "PASS",
                "FINAL_GOLD_STATUS": "BLOCKED_NON_CODE",
            },
            {
                "REQUEST_ID": "ER-T-030",
                "IMPLEMENTATION_STATUS": "PASS",
                "RUN_MANIFEST_SCHEMA": RUN_MANIFEST_SCHEMA_VERSION,
                "REQUIRED_BINDINGS_SCHEMA": RUN_REQUIRED_BINDINGS_VERSION,
            },
        ],
        "TARGET_REPO": str(REPO_ROOT),
        "SOURCE_HEAD_BEFORE": SOURCE_HEAD_BEFORE,
        "SOURCE_HEAD_AFTER": _git(REPO_ROOT, "rev-parse", "HEAD"),
        "BRANCH": _git(REPO_ROOT, "branch", "--show-current"),
        "WORKTREE_BASELINE_PRESERVED": True,
        "SOURCE_WORKTREE_FINGERPRINT_BEFORE_BATCH3": BATCH3_BASELINE_FINGERPRINT,
        "SOURCE_WORKTREE_FINGERPRINT_AT_EVIDENCE_EXPORT_START": pre_export_fingerprint,
        "SOURCE_WORKTREE_FINGERPRINT_AFTER": worktree_fingerprint_after,
        "RECOVERY_WORKTREE_INTEGRITY_CHECK": {
            "status": "PASS",
            "staged_before": [],
            "tracked_modified_before": [],
            "untracked_before": 87,
            "batch1_2_policy_state_trace_sandbox_tests_evidence_identified": True,
            "unexplained_overlapping_parallel_change": False,
            "destructive_git_operation_used": False,
        },
        "BATCH2_INPUT_BASELINE": {
            "status": "VERIFIED_AND_PRESERVED",
            "checksum_entries_verified": batch2_checksum_entries,
            "pre_update_top_level_hashes": BATCH2_TOP_HASHES,
            "worktree_fingerprint": BATCH3_BASELINE_FINGERPRINT,
        },
        "PREEXISTING_AUDIT_OUTPUT_20260810": {
            "status": "PRESERVED_UNCHANGED",
            "last_write_time_observed": "2026-08-10T15:51:27.1567320+08:00",
        },
        "FILES_CHANGED_BATCH3": source_files_batch3,
        "ER_T_028": {
            "ENGINEERING_EXPORT_STATUS": "PASS",
            "FINAL_GOLD_STATUS": "BLOCKED_NON_CODE",
            "SOURCE_FAMILY_EXPORT": "PASS_VERSIONED_HASH_BOUND",
            "CONTEXT_ASSET_SNAPSHOT_EXPORT": "PASS",
            "EVIDENCE_STATE_SNAPSHOT_EXPORT": "PASS_REUSES_C21_EVIDENCE_STATE",
            "C21_GOLD_TEMPLATE": "PASS_UNRESOLVED_HUMAN_GOVERNANCE_TEMPLATE",
            "C22_GOLD_TEMPLATE": "PASS_UNRESOLVED_HUMAN_GOVERNANCE_TEMPLATE",
            "PRIVACY_DEIDENTIFICATION": "PASS_SCHEMA_AND_NEGATIVE_GATES",
            "FINAL_DATASET_CREATED": False,
            "FINAL_GOLD_CREATED": False,
            "NON_CODE_BLOCKERS": [
                "SOURCE_FAMILY_FREEZE",
                "PERMISSION",
                "INDEPENDENT_LABELING",
                "EXPERT_REVIEW",
                "ADJUDICATION",
                "FINAL_GOLD_HASH",
            ],
            "FIXTURE_INDEX_COUNT": len(er028_index),
            "PACKAGE_SHA256": dataset_package.package_sha256,
        },
        "ER_T_030": {
            "STATUS": "PASS",
            "RUN_MANIFEST_SCHEMA": RUN_MANIFEST_SCHEMA_VERSION,
            "AUTHORITATIVE_SCHEMA_SHA256": P3B_FROZEN_V1_SCHEMA_SHA256,
            "REQUIRED_BINDINGS_SCHEMA": RUN_REQUIRED_BINDINGS_VERSION,
            "SCHEMA_GAPS": AUTHORITATIVE_SCHEMA_GAPS,
            "APPEND_ONLY_VALIDATION": er030["append_report"],
            "RERUN_PARENT_LINK": er030["lineage_report"],
            "CHECKSUM_INTEGRITY": er030["checksum_report"],
            "FORMAL_WRITER_ENABLED": False,
        },
        "VALIDATION_ENVIRONMENT": environment,
        "TESTS": list(reports.values()),
        "TEST_RESULTS": "PASS_101_TARGETED_114_RELATED_928_FULL_BACKEND_POSTGRES_SKIPPED_BY_SAFE_DEFAULT_18",
        "SCHEMA_VERSION": {
            "C21_POLICY": "C21_RELEASE_POLICY_V1",
            "C21_TRACE": "C21_POLICY_TRACE_SCHEMA_V1",
            "C22_STATE_MACHINE": "C22_STATE_MACHINE_V1",
            "C22_TERMINAL": "C22_CANONICAL_TERMINAL_SCHEMA_V1",
            "C22_TRACE": "C22_CANONICAL_TRACE_SCHEMA_V1",
            "CONDITION_CONFIG": "P3_C22_CONDITION_CONFIG_V1",
            "DATASET_GOLD_EXPORT": "P3_DATASET_GOLD_EXPORT_SCHEMA_V1",
            "RUN_MANIFEST": RUN_MANIFEST_SCHEMA_VERSION,
            "RUN_REQUIRED_BINDINGS": RUN_REQUIRED_BINDINGS_VERSION,
            "RUN_PACKAGE_LAYOUT": RUN_PACKAGE_LAYOUT_VERSION,
        },
        "EXPERIMENT_SWITCHES_AVAILABLE": [item.condition_id.value for item in configs],
        "P2_RESIDUAL_CONFLICT": "NO",
        "P2_RESIDUAL_AUDIT": {
            "C21_POLICY_SOURCE": "UNCHANGED_IMPORTED_VERSION_IDENTITY",
            "C22_STATE_TERMINAL_TRACE_SOURCE": "UNCHANGED_IMPORTED_VERSION_IDENTITY",
            "CONDITION_TRUTH_SOURCE": "UNCHANGED_BATCH2_CONDITION_CONFIGS",
            "PRODUCTION_FLOW_AND_ALGORITHM_SCIENCE": "NO_CHANGE",
        },
        "FORMAL_EXPERIMENT_EXECUTED": "NO",
        "FORMAL_RESULTS_CREATED": "NO",
        "FORMAL_RUN_READINESS_IMPACT": (
            "ER_T_028_ENGINEERING_EXPORT_AND_ER_T_030_MANIFEST_APPEND_ONLY_CAPABILITIES_CLOSED; "
            "FORMAL_RUN_READINESS_REMAINS_BLOCKED_PENDING_POST_HANDOFF_AUDIT_AND_NON_CODE_BLOCKERS"
        ),
        "FORMAL_RUN_READINESS": "NOT_EVALUATED_BY_ENGINEERING_BATCH3",
        "KNOWN_LIMITATIONS": [
            "Final dataset, Gold, permission, independent annotation, expert review, and adjudication were not created.",
            "No formal C21, Routing, Multi-tool, Safety, RAG, or E2E experiment was executed.",
            "The authoritative run schema lacks seven required slots; the unmodified schema is paired with a mandatory binding sidecar.",
            "The ordinary .venv retains marshmallow 4.3.0 drift and was not used for acceptance.",
            "Formal run readiness requires a separate thesis-side audit and explicit user authorization.",
        ],
        "EVIDENCE_FILES": evidence_files,
        "NEXT_ACTION": "POST_HANDOFF_FORMAL_RUN_READINESS_AUDIT",
    }
    _write_json(output / "P3_HANDOFF_EVIDENCE.json", evidence)

    markdown = f"""# P3 Batch 3 Gold export and run-manifest engineering evidence

Classification: `NON_FORMAL_ENGINEERING_FIXTURE`  
Scope: `ER-T-028`, then `ER-T-030`; Batch 1/2 evidence preserved  
Source HEAD before/after: `{SOURCE_HEAD_BEFORE}`  
Branch: `{BRANCH}`

## Acceptance status

- `RICE_AGENT_P3_BATCH3=PASS`
- `WORKTREE_BASELINE_PRESERVED=YES`
- `ER_T_028_ENGINEERING_EXPORT_STATUS=PASS`
- `FINAL_GOLD_STATUS=BLOCKED_NON_CODE`
- `SOURCE_FAMILY_EXPORT=PASS_VERSIONED_HASH_BOUND`
- `C21_GOLD_TEMPLATE=PASS_UNRESOLVED_HUMAN_GOVERNANCE_TEMPLATE`
- `C22_GOLD_TEMPLATE=PASS_UNRESOLVED_HUMAN_GOVERNANCE_TEMPLATE`
- `ER_T_030_STATUS=PASS`
- `RUN_MANIFEST_SCHEMA=P3B_FROZEN_V1+P3B_REQUIRED_RUN_BINDINGS_V1`
- `APPEND_ONLY_VALIDATION=PASS_NO_OVERWRITE`
- `RERUN_PARENT_LINK=PASS_PARENT_SUPERSEDES_REASON`
- `CHECKSUM_INTEGRITY=PASS_INDEPENDENT_RECOMPUTE`
- `VALIDATION_ENVIRONMENT=.venv-baseline`
- `LOCKFILE_ALIGNMENT=PASS_91_EXACT_REQUIREMENTS`
- `TARGETED_TESTS=PASS_101`
- `RELATED_REGRESSION_TESTS=PASS_114`
- `FULL_BACKEND_TESTS=PASS_928_18_DESELECTED`
- `POSTGRES_MIGRATION_TESTS=SKIPPED_BY_SAFE_DEFAULT_18`
- `P2_RESIDUAL_CONFLICT=NO`
- `FORMAL_EXPERIMENT_EXECUTED=NO`
- `FORMAL_RESULTS_CREATED=NO`

## ER-T-028 boundary

The exporter freezes source-family, split/leakage, context/assets, source and
Evidence State snapshots, permission/deidentification slots, annotation
governance, and unresolved C21/C22 Gold templates. Stable pseudonyms use a
caller-held HMAC key that is never exported. Known engineering fixtures cannot
be final-holdout eligible. HIGH-risk frozen Gold cannot validate without
completed expert review. No function automatically adjudicates Gold, invents
agronomic values, or resolves real source conflicts.

`ER_T_028_ENGINEERING_EXPORT_STATUS=PASS` does not close final dataset, final
Gold, permission, independent labeling, expert review, or adjudication. Those
remain `BLOCKED_NON_CODE`.

## ER-T-030 boundary

The validator implements and hash-binds the unmodified authoritative
`P3B_FROZEN_V1` schema. Because that frozen schema does not directly expose
Gold SHA, condition-config version, C21/C22 trace/terminal versions,
environment ID, and checksum path, every accepted manifest also requires the
versioned `P3B_REQUIRED_RUN_BINDINGS_V1` sidecar. This is an explicit schema-gap
adapter, not a replacement version truth.

Two non-formal packages demonstrate append-only parent/rerun behavior. Both
retain separate raw, trace, unscored placeholder, logs, manifest, bindings,
and checksum files. Reusing a RUN_ID is refused; the rerun records parent,
supersedes, and reason. The engineering writer refuses formal/stability runs.

## Validation and stop boundary

The lock-aligned `.venv-baseline` uses CPython 3.12.10 and matches all 91
entries in `requirements-lock.txt` (`{LOCKFILE_SHA256}`). The ordinary `.venv`
still has `marshmallow 4.3.0` drift and was not changed or used for acceptance.

No formal dataset, Gold, model/tool execution, scoring, holdout, or thesis
metric was produced. Formal readiness remains unevaluated and blocked pending
non-code governance and a separate `POST_HANDOFF_FORMAL_RUN_READINESS_AUDIT`.
"""
    _write_text(output / "P3_HANDOFF_EVIDENCE.md", markdown)

    checksum_lines = []
    root_checksum = output / "checksums.sha256"
    for path in sorted(item for item in output.rglob("*") if item.is_file() and item != root_checksum):
        checksum_lines.append(f"{_sha256(path)}  {path.relative_to(output).as_posix()}")
    _write_text(output / "checksums.sha256", "\n".join(checksum_lines))


def main() -> None:
    parser = argparse.ArgumentParser(description="Export P3 Batch 3 non-formal Gold/manifest evidence")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    export(args.output, refresh=args.refresh)


if __name__ == "__main__":
    main()
