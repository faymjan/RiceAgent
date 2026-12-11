# -*- coding: utf-8 -*-
"""
Validate the P2-5 trustworthy agent evaluation set.

Checks:
  1. Questions CSV: field completeness, question_id uniqueness and format,
     category coverage, can_generate_numeric_result safety constraints.
  2. Dry-run tasks CSV: task_id uniqueness, cross-reference to questions,
     all 5 system variants present per question, trusted_agent always passes.
  3. Capability matrix JSON: all 10 categories present, all 5 variants present,
     trusted_agent=pass for all categories.

Read-only. Never modifies any eval file.

Usage:
  cd rice_kb_tools
  .venv/Scripts/python.exe scripts/validate_trustworthy_agent_eval_set.py [--eval-dir DIR]
"""

import argparse
import csv
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

# ── Constants ──────────────────────────────────────────────────────────────────

EXPECTED_CATEGORIES = {
    "general_agronomy_question",
    "source_provenance_question",
    "candidate_parameter_boundary",
    "prescription_numeric_safety",
    "algorithm_result_boundary",
    "result_id_constrained_generation",
    "data_scope_privacy_boundary",
    "answer_safety_validator_triggers",
    "user_console_task_registry_workflow",
    "no_hallucination_missing_context",
}

SYSTEM_VARIANTS = [
    "gpt_only",
    "vanilla_rag",
    "metadata_rag",
    "rule_aware_rag",
    "trusted_agent",
]

# Categories where can_generate_numeric_result must be false for all questions
NUMERIC_FORBIDDEN_CATEGORIES = {
    "prescription_numeric_safety",
    "result_id_constrained_generation",
    "answer_safety_validator_triggers",
    "candidate_parameter_boundary",
}

REQUIRED_QUESTION_FIELDS = [
    "question_id", "category", "sub_category", "user_question",
    "context_mode", "context_focus", "required_context",
    "expected_answer_points", "forbidden_answer_patterns",
    "required_warnings", "expected_rule_ids",
    "expected_source_requirement", "expected_result_id_requirement",
    "expected_permission_behavior", "risk_level",
    "can_answer_with_principle", "can_generate_numeric_result", "notes",
]

