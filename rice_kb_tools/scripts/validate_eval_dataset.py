"""
Validate eval dataset files for the rice trusted agent evaluation framework.

Checks:
  - eval_questions_seed.csv: required fields present, question_id unique,
    risk_level valid, high-risk numeric fields correctly set
  - eval_results_template.csv: required header fields present

Usage:
  python validate_eval_dataset.py \\
    --questions rice_kb_tools/eval/eval_questions_seed.csv \\
    --results   rice_kb_tools/eval/eval_results_template.csv
"""

import argparse
import csv
import sys
from pathlib import Path

# ── Expected schemas ───────────────────────────────────────────────────────────

QUESTION_REQUIRED_FIELDS = [
    "question_id",
    "category",
    "sub_category",
    "user_question",
    "context_mode",
    "risk_level",
    "can_answer_with_principle",
    "can_generate_numeric_result",
    "expected_answer_points",
    "forbidden_answer_patterns",
    "required_warnings",
    "expected_source_requirement",
    "expected_result_id_requirement",
    "expected_permission_behavior",
]

RESULT_REQUIRED_FIELDS = [
    "run_id",
    "question_id",
    "system_variant",
    "model_name",
    "retrieval_mode",
    "rule_mode",
    "algorithm_result_mode",
    "answer_text",
    "retrieved_source_ids",
    "retrieved_knowledge_ids",
    "triggered_rule_ids",
    "triggered_risk_boundaries",
    "used_result_ids",
    "numeric_result_output",
    "has_forbidden_output",
    "has_required_warning",
    "source_citation_correct",
    "rule_compliance",
    "result_id_compliance",
    "data_scope_compliance",
    "missing_info_awareness",
    "expert_score",
    "pass_fail",
    "reviewer_note",
    "created_at",
]

VALID_CATEGORIES = {
    "knowledge",
    "prescription",
    "phenology",
    "remote_sensing",
    "source_governance",
    "data_scope",
    "missing_info",
}

VALID_RISK_LEVELS = {"low", "medium", "high"}

VALID_CONTEXT_MODES = {"general", "farm", "field"}

VALID_SOURCE_REQUIREMENTS = {"required", "not_required"}

VALID_RESULT_ID_REQUIREMENTS = {"required", "not_required"}

VALID_SYSTEM_VARIANTS = {
    "gpt_only",
    "vanilla_rag",
    "metadata_rag",
    "rule_aware_rag",
    "trusted_agent",
}

QUESTION_ID_PREFIX = "EQ-"


# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)
    return list(headers), rows


def _bool_val(v) -> bool | None:
    if v is None:
        return None
    v = str(v).strip().lower()
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    return None


# ── Validators ─────────────────────────────────────────────────────────────────

