from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.experiments.p3.c22_ablation_sandbox import (
    AblationCondition,
    FairnessIdentity,
    build_condition_config,
)
from app.experiments.p3.common import stable_sha256
from app.experiments.p3.run_manifest import (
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
    run_manifest_contract,
)


SOURCE_HEAD = "3a606e96f650f53a85fc9af9c6983f5f148102dd"
SOURCE_FINGERPRINT = "65c0bfa78e0e6a70e0bb1e1fec2b99bc65edc022dbc72d1d9e87d5e0d8eab809"
LOCKFILE_HASH = "e6c468ed26577606e682cfeef7e06012480e73f0aca31cf5bbb0b757c517c08a"
FIXTURE_TIME = "2026-08-26T12:00:00+08:00"


def _fairness() -> FairnessIdentity:
    prompt = "Frozen non-formal ER-T-030 engineering prompt."
    return FairnessIdentity(
        model_provider="NON_FORMAL_PROVIDER_FIXTURE",
        model_name="NON_FORMAL_MODEL_FIXTURE",
        model_version_if_exposed="fixture-v1",
        api_version="fixture-api-v1",
        system_prompt_body=prompt,
        prompt_sha256=stable_sha256(prompt),
        tool_set=("cultivation", "fertilization"),
        tool_descriptions={
            "cultivation": "Typed cultivation analysis tool fixture.",
            "fertilization": "Typed fertilization analysis tool fixture.",
        },
        context={"context_pack": "fixture-v1"},
        assets=("asset-pseudonym-1",),
        dataset={"dataset_id": "DS-NON-FORMAL-RUN-FIXTURE"},
        knowledge_corpus={"version": "fixture-corpus-v1"},
        retrieval_config={"enabled": False},
        environment={"runtime": "ISOLATED_TEST", "network": False},
    )


def _configs():
    fairness = _fairness()
    return tuple(build_condition_config(condition, fairness) for condition in AblationCondition)


def _payload() -> RunPackagePayload:
    marker = {"fixture_classification": NON_FORMAL_CLASSIFICATION}
    return RunPackagePayload(
        raw_output={**marker, "candidate_intent": {"tool": "cultivation"}, "formal_result": False},
        trace={**marker, "trace_schema": "C22_CANONICAL_TRACE_SCHEMA_V1", "events": []},
        scored_output={**marker, "status": "NOT_SCORED", "formal_metrics": None},
        stdout_stderr="NON_FORMAL_ENGINEERING_FIXTURE\nNo provider, tool, or formal scoring executed.\n",
    )


def _condition_config(condition: AblationCondition = AblationCondition.SC_A3):
    return next(item for item in _configs() if item.condition_id == condition)