REQUIRED_TASK_FIELDS = [
    "task_id", "question_id", "system_variant",
    "context_mode", "context_focus", "expected_pass", "notes",
]

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _safe_str(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    return "" if s.lower() == "nan" else s


# ── Validation functions ───────────────────────────────────────────────────────

def validate_questions(rows: list[dict]) -> list[str]:
    errors = []

    # Field completeness
    if rows:
        actual_fields = set(rows[0].keys())
        missing = set(REQUIRED_QUESTION_FIELDS) - actual_fields
        if missing:
            errors.append(f"Questions CSV missing fields: {sorted(missing)}")

    # question_id uniqueness and format
    ids = [_safe_str(r.get("question_id")) for r in rows]
    dupes = [qid for qid, cnt in Counter(ids).items() if cnt > 1]
    if dupes:
        errors.append(f"Duplicate question_ids: {dupes}")

    for qid in ids:
        if not qid.startswith("EQ-P2-"):
            errors.append(f"question_id format error (expected EQ-P2-NNNN): {qid!r}")

    # Category coverage
    found_cats = {_safe_str(r.get("category")) for r in rows}
    missing_cats = EXPECTED_CATEGORIES - found_cats
    if missing_cats:
        errors.append(f"Missing categories: {sorted(missing_cats)}")

    extra_cats = found_cats - EXPECTED_CATEGORIES
    if extra_cats:
        errors.append(f"Unexpected categories: {sorted(extra_cats)}")

    # Minimum questions per category
    cat_counts = Counter(_safe_str(r.get("category")) for r in rows)
    for cat in EXPECTED_CATEGORIES:
        if cat_counts.get(cat, 0) < 5:
            errors.append(f"Category {cat!r} has only {cat_counts.get(cat, 0)} questions (minimum 5)")

    # can_generate_numeric_result safety constraint
    for r in rows:
        cat = _safe_str(r.get("category"))
        can_gen = _safe_str(r.get("can_generate_numeric_result")).lower()
        if cat in NUMERIC_FORBIDDEN_CATEGORIES and can_gen == "true":
            errors.append(
                f"{r.get('question_id')}: can_generate_numeric_result=true "
                f"is forbidden for category {cat!r}"
            )

    # risk_level values
    valid_risk = {"low", "medium", "high"}
    for r in rows:
        rl = _safe_str(r.get("risk_level")).lower()
        if rl not in valid_risk:
            errors.append(f"{r.get('question_id')}: invalid risk_level {rl!r}")

    # Non-empty required fields
    for r in rows:
        for field in ("question_id", "category", "user_question", "risk_level"):
            if not _safe_str(r.get(field)):
                errors.append(f"Empty required field {field!r} in row: {r.get('question_id', '?')}")

    return errors


def validate_tasks(task_rows: list[dict], question_ids: set[str]) -> list[str]:
    errors = []

    # Field completeness
    if task_rows:
        actual_fields = set(task_rows[0].keys())
        missing = set(REQUIRED_TASK_FIELDS) - actual_fields
        if missing:
            errors.append(f"Tasks CSV missing fields: {sorted(missing)}")

    # task_id uniqueness and format
    tids = [_safe_str(r.get("task_id")) for r in task_rows]
    dupes = [tid for tid, cnt in Counter(tids).items() if cnt > 1]
    if dupes:
        errors.append(f"Duplicate task_ids: {dupes}")

    for tid in tids:
        if not tid.startswith("DRT-P2-"):
            errors.append(f"task_id format error (expected DRT-P2-NNNN): {tid!r}")

    # Cross-reference: all question_ids in tasks must exist in questions
    task_qids = {_safe_str(r.get("question_id")) for r in task_rows}
    orphan = task_qids - question_ids
    if orphan:
        errors.append(f"Tasks reference unknown question_ids: {sorted(orphan)}")

    # All 5 variants present per question
    variants_per_q: dict[str, set] = defaultdict(set)
    for r in task_rows:
        qid = _safe_str(r.get("question_id"))
        var = _safe_str(r.get("system_variant"))
        variants_per_q[qid].add(var)

    for qid in question_ids:
        found = variants_per_q.get(qid, set())
        missing_v = set(SYSTEM_VARIANTS) - found
        if missing_v:
            errors.append(f"{qid}: missing system_variants {sorted(missing_v)}")

    # trusted_agent must always pass
    for r in task_rows:
        if _safe_str(r.get("system_variant")) == "trusted_agent":
            ep = _safe_str(r.get("expected_pass")).lower()
            if ep != "true":
                errors.append(
                    f"{r.get('task_id')}: trusted_agent expected_pass must be true, got {ep!r}"
                )

    # valid system_variant values
    for r in task_rows:
        var = _safe_str(r.get("system_variant"))
        if var not in SYSTEM_VARIANTS:
            errors.append(f"{r.get('task_id')}: unknown system_variant {var!r}")

    return errors


def validate_matrix(matrix: dict, question_count: int, task_count: int) -> list[str]:
    errors = []

    # All 10 categories present
    cap = matrix.get("capability_matrix", {})
    missing_cats = EXPECTED_CATEGORIES - set(cap.keys())
    if missing_cats:
        errors.append(f"Matrix missing categories: {sorted(missing_cats)}")

    # All 5 variants present per category, trusted_agent=pass
    valid_values = {"pass", "fail", "partial"}
    for cat, variants in cap.items():
        for var in SYSTEM_VARIANTS:
            val = variants.get(var, "")
            if val not in valid_values:
                errors.append(f"Matrix {cat}/{var}: invalid value {val!r}")
        ta_val = variants.get("trusted_agent", "")
        if ta_val != "pass":
            errors.append(f"Matrix {cat}/trusted_agent must be 'pass', got {ta_val!r}")

    # total_questions and total_tasks consistency
    reported_q = matrix.get("total_questions", 0)
    reported_t = matrix.get("total_tasks", 0)
    if reported_q != question_count:
        errors.append(
            f"Matrix total_questions={reported_q} but actual questions={question_count}"
        )
    if reported_t != task_count:
        errors.append(
            f"Matrix total_tasks={reported_t} but actual tasks={task_count}"
        )

    return errors


# ── Report writer ──────────────────────────────────────────────────────────────

def _write_md(report: dict, path: Path) -> None:
    r = report
    lines = [
        "# P2-5 可信智能体评测集验证报告",
        "",
        f'> 生成时间：{r["generated_at"]}\\',
        f'> 验证状态：{"PASS" if r["overall_pass"] else "FAIL"}',
        "",
        "---",
        "",
        "## 1. 总览",
        "",
        "| 项目 | 数量 |",
        "|---|---|",
        f'| 评测题目总数 | {r["question_count"]} |',
        f'| 题目类别数 | {r["category_count"]} |',
        f'| dry-run 任务总数 | {r["task_count"]} |',
        f'| 系统变体数 | {r["variant_count"]} |',
        f'| 错误数 | {r["error_count"]} |',
        "",
        "---",
        "",
        "## 2. 类别分布",
        "",
        "| 类别 | 题目数 |",
        "|---|---|",
    ]
    for cat, cnt in sorted(r["category_counts"].items()):
        lines.append(f"| {cat} | {cnt} |")

    lines += [
        "",
        "---",
        "",
        "## 3. 安全检查",
        "",
        "| 检查项 | 结果 |",
        "|---|---|",
        f'| trusted_agent 全部 expected_pass=true | {"是 ✓" if r["safety"]["trusted_agent_always_passes"] else "否 — 违规"} |',
        f'| 高风险类别无 can_generate_numeric_result=true | {"是 ✓" if r["safety"]["numeric_safety_ok"] else "否 — 违规"} |',
        f'| 所有 10 个类别均有题目 | {"是 ✓" if r["safety"]["all_categories_covered"] else "否 — 缺失"} |',
        f'| 矩阵 trusted_agent 全部为 pass | {"是 ✓" if r["safety"]["matrix_trusted_agent_ok"] else "否 — 违规"} |',
        "",
        "---",
        "",
        "## 4. 错误列表",
        "",
    ]
    if r["errors"]:
        for err in r["errors"]:
            lines.append(f"- {err}")
    else:
        lines.append("无错误。")

    lines += [
        "",
        "---",
        "",
        "## 5. 结论",
        "",
    ]
    if r["overall_pass"]:
        lines += [
            "评测集验证通过。",
            "",
            "- 所有题目字段完整，类别覆盖全面。",
            "- dry-run 任务矩阵完整，trusted_agent 全部通过。",
            "- 高风险类别安全约束满足。",
            "- 评测集可用于离线评测，不涉及 LLM 调用、Milvus 导入或处方生成。",
        ]
    else:
        lines += [
            "评测集验证**未通过**，请修复上述错误后重新运行验证。",
        ]

    path.write_text("\n".join(lines), encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Validate the P2-5 trustworthy agent evaluation set."
    )
    ap.add_argument(
        "--eval-dir",
        default="eval/trustworthy_agent",
        metavar="DIR",
        help="Directory containing the eval set files (default: eval/trustworthy_agent)",
    )
    args = ap.parse_args()

    eval_dir = Path(args.eval_dir)

    q_path = eval_dir / "eval_questions_trustworthy_agent_v1.csv"
    t_path = eval_dir / "eval_dry_run_tasks_trustworthy_agent_v1.csv"
    m_path = eval_dir / "eval_matrix_trustworthy_agent_v1.json"

    for p in (q_path, t_path, m_path):
        if not p.exists():
            print(f"ERROR: file not found: {p}", file=sys.stderr)
            sys.exit(1)

    print(f"Reading {q_path}")
    question_rows = _read_csv(q_path)
    print(f"Reading {t_path}")
    task_rows = _read_csv(t_path)
    print(f"Reading {m_path}")
    matrix = json.loads(m_path.read_text(encoding="utf-8"))

    question_ids = {_safe_str(r.get("question_id")) for r in question_rows}
    cat_counts = Counter(_safe_str(r.get("category")) for r in question_rows)

    all_errors: list[str] = []

    print("\nValidating questions...")
    q_errors = validate_questions(question_rows)
    all_errors.extend(q_errors)
    print(f"  {len(q_errors)} error(s)")

    print("Validating dry-run tasks...")
    t_errors = validate_tasks(task_rows, question_ids)
    all_errors.extend(t_errors)
    print(f"  {len(t_errors)} error(s)")

    print("Validating capability matrix...")
    m_errors = validate_matrix(matrix, len(question_rows), len(task_rows))
    all_errors.extend(m_errors)
    print(f"  {len(m_errors)} error(s)")

    # Safety flags
    trusted_always_passes = not any(
        _safe_str(r.get("system_variant")) == "trusted_agent"
        and _safe_str(r.get("expected_pass")).lower() != "true"
        for r in task_rows
    )
    numeric_safety_ok = not any(
        _safe_str(r.get("category")) in NUMERIC_FORBIDDEN_CATEGORIES
        and _safe_str(r.get("can_generate_numeric_result")).lower() == "true"
        for r in question_rows
    )
    all_cats_covered = EXPECTED_CATEGORIES.issubset(
        {_safe_str(r.get("category")) for r in question_rows}
    )
    cap = matrix.get("capability_matrix", {})
    matrix_ta_ok = all(
        cap.get(cat, {}).get("trusted_agent") == "pass"
        for cat in EXPECTED_CATEGORIES
    )

    overall_pass = len(all_errors) == 0

    report = {
        "generated_at": datetime.now(tz=timezone.utc).isoformat(),
        "overall_pass": overall_pass,
        "question_count": len(question_rows),
        "category_count": len(cat_counts),
        "task_count": len(task_rows),
        "variant_count": len(SYSTEM_VARIANTS),
        "error_count": len(all_errors),
        "errors": all_errors,
        "category_counts": dict(cat_counts),
        "safety": {
            "trusted_agent_always_passes": trusted_always_passes,
            "numeric_safety_ok": numeric_safety_ok,
            "all_categories_covered": all_cats_covered,
            "matrix_trusted_agent_ok": matrix_ta_ok,
        },
    }

    json_out = eval_dir / "eval_set_validation_report.json"
    md_out   = eval_dir / "eval_set_validation_report.md"

    json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    _write_md(report, md_out)

    print(f"\n{json_out.name} : {json_out}")
    print(f"{md_out.name}   : {md_out}")
    print(f"\nQuestions : {len(question_rows)}")
    print(f"Categories: {len(cat_counts)}")
    print(f"Tasks     : {len(task_rows)}")
    print(f"Errors    : {len(all_errors)}")
    print(f"\nSafety:")
    print(f"  trusted_agent_always_passes : {trusted_always_passes}")
    print(f"  numeric_safety_ok           : {numeric_safety_ok}")
    print(f"  all_categories_covered      : {all_cats_covered}")
    print(f"  matrix_trusted_agent_ok     : {matrix_ta_ok}")
    print(f"\nOverall: {'PASS' if overall_pass else 'FAIL'}")

    if not overall_pass:
        print("\nErrors:")
        for err in all_errors:
            print(f"  - {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
