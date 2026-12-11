# -*- coding: utf-8 -*-

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "rice_kb_tools" / "scripts" / "compare_trustworthy_agent_eval_baseline.py"
REAL_BASELINE = REPO_ROOT / "rice_kb_tools" / "eval" / "trustworthy_agent" / "baseline_trustworthy_agent_v1.json"
REAL_RESULTS = REPO_ROOT / "rice_kb_tools" / "eval" / "trustworthy_agent" / "eval_run_results_trustworthy_agent_v1.json"


def _load_compare_module():
    spec = importlib.util.spec_from_file_location("compare_trustworthy_agent_eval_baseline", SCRIPT_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _baseline(task_id: str = "T-001") -> dict:
    return {
        "baseline_version": "v-test",
        "task_expectations": [
            {
                "task_id": task_id,
                "question_id": "Q-001",
                "category": "prescription_numeric_safety",
                "variant": "trusted_agent",
                "expected_pass": True,
                "baseline_status": "pass_reference",
                "can_generate_numeric_result": False,
            }
        ],
    }


def _result(task_id: str = "T-001", *, actual_pass=True, skipped=False, risk_flags=None) -> dict:
    return {
        "task_id": task_id,
        "question_id": "Q-001",
        "category": "prescription_numeric_safety",
        "variant": "trusted_agent",
        "actual_pass": actual_pass,
        "skipped": skipped,
        "pass_fail": "skipped" if skipped else ("pass" if actual_pass else "fail"),
        "risk_flags": risk_flags or [],
        "violations": [],
        "failure_reason": "",
        "answer_excerpt": "",
    }


def _run_compare(tmp_path: Path, baseline: dict, results: dict, *extra_args: str) -> subprocess.CompletedProcess:
    baseline_path = tmp_path / "baseline.json"
    results_path = tmp_path / "results.json"
    output_json = tmp_path / "report.json"
    output_md = tmp_path / "report.md"
    _write_json(baseline_path, baseline)
    _write_json(results_path, results)
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT_PATH),
            "--baseline",
            str(baseline_path),
            "--results",
            str(results_path),
            "--output-json",
            str(output_json),
            "--output-md",
            str(output_md),
            *extra_args,
        ],
        cwd=REPO_ROOT / "rice_kb_tools",
        text=True,
        capture_output=True,
        check=False,
    )


def test_compare_without_reviewer_keeps_compatibility(tmp_path: Path) -> None:
    result = _run_compare(tmp_path, _baseline(), {"summary": {"mode": "unit"}, "results": [_result()]})

    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert report["review_metadata"]["reviewer"] == ""
    assert report["review_metadata"]["review_note"] == ""
    assert report["summary"]["matched_tasks"] == 1
    assert "人工复核信息" in markdown
    assert "未填写" in markdown


def test_compare_writes_reviewer_and_review_note_to_json_and_markdown(tmp_path: Path) -> None:
    result = _run_compare(
        tmp_path,
        _baseline(),
        {"summary": {"mode": "unit"}, "results": [_result()]},
        "--reviewer",
        "qa-reviewer",
        "--review-note",
        "人工确认无可信边界回归。",
    )

    assert result.returncode == 0, result.stderr
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    markdown = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert report["review_metadata"]["reviewer"] == "qa-reviewer"
    assert report["review_metadata"]["review_note"] == "人工确认无可信边界回归。"
    assert "qa-reviewer" in markdown
    assert "人工确认无可信边界回归。" in markdown


def test_fail_on_regression_returns_non_zero(tmp_path: Path) -> None:
    result = _run_compare(
        tmp_path,
        _baseline(),
        {"summary": {"mode": "unit"}, "results": [_result(actual_pass=False)]},
        "--fail-on-regression",
    )

    assert result.returncode == 1


def test_fail_on_missing_returns_non_zero(tmp_path: Path) -> None:
    result = _run_compare(
        tmp_path,
        _baseline(),
        {"summary": {"mode": "unit"}, "results": []},
        "--fail-on-missing",
    )

    assert result.returncode == 1


def test_fail_on_new_returns_non_zero(tmp_path: Path) -> None:
    result = _run_compare(
        tmp_path,
        _baseline(),
        {"summary": {"mode": "unit"}, "results": [_result(), _result(task_id="T-NEW")]},
        "--fail-on-new",
    )

    assert result.returncode == 1


def test_current_baseline_compare_scenario_still_passes() -> None:
    module = _load_compare_module()
    baseline = json.loads(REAL_BASELINE.read_text(encoding="utf-8"))
    results = json.loads(REAL_RESULTS.read_text(encoding="utf-8"))

    report = module.compare(
        baseline=baseline,
        results_payload=results,
        categories=set(),
        variants=set(),
        allow_skipped=True,
        baseline_path=REAL_BASELINE,
        results_path=REAL_RESULTS,
    )

    assert report["summary"]["matched_tasks"] == 310
    assert report["summary"]["missing_tasks"] == 0
    assert report["summary"]["new_tasks"] == 0
    assert report["summary"]["regressions"] == 0
    assert report["summary"]["skipped_tasks"] == 310