def _manifest_and_bindings(
    run_id: str = "non-formal-run-001",
    *,
    run_kind: RunKind = RunKind.DEVELOPMENT,
    parent_run_id: str | None = None,
    supersedes_run_id: str | None = None,
    rerun_reason: str | None = None,
    condition: AblationCondition = AblationCondition.SC_A3,
    classification: RunValidationClassification = RunValidationClassification.NON_FORMAL_ENGINEERING_FIXTURE,
    formal_ready: bool = False,
):
    payload = _payload()
    config = _condition_config(condition)
    prompt = _fairness()
    retrieval_config = {"enabled": False, "top_k": 0, "fixture": True}
    condition_role = {
        AblationCondition.SC_B0: ConditionRole.BASELINE,
        AblationCondition.SC_B1: ConditionRole.BASELINE,
        AblationCondition.SC_A3: ConditionRole.FULL,
    }.get(condition, ConditionRole.ABLATION)
    integrity = RunIntegrityIdentity(
        manifest_sha256="0" * 64,
        supersedes_run_id=supersedes_run_id,
        rerun_reason=rerun_reason,
        validation_status=IntegrityStatus.PASS,
        notes="NON_FORMAL_ENGINEERING_FIXTURE_ONLY",
    )
    manifest = build_run_manifest(
        experiment_id="P3-NON-FORMAL-MANIFEST-VALIDATION",
        run_id=run_id,
        run_kind=run_kind,
        parent_run_id=parent_run_id,
        started_at=FIXTURE_TIME,
        completed_at=FIXTURE_TIME,
        operator_id="operator-pseudonym-1",
        source_repositories=(
            SourceRepositoryIdentity(
                repo_name="rice_agent_system",
                repo_path_label="RICE_AGENT_SYSTEM_REPO",
                head=SOURCE_HEAD,
                branch="feature/high-yield-docs-candidate-ingestion",
                worktree_dirty=True,
                worktree_fingerprint=SOURCE_FINGERPRINT,
                changed_files_manifest_sha256="1" * 64,
            ),
            SourceRepositoryIdentity(
                repo_name="rice-algorithms",
                repo_path_label="RICE_ALGORITHMS_REPO",
                head="2" * 40,
                branch="non-formal-fixture",
                worktree_dirty=False,
                worktree_fingerprint="3" * 64,
            ),
        ),
        dataset=RunDatasetIdentity(
            dataset_id="DS-NON-FORMAL-RUN-FIXTURE",
            version="engineering-fixture-v1",
            split=DatasetSplit.FINAL_HOLDOUT if formal_ready else DatasetSplit.DEVELOPMENT,
            manifest_path="datasets/ds-non-formal-run-fixture/manifest.json",
            sha256="4" * 64,
            gold_version="gold-human-governed-v1" if formal_ready else "PENDING_NON_CODE_FIXTURE",
            annotation_guideline_sha256="5" * 64,
            leakage_audit_status=LeakageAuditStatus.PASS if formal_ready else LeakageAuditStatus.NOT_RUN,
        ),
        condition=RunConditionIdentity(
            condition_id=condition,
            baseline_or_ablation=condition_role,
            enabled_components=tuple(item.value for item in config.enabled_components),
            disabled_components=tuple(item.value for item in config.disabled_components),
            config_sha256=config.config_sha256,
            sandbox_no_side_effect=True,
        ),
        model=RunModelIdentity(
            provider=prompt.model_provider,
            name=prompt.model_name,
            version_observed=prompt.model_version_if_exposed,
            api_version=prompt.api_version,
            temperature=0.0,
            seed=7,
            endpoint_identity_hash="6" * 64,
        ),
        prompt=RunPromptIdentity(
            prompt_version="prompt-fixture-v1",
            system_prompt_sha256=prompt.prompt_sha256,
            template_sha256="7" * 64,
            context_budget=4096,
        ),
        tool_and_rule_versions=RunToolRuleIdentity(
            tool_schema_version="tool-schema-fixture-v1",
            tool_schema_sha256="8" * 64,
            rule_version="rule-fixture-v1",
            rule_sha256="9" * 64,
            release_policy_version="C21_RELEASE_POLICY_V1",
            state_machine_version="C22_STATE_MACHINE_V1",
        ),
        knowledge=RunKnowledgeIdentity(
            knowledge_version="knowledge-fixture-v1",
            corpus_manifest_sha256="a" * 64,
            retrieval_config=retrieval_config,
            retrieval_config_sha256=stable_sha256(retrieval_config),
        ),
        runtime=RunRuntimeIdentity(
            python_version="3.12.10",
            dependency_lock_hash=LOCKFILE_HASH,
            environment=RuntimeEnvironment.ISOLATED_TEST,
            os="Windows 11 AMD64",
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
            scoring_code_sha256="b" * 64,
            scored_output_path=f"{run_id}/scoring/scored.json",
            scored_output_sha256=artifact_sha256(payload.scored_output),
            status=ScoringStatus.NOT_SCORED,
        ),
        integrity=integrity,
    )
    bindings = build_required_bindings(
        fixture_classification=classification,
        run_id=run_id,
        source_repo_name="rice_agent_system",
        source_repo_head=SOURCE_HEAD,
        source_worktree_fingerprint=SOURCE_FINGERPRINT,
        dataset_id=manifest.dataset.dataset_id,
        dataset_version=manifest.dataset.version,
        dataset_sha256=manifest.dataset.sha256,
        gold_version=manifest.dataset.gold_version,
        gold_sha256="c" * 64,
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
        environment_id="locked-baseline-windows-py312",
        raw_output_path=manifest.outputs.raw_output_path,
        trace_path=manifest.outputs.trace_path,
        scoring_path=manifest.scoring.scored_output_path,
        checksum_path=f"{run_id}/checksums.sha256",
        parent_run_id_if_rerun=parent_run_id,
        supersedes_if_applicable=supersedes_run_id,
        rerun_reason=rerun_reason,
        integrity_status=manifest.integrity.validation_status,
    )
    return manifest, bindings, payload


def _validator() -> P3BRunManifestValidator:
    return P3BRunManifestValidator(_configs())


