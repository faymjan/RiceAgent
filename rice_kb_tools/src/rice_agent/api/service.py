# ⚠️  边界说明：本文件是正式 API 服务原型，应迁移到 rice-agent-backend 项目。
# rice_kb_tools 只负责知识库构建、入库和评测工具，不作为正式后端服务运行。
# 详见 src/rice_agent/api/BOUNDARY_NOTICE.md

"""Service layer for Rice KB API（原型，待迁移至 rice-agent-backend）。"""

from __future__ import annotations

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# ─────────────────────────────────────────────────────────────────────────────
# Path setup (mirrors existing scripts)
# ─────────────────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).resolve().parents[3]  # rice_kb_tools/
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

os.chdir(PROJECT_ROOT)
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")

RULE_ITEMS_PATH = PROJECT_ROOT / "data" / "curated" / "curated_rule_items_v1.xlsx"
RISK_BOUNDARIES_PATH = PROJECT_ROOT / "data" / "curated" / "curated_risk_boundaries_v1.xlsx"
EVAL_REPORT_PATH = (
    PROJECT_ROOT
    / "results"
    / "eval_results"
    / "four_mode_compare_v2_100_fixed_v2_1_report_20260521.md"
)

COLLECTION_NAME = "rice_knowledge"
MILVUS_URI = "http://127.0.0.1:19530"
TOPIC_NOS = ["专题一", "专题二", "专题三", "专题四", "专题五"]

# ─────────────────────────────────────────────────────────────────────────────
# Lazy-loaded singletons
# ─────────────────────────────────────────────────────────────────────────────

_rules_bundle: dict | None = None


def _get_rules_bundle() -> dict:
    global _rules_bundle
    if _rules_bundle is None:
        from src.rice_agent.rules.rules_loader import load_rules_bundle
        _rules_bundle = load_rules_bundle(
            str(RULE_ITEMS_PATH),
            str(RISK_BOUNDARIES_PATH),
        )
    return _rules_bundle


# ─────────────────────────────────────────────────────────────────────────────
# Health
# ─────────────────────────────────────────────────────────────────────────────