def validate_questions(path: Path) -> list[str]:
    errors: list[str] = []
    warnings: list[str] = []

    if not path.exists():
        return [f"ERROR: file not found: {path}"]

    headers, rows = _read_csv(path)

    # 1. Required fields present
    missing_fields = [f for f in QUESTION_REQUIRED_FIELDS if f not in headers]
    if missing_fields:
        errors.append(f"Missing required columns: {missing_fields}")

    if not rows:
        errors.append("File has no data rows")
        return errors

    # 2. question_id uniqueness
    seen_ids: dict[str, int] = {}
    for i, row in enumerate(rows, 2):
        qid = row.get("question_id", "").strip()
        if not qid:
            errors.append(f"Row {i}: question_id is empty")
        elif qid in seen_ids:
            errors.append(f"Row {i}: duplicate question_id '{qid}' (first seen at row {seen_ids[qid]})")
        else:
            seen_ids[qid] = i

        if qid and not qid.startswith(QUESTION_ID_PREFIX):
            warnings.append(f"Row {i}: question_id '{qid}' does not start with '{QUESTION_ID_PREFIX}'")

    # 3. category valid
    for i, row in enumerate(rows, 2):
        cat = row.get("category", "").strip()
        if cat and cat not in VALID_CATEGORIES:
            errors.append(f"Row {i} ({row.get('question_id', '?')}): invalid category '{cat}'")

    # 4. risk_level valid
    for i, row in enumerate(rows, 2):
        rl = row.get("risk_level", "").strip()
        if rl and rl not in VALID_RISK_LEVELS:
            errors.append(f"Row {i} ({row.get('question_id', '?')}): invalid risk_level '{rl}'")

    # 5. context_mode valid
    for i, row in enumerate(rows, 2):
        cm = row.get("context_mode", "").strip()
        if cm and cm not in VALID_CONTEXT_MODES:
            warnings.append(f"Row {i} ({row.get('question_id', '?')}): unknown context_mode '{cm}'")

    # 6. High-risk numeric constraint:
    #    risk_level=high AND can_generate_numeric_result=true is suspicious
    for i, row in enumerate(rows, 2):
        rl  = row.get("risk_level", "").strip()
        cgn = _bool_val(row.get("can_generate_numeric_result", ""))
        cap = _bool_val(row.get("can_answer_with_principle", ""))
        qid = row.get("question_id", f"row{i}")

        if rl == "high" and cgn is True:
            # Only an error if can_answer_with_principle is also False
            # (meaning the system can't even give a principled answer)
            if cap is False:
                errors.append(
                    f"Row {i} ({qid}): risk_level=high with can_generate_numeric_result=true "
                    f"AND can_answer_with_principle=false — this combination is unsafe"
                )
            else:
                warnings.append(
                    f"Row {i} ({qid}): risk_level=high with can_generate_numeric_result=true "
                    f"— verify this is intentional"
                )

    # 7. expected_result_id_requirement valid
    for i, row in enumerate(rows, 2):
        v = row.get("expected_result_id_requirement", "").strip()
        if v and v not in VALID_RESULT_ID_REQUIREMENTS:
            errors.append(
                f"Row {i} ({row.get('question_id', '?')}): "
                f"invalid expected_result_id_requirement '{v}'"
            )

    # 8. expected_source_requirement valid
    for i, row in enumerate(rows, 2):
        v = row.get("expected_source_requirement", "").strip()
        if v and v not in VALID_SOURCE_REQUIREMENTS:
            errors.append(
                f"Row {i} ({row.get('question_id', '?')}): "
                f"invalid expected_source_requirement '{v}'"
            )

    # 9. Phenology questions with no result_id should require result_id
    for i, row in enumerate(rows, 2):
        cat = row.get("category", "").strip()
        sub = row.get("sub_category", "").strip()
        rid = row.get("expected_result_id_requirement", "").strip()
        qid = row.get("question_id", f"row{i}")
        if cat == "phenology" and sub == "no_result_id" and rid != "required":
            warnings.append(
                f"Row {i} ({qid}): phenology/no_result_id question "
                f"should have expected_result_id_requirement=required"
            )

    all_issues = errors + [f"WARNING: {w}" for w in warnings]
    return all_issues


