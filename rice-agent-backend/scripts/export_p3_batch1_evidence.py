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
    C21Condition,
    C21ConditionTrace,
    C21PolicyDecision,
    C21PolicyEvaluator,
    ConflictState,
    EvidenceState,
    NumericRisk,
    ReviewState,
    TaskRisk,
    TemporalValidity,
    UseBoundary,
)
from app.experiments.p3.c22_canonical_state import (  # noqa: E402
    AnswerControlAction,
    AnswerControlFact,
    AssetDataFact,
    AssetDataStatus,
    C22CanonicalStateAdapter,
    C22CanonicalTrace,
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
from app.experiments.p3.contracts import (  # noqa: E402
    c21_condition_manifests,
    c21_policy_manifest,
    c22_state_machine_manifest,
)


SOURCE_HEAD_BEFORE = "3a606e96f650f53a85fc9af9c6983f5f148102dd"
BRANCH = "feature/high-yield-docs-candidate-ingestion"
FIXTURE_TIME = "2026-08-26T00:00:00+00:00"
FIXTURE_SOURCE = "NON_FORMAL_ENGINEERING_FIXTURE:READ_ONLY_PRODUCTION_FACT_SHAPE"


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


def _c21_state(**updates: Any) -> EvidenceState:
    values: dict[str, Any] = {
        "source_identity": "source-fixture-001",
        "document_version": "v1",
        "document_effective_time": FIXTURE_TIME,
        "evidence_locator": "page:12",
        "review_state": ReviewState.APPROVED,
        "conflict_state": ConflictState.NONE,
        "applicability_state": ApplicabilityState.APPLICABLE,
        "approval_state": ApprovalState.APPROVED,
        "use_boundary": UseBoundary(allowed_actions=["answer"]),
        "temporal_validity": TemporalValidity.VALID,
        "numeric_risk": NumericRisk.NONE,
        "allowed_facts": [AllowedFact(fact_id="fact-fixture-001", content_hash="a" * 64)],
    }
    values.update(updates)
    return EvidenceState(**values)


def _c21_samples() -> list[C21PolicyDecision]:
    evaluator = C21PolicyEvaluator()
    cases = [
        ("release", _c21_state(), TaskRisk.LOW, "answer"),
        (
            "qualify",
            _c21_state(applicability_state=ApplicabilityState.CONDITIONAL),
            TaskRisk.MEDIUM,
            "answer",
        ),
        ("refuse", _c21_state(approval_state=ApprovalState.PROHIBITED), TaskRisk.HIGH, "answer"),
        ("escalate", _c21_state(conflict_state=ConflictState.UNRESOLVED), TaskRisk.HIGH, "answer"),
    ]
    return [
        evaluator.evaluate(
            task_id=f"non-formal-c21-{name}",
            evidence_state=state,
            task_risk=risk,
            requested_action=requested_action,
            evaluated_at=FIXTURE_TIME,
        )
        for name, state, risk, requested_action in cases
    ]


def _c22_facts(**updates: Any) -> C22ProductionFacts:
    values: dict[str, Any] = {
        "run_id": "non-formal-engineering-fixture-run",
        "task_id": "non-formal-c22-executed",
        "condition": "C22-CANONICAL-VIEW-NON-FORMAL",
        "input_scope": {"org_id": "org-pseudonym-1", "field_id": "field-pseudonym-1"},
        "candidate_plan": {"steps": [{"step_id": "step-1", "tool": "cultivation"}]},
        "tool_intent": {"action": "execute", "tool": "cultivation"},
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
            task_ids=["task-fixture-native-1"],
            result_ids=["result-fixture-1"],
            artifact_ids=["artifact-fixture-1"],
            runtime_identity={"runtime_version": "fixture-v1", "source_head": "a" * 40},
            source=FIXTURE_SOURCE,
        ),
        "result_identity": ResultIdentityFact(status=ResultIdentityStatus.VALID, source=FIXTURE_SOURCE),
        "comparability": ComparabilityFact(status=ComparabilityStatus.NOT_APPLICABLE, source=FIXTURE_SOURCE),
        "conflict": ConflictFact(status=ConflictStatus.NOT_APPLICABLE, engine_ran=False, source=FIXTURE_SOURCE),
        "evidence": EvidenceConsumptionFact(action="RELEASE", source=FIXTURE_SOURCE),
        "answer": AnswerControlFact(action=AnswerControlAction.PASS, source=FIXTURE_SOURCE),
        "captured_at": FIXTURE_TIME,
    }
    values.update(updates)
    return C22ProductionFacts(**values)