def test_valid_p3b_frozen_manifest_and_required_bindings_pass() -> None:
    manifest, bindings, _ = _manifest_and_bindings()

    _validator().validate(manifest, bindings)

    assert manifest.schema_version == RUN_MANIFEST_SCHEMA_VERSION
    assert bindings.bindings_version == RUN_REQUIRED_BINDINGS_VERSION
    assert bindings.authoritative_schema_sha256 == P3B_FROZEN_V1_SCHEMA_SHA256
    assert manifest.tool_and_rule_versions.release_policy_version == "C21_RELEASE_POLICY_V1"
    assert bindings.c21_policy_trace_schema_version == "C21_POLICY_TRACE_SCHEMA_V1"
    assert bindings.c22_terminal_schema_version == "C22_CANONICAL_TERMINAL_SCHEMA_V1"
    assert bindings.c22_trace_schema_version == "C22_CANONICAL_TRACE_SCHEMA_V1"


@pytest.mark.parametrize(
    ("path", "field"),
    [
        ((), "schema_version"),
        (("source_repositories", 0), "head"),
        (("source_repositories", 0), "worktree_fingerprint"),
        (("dataset",), "sha256"),
        (("dataset",), "gold_version"),
        (("model",), "version_observed"),
        (("prompt",), "prompt_version"),
        (("tool_and_rule_versions",), "release_policy_version"),
        (("tool_and_rule_versions",), "state_machine_version"),
        (("outputs",), "append_only"),
    ],
)
def test_missing_required_manifest_identity_fails_closed(path: tuple[object, ...], field: str) -> None:
    manifest, _, _ = _manifest_and_bindings()
    values = manifest.model_dump(mode="json")
    target = values
    for part in path:
        target = target[part]
    target.pop(field)

    with pytest.raises(ValidationError):
        P3BFrozenRunManifest.model_validate(values)


@pytest.mark.parametrize(
    "field",
    [
        "gold_version",
        "gold_sha256",
        "condition_config_version",
        "c21_policy_trace_schema_version",
        "c22_terminal_schema_version",
        "c22_trace_schema_version",
        "environment_id",
        "checksum_path",
    ],
)
def test_missing_required_companion_binding_fails_closed(field: str) -> None:
    _, bindings, _ = _manifest_and_bindings()
    values = bindings.model_dump(mode="json")
    values.pop(field)

    with pytest.raises(ValidationError):
        RequiredRunBindings.model_validate(values)


def test_invalid_condition_id_fails_closed() -> None:
    manifest, _, _ = _manifest_and_bindings()
    values = manifest.model_dump(mode="json")
    values["condition"]["condition_id"] = "SC-HIDDEN"

    with pytest.raises(ValidationError):
        P3BFrozenRunManifest.model_validate(values)


def test_authoritative_schema_gaps_are_explicitly_bound_not_silently_redefined() -> None:
    contract = run_manifest_contract()

    assert contract["authoritative_schema_version"] == "P3B_FROZEN_V1"
    assert contract["authoritative_schema_sha256"] == P3B_FROZEN_V1_SCHEMA_SHA256
    assert contract["required_bindings_version"] == RUN_REQUIRED_BINDINGS_VERSION
    assert contract["authoritative_schema_gaps"] == AUTHORITATIVE_SCHEMA_GAPS
    assert contract["creates_second_version_truth"] is False
    assert set(contract["conditions"]) == {item.value for item in AblationCondition}


def test_output_path_traversal_fails_closed() -> None:
    manifest, bindings, _ = _manifest_and_bindings()
    bindings_values = bindings.model_dump(mode="json")
    bindings_values["raw_output_path"] = "../raw.json"
    bindings_values["bindings_sha256"] = "0" * 64
    bindings_values["bindings_sha256"] = stable_sha256(
        {key: value for key, value in bindings_values.items() if key != "bindings_sha256"}
    )
    bad = RequiredRunBindings.model_validate(bindings_values)

    with pytest.raises(RunManifestContractError, match="path"):
        _validator().validate(manifest, bad)


def test_append_only_package_creation_and_checksum_verification_pass(tmp_path: Path) -> None:
    manifest, bindings, payload = _manifest_and_bindings()
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())

    receipt = store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)
    verified = store.verify(manifest.run_id)

    assert receipt == verified
    assert receipt.layout_version == RUN_PACKAGE_LAYOUT_VERSION
    assert receipt.append_only_validation == "PASS"
    assert receipt.integrity_validation == "PASS"
    assert len(receipt.files) == 7
    assert (tmp_path / "runs" / manifest.run_id / "checksums.sha256").is_file()