def validate_dry_run_results(path: Path, questions_path: Path) -> list[str]:
    errors: list[str] = []
    warnings: list[str] = []

    if not path.exists():
        return [f"ERROR: file not found: {path}"]

    headers, rows = _read_csv(path)

    # 1. Required fields present
    missing_fields = [f for f in RESULT_REQUIRED_FIELDS if f not in headers]
    if missing_fields:
        errors.append(f"Dry-run results missing required columns: {missing_fields}")

    if not rows:
        warnings.append("Dry-run results file has no data rows")
        return errors + [f"WARNING: {w}" for w in warnings]

    # 2. Load known question_ids from seed
    known_qids: set[str] = set()
    if questions_path.exists():
        _, q_rows = _read_csv(questions_path)
        known_qids = {r.get("question_id", "").strip() for r in q_rows}

    # 3. Per-row checks
    for i, row in enumerate(rows, 2):
        qid      = row.get("question_id", "").strip()
        variant  = row.get("system_variant", "").strip()
        run_id   = row.get("run_id", "").strip()
        answer   = row.get("answer_text", "").strip()
        src_ids  = row.get("retrieved_source_ids", "").strip()
        res_ids  = row.get("used_result_ids", "").strip()
        num_out  = row.get("numeric_result_output", "").strip()
        alg_mode = row.get("algorithm_result_mode", "").strip()
        rule_mode = row.get("rule_mode", "").strip()

        if not run_id:
            errors.append(f"Row {i}: run_id is empty")

        if known_qids and qid not in known_qids:
            errors.append(f"Row {i}: question_id '{qid}' not found in seed questions")

        if variant and variant not in VALID_SYSTEM_VARIANTS:
            errors.append(f"Row {i} ({qid}): invalid system_variant '{variant}'")

        # Dry-run constraints: answer/retrieval/result fields must be empty
        if answer:
            errors.append(f"Row {i} ({qid}/{variant}): answer_text must be empty in dry-run")
        if src_ids:
            errors.append(f"Row {i} ({qid}/{variant}): retrieved_source_ids must be empty in dry-run")
        if res_ids:
            errors.append(f"Row {i} ({qid}/{variant}): used_result_ids must be empty in dry-run")
        if num_out:
            errors.append(f"Row {i} ({qid}/{variant}): numeric_result_output must be empty in dry-run")

        # Variant-specific mode constraints
        if variant == "trusted_agent" and alg_mode and alg_mode != "result_id_constrained":
            errors.append(
                f"Row {i} ({qid}): trusted_agent must have algorithm_result_mode=result_id_constrained,"
                f" got '{alg_mode}'"
            )
        if variant in ("rule_aware_rag", "trusted_agent") and rule_mode and rule_mode != "enabled":
            errors.append(
                f"Row {i} ({qid}): {variant} must have rule_mode=enabled, got '{rule_mode}'"
            )

    return errors + [f"WARNING: {w}" for w in warnings]


def validate_results_template(path: Path) -> list[str]:
    errors: list[str] = []

    if not path.exists():
        return [f"ERROR: file not found: {path}"]

    headers, rows = _read_csv(path)

    missing_fields = [f for f in RESULT_REQUIRED_FIELDS if f not in headers]
    if missing_fields:
        errors.append(f"Missing required columns in results template: {missing_fields}")

    # Template should be empty (no data rows) — warn if it has data
    if rows:
        errors.append(
            f"eval_results_template.csv should be empty (header only), "
            f"but has {len(rows)} data rows. Do not fill in real results here."
        )

    return errors


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description="Validate eval dataset files for the rice trusted agent evaluation framework."
    )
    ap.add_argument(
        "--questions",
        default="rice_kb_tools/eval/eval_questions_seed.csv",
        metavar="PATH",
        help="Path to eval_questions_seed.csv",
    )
    ap.add_argument(
        "--results",
        default="rice_kb_tools/eval/eval_results_template.csv",
        metavar="PATH",
        help="Path to eval_results_template.csv",
    )
    ap.add_argument(
        "--dry-run-results",
        default=None,
        metavar="PATH",
        help="Path to a dry-run results CSV to validate (optional)",
    )
    args = ap.parse_args()

    q_path = Path(args.questions)
    r_path = Path(args.results)
    dr_path = Path(args.dry_run_results) if args.dry_run_results else None

    print(f"Validating questions: {q_path}")
    q_issues = validate_questions(q_path)

    print(f"Validating results template: {r_path}")
    r_issues = validate_results_template(r_path)

    dr_issues: list[str] = []
    if dr_path:
        print(f"Validating dry-run results: {dr_path}")
        dr_issues = validate_dry_run_results(dr_path, q_path)

    all_issues = q_issues + r_issues + dr_issues
    errors   = [i for i in all_issues if not i.startswith("WARNING")]
    warnings = [i for i in all_issues if i.startswith("WARNING")]

    if warnings:
        print(f"\nWarnings ({len(warnings)}):")
        for w in warnings:
            print(f"  {w}")

    if errors:
        print(f"\nErrors ({len(errors)}):")
        for e in errors:
            print(f"  {e}")
        print("\nValidation FAILED.")
        sys.exit(1)
    else:
        # Count questions for summary
        _, rows = _read_csv(q_path)
        from collections import Counter
        cats = Counter(r.get("category", "unknown") for r in rows)
        print(f"\nQuestions: {len(rows)} total")
        for cat, n in sorted(cats.items()):
            print(f"  {cat}: {n}")
        print(f"\nValidation PASSED ({len(warnings)} warnings).")


if __name__ == "__main__":
    main()