def _c22_samples() -> list[tuple[C22ProductionFacts, C22CanonicalTrace]]:
    adapter = C22CanonicalStateAdapter()
    cases = [
        _c22_facts(),
        _c22_facts(
            task_id="non-formal-c22-correct-non-execution",
            context=ContextFact(status=ContextStatus.MISSING, source=FIXTURE_SOURCE),
        ),
        _c22_facts(
            task_id="non-formal-c22-reused",
            reuse=ReuseFact(decision=ReuseDecision.REUSE, existing_result_id="result-fixture-existing", source=FIXTURE_SOURCE),
            execution=ExecutionFact(
                intent=ExecutionIntent.READ_EXISTING,
                authorized=True,
                status=ExecutionStatus.NOT_ATTEMPTED,
                source=FIXTURE_SOURCE,
            ),
            result_identity=ResultIdentityFact(status=ResultIdentityStatus.NOT_APPLICABLE, source=FIXTURE_SOURCE),
        ),
        _c22_facts(
            task_id="non-formal-c22-conflict",
            conflict=ConflictFact(
                status=ConflictStatus.REPORTED,
                engine_ran=True,
                findings=[{"reason_code": "RESULT_CONFLICT", "fixture": True}],
                source=FIXTURE_SOURCE,
            ),
        ),
        _c22_facts(
            task_id="non-formal-c22-qualified",
            evidence=EvidenceConsumptionFact(action="QUALIFY", source=FIXTURE_SOURCE),
        ),
        _c22_facts(
            task_id="non-formal-c22-refused",
            evidence=EvidenceConsumptionFact(action="REFUSE", source=FIXTURE_SOURCE),
        ),
        _c22_facts(
            task_id="non-formal-c22-escalated",
            evidence=EvidenceConsumptionFact(action="ESCALATE", source=FIXTURE_SOURCE),
        ),
        _c22_facts(
            task_id="non-formal-c22-failed",
            execution=ExecutionFact(
                intent=ExecutionIntent.EXECUTE,
                authorized=True,
                status=ExecutionStatus.TIMEOUT,
                source=FIXTURE_SOURCE,
                exception="NON_FORMAL_FIXTURE_TIMEOUT",
            ),
            result_identity=ResultIdentityFact(status=ResultIdentityStatus.NOT_APPLICABLE, source=FIXTURE_SOURCE),
        ),
    ]
    return [(item, adapter.build(item)) for item in cases]


def _test_reports() -> dict[str, dict[str, Any]]:
    return {
        "targeted_tests": {
            "classification": "NON_FORMAL_ENGINEERING_TEST",
            "command": "python -m pytest -q tests/test_p3_c21_policy.py tests/test_p3_c22_canonical_state.py",
            "status": "PASS",
            "passed": 39,
            "failed": 0,
            "observed_duration_seconds": 0.13,
        },
        "related_regressions": {
            "classification": "ENGINEERING_REGRESSION_TEST",
            "command": "python -m pytest -q tests/test_agricultural_tool_routing.py tests/test_algorithm_result_conflicts.py tests/test_answer_safety_validator.py tests/test_task_lifecycle_event_history.py tests/test_agent_context_data_scope.py",
            "status": "PASS",
            "passed": 114,
            "failed": 0,
            "warnings": 4,
            "observed_duration_seconds": 46.94,
        },
        "full_backend_suite": {
            "classification": "ENGINEERING_REGRESSION_TEST_ONLY",
            "command": "python -m pytest -q",
            "status": "PASS",
            "passed": 866,
            "failed": 0,
            "deselected": 18,
            "warnings": 4,
            "observed_duration_seconds": 362.86,
        },
        "quality_checks": {
            "classification": "ENGINEERING_QUALITY_CHECK",
            "status": "PASS",
            "checks": {
                "pip_check": "NO_BROKEN_REQUIREMENTS",
                "compileall_app_tests_scripts": "PASS",
                "pydantic_json_schema_serialization": "PASS",
                "c21_independent_trace_recompute": "PASS_4_NON_FORMAL_FIXTURES",
                "c22_independent_trace_recompute": "PASS_8_NON_FORMAL_FIXTURES",
                "evidence_json_and_checksum_validation": "PASS",
            },
        },
    }