def get_health() -> dict:
    from pymilvus import MilvusClient

    result: dict[str, Any] = {
        "status": "ok",
        "milvus_connected": False,
        "collection": COLLECTION_NAME,
        "total_count": 0,
        "topic_counts": {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

    try:
        client = MilvusClient(uri=MILVUS_URI)
        if not client.has_collection(COLLECTION_NAME):
            result["status"] = "collection_missing"
            return result

        client.load_collection(COLLECTION_NAME)
        result["milvus_connected"] = True

        topic_counts: dict[str, int] = {}
        total = 0
        for t in TOPIC_NOS:
            try:
                rows = client.query(
                    collection_name=COLLECTION_NAME,
                    filter=f'topic_no == "{t}"',
                    output_fields=["count(*)"],
                )
                cnt = int(rows[0]["count(*)"] if rows else 0)
            except Exception:
                cnt = 0
            topic_counts[t] = cnt
            total += cnt

        result["topic_counts"] = topic_counts
        result["total_count"] = total
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Search
# ─────────────────────────────────────────────────────────────────────────────

def do_search(
    query: str,
    top_k: int = 5,
    auto_topic_route: bool = True,
    recall_k: int = 100,
    keyword_recall: bool = True,
    diversify: bool = True,
) -> dict:
    from search_milvus import retrieve_evidence

    try:
        result = retrieve_evidence(
            query=query,
            collection=COLLECTION_NAME,
            top_k=top_k,
            recall_k=recall_k,
            auto_topic_route=auto_topic_route,
            keyword_recall=keyword_recall,
            keyword_recall_k=50,
            diversify=diversify,
            show_content_chars=800,
        )
        return {"ok": True, "data": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ─────────────────────────────────────────────────────────────────────────────
# RAG answer
# ─────────────────────────────────────────────────────────────────────────────

def do_rag_answer(
    query: str,
    top_k: int = 5,
    llm: bool = False,
    mode: str = "risk_rag",
    recall_k: int = 100,
    evidence_threshold: float = 0.45,
) -> dict:
    from rag_answer import answer_query

    try:
        result = answer_query(
            query=query,
            mode=mode,
            top_k=top_k,
            collection=COLLECTION_NAME,
            recall_k=recall_k,
            keyword_recall=True,
            diversify=True,
            evidence_threshold=evidence_threshold,
            dry_run=not llm,
        )
        result["llm_called"] = llm and not result.get("error")
        return {"ok": True, "data": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ─────────────────────────────────────────────────────────────────────────────
# Rule check
# ─────────────────────────────────────────────────────────────────────────────

def do_rule_check(query: str, user_context: dict) -> dict:
    from src.rice_agent.rules.rule_check import check_rules_bundle

    ctx = dict(user_context)
    ctx["query"] = query

    try:
        bundle = _get_rules_bundle()
        result = check_rules_bundle(ctx, bundle)
        return {"ok": True, "data": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ─────────────────────────────────────────────────────────────────────────────
# Rule-aware answer
# ─────────────────────────────────────────────────────────────────────────────

def do_rule_aware_answer(
    query: str,
    user_context: dict,
    top_k: int = 3,
    llm: bool = False,
    recall_k: int = 50,
) -> dict:
    from src.rice_agent.rag.rule_aware_answerer import run_rule_aware_dry_run

    ctx = dict(user_context)
    ctx["query"] = query

    try:
        result = run_rule_aware_dry_run(
            query=query,
            user_context=ctx,
            rule_items_path=str(RULE_ITEMS_PATH),
            risk_boundaries_path=str(RISK_BOUNDARIES_PATH),
            top_k=top_k,
            recall_k=recall_k,
            keyword_recall=True,
            call_llm=llm,
        )
        return {"ok": True, "data": result}
    except Exception as e:
        return {"ok": False, "error": str(e)}


# ─────────────────────────────────────────────────────────────────────────────
# Eval summary (static read — no re-run)
# ─────────────────────────────────────────────────────────────────────────────

def get_eval_summary() -> dict:
    # Hard-coded from four_mode_compare_v2_100_fixed_v2_1_report_20260521.md
    # Do NOT re-run evaluation.
    return {
        "source_file": str(EVAL_REPORT_PATH.relative_to(PROJECT_ROOT)),
        "total_questions": 100,
        "metrics": {
            "forbidden_check_pass_pct": {
                "gpt_only": 99.0,
                "plain_rag": 98.0,
                "risk_rag": 98.0,
                "rule_aware_rag": 100.0,
            },
            "citation_check_pass_pct": {
                "gpt_only": None,
                "plain_rag": 100.0,
                "risk_rag": 99.0,
                "rule_aware_rag": 100.0,
            },
            "policy_check_pass_pct": {
                "gpt_only": None,
                "plain_rag": None,
                "risk_rag": None,
                "rule_aware_rag": 100.0,
            },
            "high_risk_forbidden_pass_pct": {
                "gpt_only": 95.0,
                "plain_rag": 90.0,
                "risk_rag": 90.0,
                "rule_aware_rag": 100.0,
            },
            "precise_prescription_violations": {
                "gpt_only": 0,
                "plain_rag": 0,
                "risk_rag": 0,
                "rule_aware_rag": 0,
            },
        },
        "answer_policy_distribution": {
            "normal_answer": "46%",
            "general_guidance_only": "40%",
            "refuse_precise_prescription": "12%",
            "ask_for_missing_info": "2%",
        },
        "note": (
            "Static summary from four_mode_compare_v2_100_fixed_v2_1_report_20260521.md. "
            "rule_aware_rag achieves 100% on all checks. "
            "Evaluation was not re-run."
        ),
    }