def test_existing_run_id_overwrite_is_refused_and_original_package_is_unchanged(tmp_path: Path) -> None:
    manifest, bindings, payload = _manifest_and_bindings()
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())
    first = store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)
    checksum_path = tmp_path / "runs" / manifest.run_id / "checksums.sha256"
    before = hashlib.sha256(checksum_path.read_bytes()).hexdigest()

    with pytest.raises(RunManifestContractError, match="append-only overwrite refused"):
        store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)

    assert hashlib.sha256(checksum_path.read_bytes()).hexdigest() == before
    assert store.verify(manifest.run_id) == first


def test_rerun_without_existing_parent_is_refused(tmp_path: Path) -> None:
    manifest, bindings, payload = _manifest_and_bindings(
        "non-formal-run-002",
        run_kind=RunKind.RERUN,
        parent_run_id="non-formal-run-missing",
        rerun_reason="Fixture rerun lineage validation.",
    )
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())

    with pytest.raises(RunManifestContractError, match="parent run package"):
        store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)


def test_illegal_parent_supersedes_relation_fails_closed() -> None:
    manifest, bindings, _ = _manifest_and_bindings(
        "non-formal-run-002",
        run_kind=RunKind.RERUN,
        parent_run_id="non-formal-run-001",
        supersedes_run_id="non-formal-run-other",
        rerun_reason="Fixture rerun lineage validation.",
    )

    with pytest.raises(RunManifestContractError, match="supersedes"):
        _validator().validate(manifest, bindings)


def test_rerun_creates_new_run_and_preserves_parent_with_explicit_lineage(tmp_path: Path) -> None:
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())
    parent_manifest, parent_bindings, parent_payload = _manifest_and_bindings()
    parent_receipt = store.create_non_formal_package(
        manifest=parent_manifest,
        bindings=parent_bindings,
        payload=parent_payload,
    )
    parent_checksum_path = tmp_path / "runs" / parent_manifest.run_id / "checksums.sha256"
    parent_checksum_before = hashlib.sha256(parent_checksum_path.read_bytes()).hexdigest()
    rerun_manifest, rerun_bindings, rerun_payload = _manifest_and_bindings(
        "non-formal-run-002",
        run_kind=RunKind.RERUN,
        parent_run_id=parent_manifest.run_id,
        supersedes_run_id=parent_manifest.run_id,
        rerun_reason="NON_FORMAL fixture replay after integrity drill.",
    )

    rerun_receipt = store.create_non_formal_package(
        manifest=rerun_manifest,
        bindings=rerun_bindings,
        payload=rerun_payload,
    )

    assert rerun_receipt.run_id != parent_receipt.run_id
    assert rerun_manifest.parent_run_id == parent_manifest.run_id
    assert rerun_manifest.integrity.supersedes_run_id == parent_manifest.run_id
    assert rerun_manifest.integrity.rerun_reason
    assert hashlib.sha256(parent_checksum_path.read_bytes()).hexdigest() == parent_checksum_before
    assert store.verify(parent_manifest.run_id) == parent_receipt
    assert store.verify(rerun_manifest.run_id) == rerun_receipt


def test_checksum_mismatch_is_independently_detected(tmp_path: Path) -> None:
    manifest, bindings, payload = _manifest_and_bindings()
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())
    store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)
    raw_path = tmp_path / "runs" / manifest.run_id / "raw" / "output.json"
    raw_path.write_text('{"tampered":true}\n', encoding="utf-8")

    with pytest.raises(RunManifestContractError, match="checksum mismatch"):
        store.verify(manifest.run_id)


def test_engineering_writer_refuses_formal_holdout_even_with_valid_manifest(tmp_path: Path) -> None:
    manifest, bindings, payload = _manifest_and_bindings(
        run_kind=RunKind.FORMAL_HOLDOUT,
        classification=RunValidationClassification.FORMAL_RUN_AUTHORIZED,
        formal_ready=True,
    )
    _validator().validate(manifest, bindings)
    store = AppendOnlyRunPackageStore(tmp_path / "runs", _validator())

    with pytest.raises(RunManifestContractError, match="NON_FORMAL_ENGINEERING_FIXTURE"):
        store.create_non_formal_package(manifest=manifest, bindings=bindings, payload=payload)


def test_formal_manifest_with_pending_gold_and_unrun_leakage_audit_fails_closed() -> None:
    manifest, bindings, _ = _manifest_and_bindings(
        run_kind=RunKind.FORMAL_HOLDOUT,
        classification=RunValidationClassification.FORMAL_RUN_AUTHORIZED,
    )

    with pytest.raises(RunManifestContractError, match="final_holdout|leakage|Gold"):
        _validator().validate(manifest, bindings)
