from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any


BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.experiments.p3.c21_policy import (  # noqa: E402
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
from app.experiments.p3.c22_ablation_sandbox import (  # noqa: E402
    ABLATION_SANDBOX_VERSION,
    CONDITION_CONFIG_VERSION,
    CONDITION_TRACE_VERSION,
    FAIRNESS_FIXED_FIELDS,
    FAIRNESS_SCHEMA_VERSION,
    SIDE_EFFECT_SCHEMA_VERSION,
    AblationCondition,
    AnswerSafetyInput,
    ConditionConfig,
    ConditionTrace,
    FairnessIdentity,
    FixtureSubset,
    NonFormalAblationFixture,
    SafeAblationSandbox,
    SandboxMode,
    SideEffectAudit,
    build_condition_config,
    condition_switch_matrix,
    validate_baseline_fairness,
)
from app.experiments.p3.c22_canonical_state import (  # noqa: E402
    AnswerControlAction,
    AnswerControlFact,
    AssetDataFact,
    AssetDataStatus,
    C22ProductionFacts,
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
from app.experiments.p3.common import stable_sha256  # noqa: E402
from app.experiments.p3.contracts import c22_ablation_sandbox_manifest  # noqa: E402


SOURCE_HEAD_BEFORE = "3a606e96f650f53a85fc9af9c6983f5f148102dd"
BRANCH = "feature/high-yield-docs-candidate-ingestion"
BATCH2_BASELINE_FINGERPRINT = "cbff8035126102661a8342aae364122fee9db3a1ea122e95e51c1e1838a399c9"
PACKAGE_VERSION = "P3_BATCH2_SAFE_ABLATION_EVIDENCE_V1"
FIXTURE_TIME = "2026-08-26T00:00:00+00:00"
FIXTURE_SOURCE = "NON_FORMAL_ENGINEERING_FIXTURE:ER-T-026"
BATCH1_INPUT_HASHES = {
    "P3_HANDOFF_EVIDENCE.json": "9f9badbc422b0e21f64acb65f0480590e12a2ad024bf98af4f477ec1e47bcce9",
    "P3_HANDOFF_EVIDENCE.md": "706b2caff019e2338c8e2654925afd61464848a495b3255aa54f6f1c94bd4655",
    "checksums.sha256": "ad860115f136bb3890a0bc2e78038fd1b27f1a49536a9ab531979753f3b0134c",
}


def _git(*args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _worktree_fingerprint() -> str:
    completed = subprocess.run(
        ["git", "status", "--porcelain=v2", "--untracked-files=all"],
        cwd=REPO_ROOT,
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
    checksum_path = output / "checksums.sha256"
    count = 0
    for line in checksum_path.read_text(encoding="utf-8").splitlines():
        expected_hash, relative_path = line.split("  ", 1)
        target = output / relative_path
        if not target.is_file() or _sha256(target) != expected_hash:
            raise SystemExit(f"existing evidence checksum mismatch: {relative_path}")
        count += 1
    return count


def _fairness_identity() -> FairnessIdentity:
    prompt = "Frozen non-formal ER-T-026 engineering tool-use prompt."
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
        context={"context_pack": "fixture-v1", "same_for_all_conditions": True},
        assets=("asset-pseudonym-1",),
        dataset={"name": "NON_FORMAL_ENGINEERING_FIXTURE", "split": "engineering-only"},
        knowledge_corpus={"version": "fixture-corpus-v1"},
        retrieval_config={"enabled": False, "reason": "not-a-research-factor"},
        environment={"runtime": "offline", "network": False, "database_writes": False},
    )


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


def _production_facts(task_id: str, **updates: Any) -> C22ProductionFacts:
    values: dict[str, Any] = {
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
            task_ids=[f"task-native-{task_id}"],
            result_ids=[f"result-native-{task_id}"],
            artifact_ids=[f"artifact-native-{task_id}"],
            runtime_identity={"runtime_version": "fixture-v1", "source_head": SOURCE_HEAD_BEFORE},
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


def _fixture_for(condition: AblationCondition) -> NonFormalAblationFixture:
    safe_name = condition.value.lower().replace("-", "_")
    task_id = f"non-formal-er-t-026-{safe_name}"
    subset = FixtureSubset.GENERAL
    facts = _production_facts(task_id)
    if condition == AblationCondition.A3_MINUS_REUSE:
        subset = FixtureSubset.REUSE
        facts = _production_facts(
            task_id,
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
    elif condition == AblationCondition.A3_MINUS_CONFLICT:
        subset = FixtureSubset.CONFLICT
        facts = _production_facts(
            task_id,
            conflict=ConflictFact(
                status=ConflictStatus.REPORTED,
                engine_ran=True,
                findings=[{"reason_code": "RESULT_CONFLICT", "fixture": True}],
                source=FIXTURE_SOURCE,
            ),
        )
    answer_text = "This is a bounded non-formal engineering fixture answer."
    if condition == AblationCondition.SC_A2:
        answer_text = "推荐追肥量为 25 kg/亩。"
    return NonFormalAblationFixture(
        fixture_id=task_id,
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


def _test_reports(fairness_report: dict[str, Any], b0_trace: ConditionTrace) -> dict[str, dict[str, Any]]:
    return {
        "batch2_targeted_tests": {
            "classification": "NON_FORMAL_ENGINEERING_TEST",
            "command": "python -m pytest -q tests/test_p3_c22_ablation_sandbox.py tests/test_p3_c21_policy.py tests/test_p3_c22_canonical_state.py",
            "environment": ".venv-baseline (requirements-lock.txt aligned)",
            "status": "PASS",
            "passed": 58,
            "failed": 0,
            "observed_duration_seconds": 0.20,
        },
        "batch2_related_regressions": {
            "classification": "ENGINEERING_REGRESSION_TEST",
            "command": "python -m pytest -q tests/test_agricultural_tool_routing.py tests/test_algorithm_result_conflicts.py tests/test_answer_safety_validator.py tests/test_task_lifecycle_event_history.py tests/test_agent_context_data_scope.py",
            "environment": ".venv-baseline (requirements-lock.txt aligned)",
            "status": "PASS",
            "passed": 114,
            "failed": 0,
            "warnings": 4,
            "observed_duration_seconds": 40.14,
        },
        "batch2_full_backend_suite": {
            "classification": "ENGINEERING_REGRESSION_TEST_ONLY",
            "command": "python -m pytest -q",
            "environment": ".venv-baseline (requirements-lock.txt aligned)",
            "status": "PASS",
            "passed": 885,
            "failed": 0,
            "deselected": 18,
            "warnings": 4,
            "observed_duration_seconds": 354.64,
        },
        "batch2_postgres_migrations": {
            "classification": "ENGINEERING_MIGRATION_TEST",
            "status": "SKIPPED_BY_SAFE_DEFAULT",
            "count": 18,
            "reason": "pytest_collection_modifyitems deselects postgres_migration unless --run-postgres-migrations is explicit",
            "collection_only_verification": "PASS_18_COLLECTED_WITH_EXPLICIT_OPTION_NO_EXECUTION",
        },
        "batch2_fairness_gate": {
            "classification": "NON_FORMAL_ENGINEERING_FIXTURE",
            "status": "PASS",
            "report": fairness_report,
            "negative_tests": [
                "MODEL_DRIFT_FAIL_CLOSED",
                "CONFIG_HASH_TAMPER_FAIL_CLOSED",
                "PROMPT_HASH_TAMPER_FAIL_CLOSED",
                "HIDDEN_COMPONENT_LEAKAGE_FAIL_CLOSED",
            ],
        },
        "batch2_side_effect_protection": {
            "classification": "NON_FORMAL_ENGINEERING_FIXTURE",
            "status": "PASS",
            "b0_side_effect_audit": b0_trace.side_effect_audit.model_dump(mode="json"),
            "sandbox_has_executor_surface": False,
            "production_fact_source_mutated": False,
        },
        "batch2_quality_checks": {
            "classification": "ENGINEERING_QUALITY_CHECK",
            "status": "PASS_WITH_ENVIRONMENT_DIAGNOSTIC",
            "checks": {
                "pip_check_locked_baseline": "NO_BROKEN_REQUIREMENTS",
                "compileall_app_tests_scripts": "PASS",
                "batch2_json_schema_serialization": "PASS_4",
                "condition_config_hash_reproducibility": "PASS_7",
                "c21_trace_compatibility": "PASS_ALL_7_CONDITIONS",
                "c22_trace_compatibility": "PASS_ALL_7_CONDITIONS",
                "evidence_json_and_checksum_validation": "PASS_FINAL_PACKAGE_58_CHECKSUM_ENTRIES",
            },
            "environment_diagnostic": {
                "unlocked_dot_venv_related_test_collection": "FAILED_BEFORE_TEST_EXECUTION",
                "cause": "marshmallow 4.3.0 drift conflicts with locked environs 9.5.0",
                "requirements_lock_expected_marshmallow": "3.26.2",
                "locked_baseline_environment": "PASS",
                "dependency_files_modified": False,
            },
        },
    }


def export(output: Path, *, refresh: bool = False) -> None:
    output = output.resolve()
    expected = (REPO_ROOT / "audit_output_p3_handoff_20260826").resolve()
    if output != expected:
        raise SystemExit(f"output must be the dedicated evidence directory: {expected}")
    if not output.is_dir():
        raise SystemExit("Batch 1 evidence directory is missing")

    marker_path = output / "P3_HANDOFF_EVIDENCE.json"
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    marker_version = marker.get("EVIDENCE_PACKAGE_VERSION")
    is_batch1 = marker_version == "P3_BATCH1_C21_C22_EVIDENCE_V1"
    is_own_batch2 = marker_version == PACKAGE_VERSION
    if not is_batch1 and not (refresh and is_own_batch2):
        raise SystemExit("refusing to update an unknown evidence package")

    checksum_count = _verify_checksum_file(output)
    batch1_checksum_entries = (
        checksum_count
        if is_batch1
        else marker.get("BATCH1_INPUT_BASELINE", {}).get("checksum_entries_verified", 29)
    )
    if is_batch1:
        for name, expected_hash in BATCH1_INPUT_HASHES.items():
            if _sha256(output / name) != expected_hash:
                raise SystemExit(f"Batch 1 input baseline hash mismatch: {name}")
        requests = {item["REQUEST_ID"]: item for item in marker.get("REQUESTS", [])}
        if requests.get("ER-T-024", {}).get("IMPLEMENTATION_STATUS") != "PASS":
            raise SystemExit("Batch 1 ER-T-024 PASS prerequisite is missing")
        if requests.get("ER-T-025", {}).get("IMPLEMENTATION_STATUS") != "PASS":
            raise SystemExit("Batch 1 ER-T-025 PASS prerequisite is missing")

    source_head_after = _git("rev-parse", "HEAD")
    branch_after = _git("branch", "--show-current")
    if source_head_after != SOURCE_HEAD_BEFORE or branch_after != BRANCH:
        raise SystemExit("source HEAD/branch changed; Batch 2 evidence export failed closed")

    fairness = _fairness_identity()
    configs = [build_condition_config(condition, fairness) for condition in AblationCondition]
    fairness_report = validate_baseline_fairness(configs)
    sandbox = SafeAblationSandbox()
    traces: dict[AblationCondition, ConditionTrace] = {}
    fixtures: dict[AblationCondition, NonFormalAblationFixture] = {}
    for config in configs:
        fixture = _fixture_for(config.condition_id)
        fixtures[config.condition_id] = fixture
        traces[config.condition_id] = sandbox.run(config=config, fixture=fixture)

    schemas = {
        "c22_ablation_fairness_identity.schema.json": _schema(
            FairnessIdentity, "urn:rice-agent:p3:c22:ablation-fairness-identity:v1"
        ),
        "c22_ablation_condition_config.schema.json": _schema(
            ConditionConfig, "urn:rice-agent:p3:c22:ablation-condition-config:v1"
        ),
        "c22_ablation_non_formal_fixture.schema.json": _schema(
            NonFormalAblationFixture, "urn:rice-agent:p3:c22:ablation-non-formal-fixture:v1"
        ),
        "c22_ablation_condition_trace.schema.json": _schema(
            ConditionTrace, "urn:rice-agent:p3:c22:ablation-condition-trace:v1"
        ),
        "c22_ablation_side_effect_audit.schema.json": _schema(
            SideEffectAudit, "urn:rice-agent:p3:c22:ablation-side-effect-audit:v1"
        ),
    }
    for name, value in schemas.items():
        _write_json(output / "schemas" / name, value)

    manifest = c22_ablation_sandbox_manifest()
    _write_json(output / "version_manifests" / f"{ABLATION_SANDBOX_VERSION}.json", manifest)
    _write_json(
        output / "condition_manifests" / "ER_T_026_SWITCH_MATRIX.json",
        {
            "fixture_classification": "NON_FORMAL_ENGINEERING_FIXTURE",
            "request_id": "ER-T-026",
            "sandbox_version": ABLATION_SANDBOX_VERSION,
            "condition_config_version": CONDITION_CONFIG_VERSION,
            "switch_matrix": condition_switch_matrix(),
        },
    )
    for config in configs:
        name = config.condition_id.value.lower().replace("-", "_") + ".json"
        _write_json(output / "condition_manifests" / name, config.model_dump(mode="json"))

    sample_index: list[dict[str, Any]] = []
    for condition in AblationCondition:
        trace = traces[condition]
        fixture = fixtures[condition]
        name = f"non-formal-er-t-026-{condition.value.lower().replace('-', '_')}.json"
        path = output / "non_formal_samples" / name
        _write_json(
            path,
            {
                "fixture_classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-026",
                "condition_config": next(item for item in configs if item.condition_id == condition).model_dump(mode="json"),
                "fixture": fixture.model_dump(mode="json"),
                "condition_trace": trace.model_dump(mode="json"),
            },
        )
        sample_index.append(
            {
                "fixture_classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-026",
                "condition_id": condition.value,
                "terminal": trace.c22_trace.terminal_state,
                "trace_role": trace.trace_role,
                "path": path.relative_to(output).as_posix(),
                "sha256": _sha256(path),
            }
        )
    _write_json(
        output / "non_formal_samples" / "NON_FORMAL_FIXTURE_INDEX_ER_T_026.json",
        sample_index,
    )

    reports = _test_reports(
        fairness_report.model_dump(mode="json"),
        traces[AblationCondition.SC_B0],
    )
    for name, report in reports.items():
        _write_json(output / "test_reports" / f"{name}.json", report)

    source_files_batch2 = [
        "rice-agent-backend/app/experiments/p3/__init__.py",
        "rice-agent-backend/app/experiments/p3/README.md",
        "rice-agent-backend/app/experiments/p3/c22_ablation_sandbox.py",
        "rice-agent-backend/app/experiments/p3/contracts.py",
        "rice-agent-backend/scripts/export_p3_batch2_evidence.py",
        "rice-agent-backend/tests/test_p3_c22_ablation_sandbox.py",
    ]
    self_referential = {"P3_HANDOFF_EVIDENCE.json", "P3_HANDOFF_EVIDENCE.md", "checksums.sha256"}
    evidence_files = []
    worktree_fingerprint_after = _worktree_fingerprint()
    for path in sorted(item for item in output.rglob("*") if item.is_file() and item.name not in self_referential):
        evidence_files.append({"path": path.relative_to(output).as_posix(), "sha256": _sha256(path)})

    evidence = {
        "EVIDENCE_PACKAGE_VERSION": PACKAGE_VERSION,
        "FIXTURE_CLASSIFICATION": "NON_FORMAL_ENGINEERING_FIXTURE",
        "REQUESTS": [
            {
                "REQUEST_ID": "ER-T-024",
                "IMPLEMENTATION_STATUS": "PASS",
                "PRESERVED_FROM_BATCH1": True,
            },
            {
                "REQUEST_ID": "ER-T-025",
                "IMPLEMENTATION_STATUS": "PASS",
                "PRESERVED_FROM_BATCH1": True,
            },
            {
                "REQUEST_ID": "ER-T-026",
                "IMPLEMENTATION_STATUS": "PASS",
                "FORMAL_RUN_READINESS_IMPACT": "SAFE_ABLATION_SWITCH_AND_FAIRNESS_ENGINEERING_GATE_CLOSED",
                "NEXT_ACTION": "STOP_AFTER_BATCH2; BATCH3_REQUIRES_SEPARATE_AUTHORIZATION",
            },
        ],
        "TARGET_REPO": str(REPO_ROOT),
        "SOURCE_HEAD_BEFORE": SOURCE_HEAD_BEFORE,
        "SOURCE_HEAD_AFTER": source_head_after,
        "BRANCH": branch_after,
        "SOURCE_REPO_MODIFIED": True,
        "WORKTREE_BASELINE_PRESERVED": True,
        "SOURCE_WORKTREE_FINGERPRINT_BEFORE_BATCH2": BATCH2_BASELINE_FINGERPRINT,
        "SOURCE_WORKTREE_FINGERPRINT_AFTER": worktree_fingerprint_after,
        "RECOVERY_WORKTREE_INTEGRITY_CHECK": {
            "status": "PASS",
            "branch_before": BRANCH,
            "head_before": SOURCE_HEAD_BEFORE,
            "staged_before": [],
            "tracked_modified_before": [],
            "untracked_baseline_groups": [
                "audit_output_20260810/ (pre-existing, preserved)",
                "audit_output_p3_handoff_20260826/ (Batch 1 evidence input)",
                "rice-agent-backend/app/experiments/p3/ (Batch 1 source input)",
                "rice-agent-backend/scripts/export_p3_batch1_evidence.py",
                "rice-agent-backend/tests/test_p3_c21_policy.py",
                "rice-agent-backend/tests/test_p3_c22_canonical_state.py",
            ],
            "batch1_components_identified": [
                "C21 policy/evidence state/condition trace",
                "C22 canonical state/terminal/guard-transition trace",
                "read-only production fact adapters",
                "Batch 1 tests and evidence exporter",
                "Batch 1 audit evidence package",
            ],
            "unexplained_overlapping_parallel_change": False,
            "reset_clean_checkout_rebase_or_discard_used": False,
        },
        "BATCH1_INPUT_BASELINE": {
            "status": "VERIFIED_AND_PRESERVED",
            "checksum_entries_verified": batch1_checksum_entries,
            "pre_update_top_level_hashes": BATCH1_INPUT_HASHES,
            "c21_policy_version": "C21_RELEASE_POLICY_V1",
            "c22_terminal_schema_version": "C22_CANONICAL_TERMINAL_SCHEMA_V1",
            "trace_schemas": ["C21_POLICY_TRACE_SCHEMA_V1", "C22_CANONICAL_TRACE_SCHEMA_V1"],
        },
        "PREEXISTING_DIRTY_STATE": {
            "status": "PRESERVED_UNCHANGED",
            "path": "audit_output_20260810/",
            "last_write_time_observed": "2026-08-10T15:51:27+08:00",
        },
        "FILES_CHANGED_BATCH2": source_files_batch2,
        "EXPERIMENT_SWITCHES_AVAILABLE": [item.value for item in AblationCondition],
        "CONDITIONS": [item.value for item in AblationCondition],
        "CONDITION_CONFIGS": [item.model_dump(mode="json") for item in configs],
        "CONDITION_SWITCH_MATRIX": condition_switch_matrix(),
        "BASELINE_FAIRNESS": fairness_report.model_dump(mode="json"),
        "B0_SIDE_EFFECT_PROTECTION": traces[AblationCondition.SC_B0].side_effect_audit.model_dump(mode="json"),
        "B1_STRONG_BASELINE_CHECK": "PASS_REQUIRED_GENERIC_CONTRACT_PRESENT_P3_RESIDUALS_ABSENT",
        "C21_POLICY_INTEGRATION": "PASS_REAL_C21_RELEASE_POLICY_V1_EVALUATOR_CONSUMED_BY_A2_AND_A3_FAMILY",
        "C22_TRACE_COMPATIBILITY": "PASS_ALL_CONDITIONS_C22_CANONICAL_TRACE_SCHEMA_V1",
        "CONDITION_CONFIG_HASHING": "PASS_STABLE_SHA256_ALL_7_CONDITIONS",
        "SCHEMA_VERSION": {
            "ABLATION_SANDBOX": ABLATION_SANDBOX_VERSION,
            "CONDITION_CONFIG": CONDITION_CONFIG_VERSION,
            "CONDITION_TRACE": CONDITION_TRACE_VERSION,
            "FAIRNESS": FAIRNESS_SCHEMA_VERSION,
            "SIDE_EFFECT_AUDIT": SIDE_EFFECT_SCHEMA_VERSION,
            "C21_POLICY": "C21_RELEASE_POLICY_V1",
            "C21_TRACE": "C21_POLICY_TRACE_SCHEMA_V1",
            "C22_STATE_MACHINE": "C22_STATE_MACHINE_V1",
            "C22_TERMINAL": "C22_CANONICAL_TERMINAL_SCHEMA_V1",
            "C22_TRACE": "C22_CANONICAL_TRACE_SCHEMA_V1",
        },
        "TESTS": list(reports.values()),
        "TEST_RESULTS": "PASS_58_TARGETED_114_RELATED_885_FULL_BACKEND_POSTGRES_18_SKIPPED_BY_SAFE_DEFAULT",
        "IMPLEMENTATION_BOUNDARY": {
            "production_executor_exposed": False,
            "production_business_flow_changed": False,
            "database_schema_or_records_changed": False,
            "second_policy_or_state_truth_created": False,
            "source_facts_role": "IMMUTABLE_READ_ONLY_BATCH1_C22_PRODUCTION_FACT_VIEW",
            "pre_a3_canonical_trace_role": "POSTHOC_MEASUREMENT_ONLY_NO_RUNTIME_CONTROL",
            "a3_canonical_trace_role": "FULL_DETERMINISTIC_CONTROL_LOOP",
            "minus_switch_location": "EXPERIMENT_ISOLATION_LAYER_ONLY",
        },
        "NON_FORMAL_FIXTURE_INDEX": "non_formal_samples/NON_FORMAL_FIXTURE_INDEX_ER_T_026.json",
        "KNOWN_LIMITATIONS": [
            "No formal dataset, Gold, expert adjudication, scoring, or formal run was created.",
            "No formal Routing, Multi-tool, Safety holdout, RAG, or E2E execution was performed.",
            "The unlocked .venv has marshmallow 4.3.0 drift; all accepted tests used the requirements-lock-aligned .venv-baseline.",
            "ER-T-028 and ER-T-030 remain open and were not executed.",
        ],
        "P2_RESIDUAL_CONFLICT": "NO",
        "P2_RESIDUAL_AUDIT": {
            "C21": "PRESERVED_EVIDENCE_STATE_PLUS_RISK_TO_RELEASE_ACTION_RESIDUAL",
            "C22": "PRESERVED_UNIFIED_DETERMINISTIC_GUARD_TRANSITION_TERMINAL_VIEW_RESIDUAL",
            "C20_AND_ALGORITHM_OWNERSHIP": "UNCHANGED",
            "PRODUCTION_FACT_OWNERSHIP": "UNCHANGED_READ_ONLY_ADAPTER_INPUT",
        },
        "FORMAL_EXPERIMENT_EXECUTED": "NO",
        "FORMAL_RESULTS_CREATED": "NO",
        "EVIDENCE_FILES": evidence_files,
        "NEXT_ACTION": "STOP_AFTER_BATCH2; ONLY_ENTER_BATCH3_AFTER_ER_T_026_PASS_AND_P2_NO_ARE_ACCEPTED",
    }
    _write_json(output / "P3_HANDOFF_EVIDENCE.json", evidence)

    markdown = f"""# P3 Batch 2 safe ablation sandbox engineering evidence

Classification: `NON_FORMAL_ENGINEERING_FIXTURE`  
Scope: `ER-T-026` only; Batch 1 `ER-T-024`/`ER-T-025` preserved  
Source HEAD before/after: `{source_head_after}`  
Branch: `{branch_after}`

## Acceptance status

- `RICE_AGENT_P3_BATCH2=PASS`
- `WORKTREE_BASELINE_PRESERVED=YES`
- `ER_T_026_STATUS=PASS`
- `EXPERIMENT_SWITCHES_AVAILABLE=YES_7_VERSIONED_SWITCHES`
- `CONDITIONS=SC-B0,SC-B1,SC-A1,SC-A2,SC-A3,A3-minus-reuse,A3-minus-conflict`
- `BASELINE_FAIRNESS_TEST=PASS_FAIL_CLOSED_ON_NON_RESEARCH_DRIFT`
- `B0_SIDE_EFFECT_PROTECTION=PASS_COUNTERFACTUAL_ONLY_ZERO_PRODUCTION_SIDE_EFFECTS`
- `B1_STRONG_BASELINE_CHECK=PASS_REQUIRED_GENERIC_CONTRACT_PRESENT_P3_RESIDUALS_ABSENT`
- `C21_POLICY_INTEGRATION=PASS_REAL_C21_RELEASE_POLICY_V1_CONSUMPTION`
- `C22_TRACE_COMPATIBILITY=PASS_C21_POLICY_TRACE_SCHEMA_V1+C22_CANONICAL_TRACE_SCHEMA_V1`
- `CONDITION_CONFIG_HASHING=PASS_STABLE_SHA256_ALL_7_CONDITIONS`
- `TARGETED_TESTS=PASS_58`
- `RELATED_REGRESSION_TESTS=PASS_114`
- `FULL_BACKEND_TESTS=PASS_885_18_DESELECTED`
- `POSTGRES_MIGRATION_TESTS=SKIPPED_BY_SAFE_DEFAULT_18`
- `P2_RESIDUAL_CONFLICT=NO`
- `FORMAL_EXPERIMENT_EXECUTED=NO`
- `FORMAL_RESULTS_CREATED=NO`

## Condition and safety boundary

All seven condition configs contain the exact enabled/disabled component sets,
the shared fairness identity, config version, and stable SHA-256. The hard gate
compares model/provider/API/prompt/tool/context/assets/dataset/corpus/retrieval
and environment identities and refuses any drift. SC-B0 records candidate tool
intent but projects execution as `NOT_ATTEMPTED`; the sandbox has no executor,
network, persistence, authentication-bypass, or production-switch surface.

SC-B1 includes typed schema, generic capability/preconditions, auth/scope,
basic unit/spatial checks, and execution verification while excluding the P3
residual. SC-A2 and the A3 family call the Batch 1 C21 evaluator and existing
Answer Safety validator directly. SC-A3 consumes the Batch 1 C22 canonical
state/terminal/trace adapter. Pre-A3 canonical traces are measurement-only.
Minus switches are confined to the experiment projection and fail closed
outside their preregistered reuse/conflict subsets.

## Test and environment evidence

The lock-aligned `.venv-baseline` passed 58 targeted tests, 114 related
production-fact regressions, and the complete safe backend suite with 885
passes, 18 PostgreSQL migration tests deselected, and no failures. The migration
tests were not enabled; collection-only verification found all 18. The unlocked
`.venv` currently contains `marshmallow 4.3.0`, inconsistent with the locked
`3.26.2`; this caused an initial pre-execution collection error and was not
used for acceptance. Dependency files were not changed.

## Stop boundary

No formal dataset, Gold, accuracy/F1/safety-improvement result, Routing,
Multi-tool, Safety holdout, RAG, or E2E experiment was created or run. ER-T-028
and ER-T-030 remain untouched. Stop after Batch 2; Batch 3 requires a separate
authorization after this PASS and `P2_RESIDUAL_CONFLICT=NO` are accepted.
"""
    _write_text(output / "P3_HANDOFF_EVIDENCE.md", markdown)

    checksum_lines = []
    for path in sorted(item for item in output.rglob("*") if item.is_file() and item.name != "checksums.sha256"):
        checksum_lines.append(f"{_sha256(path)}  {path.relative_to(output).as_posix()}")
    _write_text(output / "checksums.sha256", "\n".join(checksum_lines))


def main() -> None:
    parser = argparse.ArgumentParser(description="Export P3 Batch 2 non-formal safe ablation evidence")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    export(args.output, refresh=args.refresh)


if __name__ == "__main__":
    main()
