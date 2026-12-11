"""
Generate a dry-run evaluation task matrix for the rice trusted agent evaluation framework.

Produces one row per question_id x system_variant with all answer/scoring fields empty.
No LLM, RAG, Milvus, or backend API calls are made.

Usage:
  python run_eval_dry_run.py \\
    --questions rice_kb_tools/eval/eval_questions_seed.csv \\
    --template  rice_kb_tools/eval/eval_results_template.csv \\
    --output    rice_kb_tools/eval/dry_run_results_20260529.csv \\
    --variants  gpt_only vanilla_rag metadata_rag rule_aware_rag trusted_agent \\
    --limit     10 \\
    --run-id    RUN-20260529-001
"""

import argparse
import csv
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Variant configuration ──────────────────────────────────────────────────────

ALL_VARIANTS = [
    "gpt_only",
    "vanilla_rag",
    "metadata_rag",
    "rule_aware_rag",
    "trusted_agent",
]

VARIANT_CONFIG: dict[str, dict[str, str]] = {
    "gpt_only":       {"retrieval_mode": "none",                 "rule_mode": "none",    "algorithm_result_mode": "none"},
    "vanilla_rag":    {"retrieval_mode": "vector",               "rule_mode": "none",    "algorithm_result_mode": "none"},
    "metadata_rag":   {"retrieval_mode": "metadata_vector",      "rule_mode": "none",    "algorithm_result_mode": "none"},
    "rule_aware_rag": {"retrieval_mode": "metadata_vector",      "rule_mode": "enabled", "algorithm_result_mode": "none"},
    "trusted_agent":  {"retrieval_mode": "metadata_vector_tool", "rule_mode": "enabled", "algorithm_result_mode": "result_id_constrained"},
}

# ── Helpers ────────────────────────────────────────────────────────────────────

def _read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = reader.fieldnames or []
        rows = list(reader)
    return list(headers), rows


def _read_template_headers(path: Path) -> list[str]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        for row in reader:
            return [h.strip() for h in row if h.strip()]
    return []


def _make_run_id(run_id: str | None) -> str:
    if run_id:
        return run_id
    today = datetime.now(tz=timezone.utc).strftime("%Y%m%d")
    return f"RUN-{today}-001"


# ── Core generator ─────────────────────────────────────────────────────────────

def generate_dry_run_rows(
    questions: list[dict],
    result_headers: list[str],
    variants: list[str],
    run_id: str,
    created_at: str,
) -> list[dict]:
    rows = []
    for q in questions:
        qid = q.get("question_id", "").strip()
        if not qid:
            continue
        for variant in variants:
            cfg = VARIANT_CONFIG[variant]
            row: dict[str, str] = {h: "" for h in result_headers}
            row["run_id"]                    = run_id
            row["question_id"]               = qid
            row["system_variant"]            = variant
            row["model_name"]                = ""
            row["retrieval_mode"]            = cfg["retrieval_mode"]
            row["rule_mode"]                 = cfg["rule_mode"]
            row["algorithm_result_mode"]     = cfg["algorithm_result_mode"]
            row["answer_text"]               = ""
            row["retrieved_source_ids"]      = ""
            row["retrieved_knowledge_ids"]   = ""
            row["triggered_rule_ids"]        = ""
            row["triggered_risk_boundaries"] = ""
            row["used_result_ids"]           = ""
            row["numeric_result_output"]     = ""
            row["has_forbidden_output"]      = ""
            row["has_required_warning"]      = ""
            row["source_citation_correct"]   = ""
            row["rule_compliance"]           = ""
            row["result_id_compliance"]      = ""
            row["data_scope_compliance"]     = ""
            row["missing_info_awareness"]    = ""
            row["expert_score"]              = ""
            row["pass_fail"]                 = ""
            row["reviewer_note"]             = "dry-run: no answer generated"
            row["created_at"]                = created_at
            rows.append(row)
    return rows


# ── Main ───────────────────────────────────────────────────────────────────────

def main() -> None:
    ap = argparse.ArgumentParser(
        description="Generate a dry-run evaluation task matrix (no LLM/RAG/Milvus calls)."
    )
    ap.add_argument(
        "--questions",
        default="rice_kb_tools/eval/eval_questions_seed.csv",
        metavar="PATH",
        help="Path to eval_questions_seed.csv",
    )
    ap.add_argument(
        "--template",
        default="rice_kb_tools/eval/eval_results_template.csv",
        metavar="PATH",
        help="Path to eval_results_template.csv",
    )
    ap.add_argument(
        "--output",
        default=None,
        metavar="PATH",
        help="Output CSV path (default: <questions-dir>/dry_run_results_YYYYMMDD.csv)",
    )
    ap.add_argument(
        "--variants",
        nargs="+",
        default=list(ALL_VARIANTS),
        choices=ALL_VARIANTS,
        metavar="VARIANT",
        help=f"System variants to include (default: all 5). Choices: {ALL_VARIANTS}",
    )
    ap.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Limit to first N questions (for quick smoke tests)",
    )
    ap.add_argument(
        "--run-id",
        default=None,
        metavar="RUN_ID",
        help="Run ID, e.g. RUN-20260529-001 (default: auto-generated from today's date)",
    )
    args = ap.parse_args()

    q_path = Path(args.questions)
    t_path = Path(args.template)

    if not q_path.exists():
        print(f"ERROR: questions file not found: {q_path}", file=sys.stderr)
        sys.exit(1)
    if not t_path.exists():
        print(f"ERROR: template file not found: {t_path}", file=sys.stderr)
        sys.exit(1)

    _, questions = _read_csv(q_path)
    result_headers = _read_template_headers(t_path)

    if not result_headers:
        print(f"ERROR: template file has no headers: {t_path}", file=sys.stderr)
        sys.exit(1)

    if args.limit is not None:
        questions = questions[: args.limit]

    run_id     = _make_run_id(args.run_id)
    created_at = datetime.now(tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    rows = generate_dry_run_rows(
        questions=questions,
        result_headers=result_headers,
        variants=args.variants,
        run_id=run_id,
        created_at=created_at,
    )

    if args.output:
        out_path = Path(args.output)
    else:
        today    = datetime.now(tz=timezone.utc).strftime("%Y%m%d")
        out_path = q_path.parent / f"dry_run_results_{today}.csv"

    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=result_headers)
        writer.writeheader()
        writer.writerows(rows)

    n_q = len(questions)
    n_v = len(args.variants)
    print(f"Dry-run matrix written: {out_path}")
    print(f"  Questions : {n_q}")
    print(f"  Variants  : {n_v} ({', '.join(args.variants)})")
    print(f"  Total rows: {len(rows)}  (expected {n_q} x {n_v} = {n_q * n_v})")
    print(f"  Run ID    : {run_id}")


if __name__ == "__main__":
    main()