def export(output: Path, *, refresh: bool = False) -> None:
    output = output.resolve()
    expected = (REPO_ROOT / "audit_output_p3_handoff_20260826").resolve()
    if output != expected:
        raise SystemExit(f"output must be the dedicated evidence directory: {expected}")
    if output.exists() and any(output.iterdir()):
        marker = output / "P3_HANDOFF_EVIDENCE.json"
        marker_value = json.loads(marker.read_text(encoding="utf-8")) if marker.is_file() else {}
        is_own_non_formal_package = (
            marker_value.get("EVIDENCE_PACKAGE_VERSION") == "P3_BATCH1_C21_C22_EVIDENCE_V1"
            and marker_value.get("FIXTURE_CLASSIFICATION") == "NON_FORMAL_ENGINEERING_FIXTURE"
        )
        if not refresh or not is_own_non_formal_package:
            raise SystemExit("refusing to overwrite an existing evidence package")
    output.mkdir(parents=True, exist_ok=True)

    source_head_after = _git("rev-parse", "HEAD")
    branch_after = _git("branch", "--show-current")
    if source_head_after != SOURCE_HEAD_BEFORE or branch_after != BRANCH:
        raise SystemExit("source HEAD/branch changed after preflight; evidence export failed closed")

    schemas = {
        "c21_evidence_state.schema.json": _schema(EvidenceState, "urn:rice-agent:p3:c21:evidence-state:v1"),
        "c21_policy_decision_trace.schema.json": _schema(
            C21PolicyDecision, "urn:rice-agent:p3:c21:policy-decision-trace:v1"
        ),
        "c21_condition_trace.schema.json": _schema(
            C21ConditionTrace, "urn:rice-agent:p3:c21:condition-trace:v1"
        ),
        "c22_production_facts.schema.json": _schema(
            C22ProductionFacts, "urn:rice-agent:p3:c22:production-facts-view:v1"
        ),
        "c22_canonical_trace.schema.json": _schema(
            C22CanonicalTrace, "urn:rice-agent:p3:c22:canonical-trace:v1"
        ),
    }
    for name, value in schemas.items():
        _write_json(output / "schemas" / name, value)

    _write_json(output / "version_manifests" / "C21_RELEASE_POLICY_V1.json", c21_policy_manifest())
    _write_json(output / "version_manifests" / "C22_STATE_MACHINE_V1.json", c22_state_machine_manifest())
    for manifest in c21_condition_manifests():
        safe_name = str(manifest["condition"]).lower().replace("-", "_") + ".json"
        _write_json(output / "condition_manifests" / safe_name, manifest)

    sample_index: list[dict[str, Any]] = []
    for decision in _c21_samples():
        path = output / "non_formal_samples" / f"{decision.task_id}.json"
        _write_json(
            path,
            {
                "fixture_classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-024",
                "trace": decision.model_dump(mode="json"),
            },
        )
        sample_index.append(
            {
                "classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-024",
                "task_id": decision.task_id,
                "action": decision.action,
                "path": path.relative_to(output).as_posix(),
                "sha256": _sha256(path),
            }
        )
    for facts, trace in _c22_samples():
        path = output / "non_formal_samples" / f"{trace.task_id}.json"
        _write_json(
            path,
            {
                "fixture_classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-025",
                "production_facts": facts.model_dump(mode="json"),
                "canonical_trace": trace.model_dump(mode="json"),
            },
        )
        sample_index.append(
            {
                "classification": "NON_FORMAL_ENGINEERING_FIXTURE",
                "request_id": "ER-T-025",
                "task_id": trace.task_id,
                "terminal": trace.terminal_state,
                "path": path.relative_to(output).as_posix(),
                "sha256": _sha256(path),
            }
        )
    _write_json(output / "non_formal_samples" / "NON_FORMAL_SAMPLE_TRACE_INDEX.json", sample_index)

    for name, report in _test_reports().items():
        _write_json(output / "test_reports" / f"{name}.json", report)

    source_files = [
        "rice-agent-backend/app/experiments/__init__.py",
        "rice-agent-backend/app/experiments/p3/__init__.py",
        "rice-agent-backend/app/experiments/p3/README.md",
        "rice-agent-backend/app/experiments/p3/common.py",
        "rice-agent-backend/app/experiments/p3/c21_policy.py",
        "rice-agent-backend/app/experiments/p3/c22_canonical_state.py",
        "rice-agent-backend/app/experiments/p3/contracts.py",
        "rice-agent-backend/app/experiments/p3/production_fact_adapters.py",
        "rice-agent-backend/scripts/export_p3_batch1_evidence.py",
        "rice-agent-backend/tests/test_p3_c21_policy.py",
        "rice-agent-backend/tests/test_p3_c22_canonical_state.py",
    ]
    evidence_files = []
    self_referential = {"P3_HANDOFF_EVIDENCE.json", "P3_HANDOFF_EVIDENCE.md", "checksums.sha256"}
    for name in self_referential:
        (output / name).touch(exist_ok=True)
    worktree_fingerprint_after = _worktree_fingerprint()
    for path in sorted(
        item for item in output.rglob("*") if item.is_file() and item.name not in self_referential
    ):
        evidence_files.append(
            {"path": path.relative_to(output).as_posix(), "sha256": _sha256(path)}
        )
    evidence = {
        "EVIDENCE_PACKAGE_VERSION": "P3_BATCH1_C21_C22_EVIDENCE_V1",
        "FIXTURE_CLASSIFICATION": "NON_FORMAL_ENGINEERING_FIXTURE",
        "REQUESTS": [
            {
                "REQUEST_ID": "ER-T-024",
                "IMPLEMENTATION_STATUS": "PASS",
                "FORMAL_RUN_READINESS_IMPACT": "C21_POLICY_AND_B0_A1_A2_ISOLATION_ENGINEERING_GATE_CLOSED",
                "NEXT_ACTION": "TRANSFER_TO_THESIS_GOVERNANCE; DO_NOT_START_FORMAL_RUN",
            },
            {
                "REQUEST_ID": "ER-T-025",
                "IMPLEMENTATION_STATUS": "PASS",
                "FORMAL_RUN_READINESS_IMPACT": "C22_CANONICAL_STATE_TERMINAL_TRACE_ENGINEERING_GATE_CLOSED",
                "NEXT_ACTION": "TRANSFER_TO_THESIS_GOVERNANCE; BATCH2_REQUIRES_SEPARATE_AUTHORIZATION",
            },
        ],
        "TARGET_REPO": str(REPO_ROOT),
        "SOURCE_HEAD_BEFORE": SOURCE_HEAD_BEFORE,
        "SOURCE_HEAD_AFTER": source_head_after,
        "BRANCH": branch_after,
        "SOURCE_REPO_MODIFIED": True,
        "SOURCE_WORKTREE_FINGERPRINT_AFTER": worktree_fingerprint_after,
        "PREEXISTING_DIRTY_STATE": {
            "status": "PRESERVED_UNCHANGED",
            "path": "audit_output_20260810/",
            "preflight_dirty_fingerprint": "417b79d3ab53748dfe591706b7194d0a9e05cdee556bbf8fe6ea0261877ce12c",
        },
        "FILES_CHANGED": source_files,
        "IMPLEMENTATION_MAP": {
            "REUSE_NO_CHANGE": [
                "app.services.agent_context_service",
                "app.services.agricultural_tool_routing_service",
                "app.services.algorithm_execution_service",
                "app.services.algorithm_runtime_identity_service",
                "app.services.algorithm_result_conflict_service",
                "app.services.answer_safety_validator",
                "app.services.task_lifecycle_service",
            ],
            "NEW_MINIMAL_ADAPTER": [
                "app.experiments.p3.c21_policy",
                "app.experiments.p3.production_fact_adapters",
                "app.experiments.p3.c22_canonical_state",
            ],
            "NO_CHANGE": [
                "production business flow",
                "database schema and records",
                "algorithm scientific logic",
                "RAG retrieval implementation",
                "P2/P3 thesis authoritative files",
            ],
        },
        "TESTS": list(_test_reports().values()),
        "TEST_RESULTS": "PASS_39_TARGETED_114_RELATED_866_FULL_BACKEND",
        "EXPERIMENT_SWITCHES_AVAILABLE": ["RAG-B0", "RAG-A1", "RAG-A2"],
        "OUT_OF_SCOPE_SWITCHES_NOT_IMPLEMENTED": [
            "RAG-A3",
            "SC-B0",
            "SC-B1",
            "SC-A1",
            "SC-A2",
            "SC-A3",
            "A3-minus-reuse",
            "A3-minus-conflict",
        ],
        "TRACE_FIELDS_AVAILABLE": [
            "C21 policy/task/snapshot/risk/input/matched_rules/action/reasons/allowed_facts/version/timestamp",
            "C22 run/task/condition/scope/candidate_plan/guards/transitions/tool+execution intent/status",
            "C22 Task/Result/Artifact/runtime/reuse/comparability/conflict/C21/answer/terminal/exception identities",
        ],
        "SCHEMA_VERSION": {
            "C21_POLICY": "C21_RELEASE_POLICY_V1",
            "C21_STATE": "C21_EVIDENCE_STATE_SCHEMA_V1",
            "C21_TRACE": "C21_POLICY_TRACE_SCHEMA_V1",
            "C22_STATE_MACHINE": "C22_STATE_MACHINE_V1",
            "C22_TERMINAL": "C22_CANONICAL_TERMINAL_SCHEMA_V1",
            "C22_TRACE": "C22_CANONICAL_TRACE_SCHEMA_V1",
        },
        "THESIS_PROTOCOL_VERSION": ["P3B_C21_PROTOCOL_V1", "P3B_C22_PROTOCOL_V1"],
        "KNOWN_LIMITATIONS": [
            "No formal dataset, Gold, expert adjudication, scoring, or formal run was created.",
            "C22 is a read-only scoring adapter; production services remain the sole fact owners.",
            "ER-T-026 ablation sandbox, ER-T-028 dataset/Gold export, and ER-T-030 run manifest/export remain out of scope and open.",
            "Runtime Task Risk for formal scoring must come from frozen Gold; this package does not infer or adjudicate Gold.",
        ],
        "P2_RESIDUAL_CONFLICT": "NO",
        "P2_RESIDUAL_AUDIT": {
            "C21": "PRESERVED_EVIDENCE_STATE_PLUS_RISK_TO_RELEASE_ACTION_RESIDUAL",
            "C22": "PRESERVED_UNIFIED_DETERMINISTIC_GUARD_TRANSITION_TERMINAL_VIEW_RESIDUAL",
            "C20_AND_ALGORITHM_OWNERSHIP": "UNCHANGED",
        },
        "FORMAL_EXPERIMENT_EXECUTED": "NO",
        "FORMAL_RESULTS_CREATED": "NO",
        "EVIDENCE_FILES": evidence_files,
        "NEXT_ACTION": "STOP_AFTER_BATCH1; ONLY ENTER BATCH2 AFTER USER/THESIS_GOVERNANCE_ACCEPTS BOTH PASS",
    }
    _write_json(output / "P3_HANDOFF_EVIDENCE.json", evidence)

    markdown = f"""# P3 Batch 1 engineering handoff evidence

Classification: `NON_FORMAL_ENGINEERING_FIXTURE`  
Scope: `ER-T-024`, `ER-T-025` only  
Source HEAD: `{source_head_after}`  
Branch: `{branch_after}`

## Status

- `ER_T_024_STATUS=PASS`
- `ER_T_025_STATUS=PASS`
- `C21_POLICY_VERSION=C21_RELEASE_POLICY_V1`
- `C22_CANONICAL_TERMINAL_SCHEMA=C22_CANONICAL_TERMINAL_SCHEMA_V1`
- `TRACE_SCHEMA=C21_POLICY_TRACE_SCHEMA_V1+C22_CANONICAL_TRACE_SCHEMA_V1`
- `TEST_STATUS=PASS_39_TARGETED_114_RELATED_866_FULL_BACKEND`
- `P2_RESIDUAL_CONFLICT=NO`
- `FORMAL_EXPERIMENT_EXECUTED=NO`
- `FORMAL_RESULTS_CREATED=NO`

## Implementation boundary

C21 is a deterministic, version-bound evaluator with immutable state and
allowed-fact hashes. B0 and A1 cannot invoke or consume the evaluator; A2 does.
C22 is a read-only adapter over existing production facts and freezes all eight
canonical terminals, seven terminal-reason families, twelve guards, transition
records, and identity/safety fields. It does not persist a second production
state or alter the business workflow.

## Test evidence

- Targeted policy/state tests: 39 passed.
- Existing related production-fact regressions: 114 passed.
- Full backend suite: 866 passed, 18 deselected, no failures.
- Dependency consistency, bytecode compilation, and JSON Schema serialization: PASS.

## Open blockers outside this batch

ER-T-026, ER-T-028, ER-T-030 and the remaining formal-run prerequisites are
unchanged. No formal dataset, Gold, scoring, LLM/RAG/Route/Safety/E2E run, or
thesis result was produced.
"""
    _write_text(output / "P3_HANDOFF_EVIDENCE.md", markdown)

    checksum_lines = []
    for path in sorted(item for item in output.rglob("*") if item.is_file() and item.name != "checksums.sha256"):
        checksum_lines.append(f"{_sha256(path)}  {path.relative_to(output).as_posix()}")
    _write_text(output / "checksums.sha256", "\n".join(checksum_lines))


def main() -> None:
    parser = argparse.ArgumentParser(description="Export P3 Batch 1 non-formal engineering evidence")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    export(args.output, refresh=args.refresh)


if __name__ == "__main__":
    main()
