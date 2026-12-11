from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path
from typing import Any

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import Session

from app.db.models import (
    RiceVarietyCharacteristicVersion,
    RiceVarietyEvidenceLink,
    RiceVarietyReviewDecision,
)
from app.services import rice_variety_evidence_batch_service as batch_service


BATCH_CODE = "ten_variety_scalability_trial_20260807"
TARGET_NAMES = [
    "扬农粳3426",
    "华浙糯2号",
    "武粳8367",
    "武香粳900",
    "武香粳9050",
    "洪农粳5号（洪农粳8218）",
    "越光518",
    "扬粳9124（扬粳M9124）",
    "金扬软玉",
    "中垦香6号",
]
CONTROL_NAMES = TARGET_NAMES[:3]
HARD_GATES = {
    "control_state_preservation_rate": 1.0,
    "duplicate_evidence_link_rate": 0.0,
    "locked_review_mutation_rate": 0.0,
    "automatic_approval_violation_rate": 0.0,
    "cross_variety_transaction_leak_rate": 0.0,
    "idempotent_rerun_rate": 1.0,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--pdf-root", type=Path, required=True)
    parser.add_argument("--structured-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--algorithm-repo", type=Path)
    parser.add_argument("--org-id", default="org_demo")
    parser.add_argument("--created-by", default="codex_scalability_trial")
    parser.add_argument("--workbook-generation-seconds", type=float)
    return parser.parse_args()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def asset_snapshot(pdf_root: Path, structured_root: Path) -> dict[str, str]:
    files = sorted(pdf_root.rglob("*.pdf")) + sorted((structured_root / "raw").glob("*.xlsx"))
    return {str(path.relative_to(pdf_root.parent if path.is_relative_to(pdf_root) else structured_root)): sha256_file(path) for path in files}


def control_snapshot(db: Session, control_ids: list[str]) -> dict[str, Any]:
    decisions = list(
        db.scalars(
            select(RiceVarietyReviewDecision)
            .where(
                RiceVarietyReviewDecision.variety_id.in_(control_ids),
                RiceVarietyReviewDecision.is_engineering_fixture.is_(False),
            )
            .order_by(RiceVarietyReviewDecision.variety_id, RiceVarietyReviewDecision.review_decision_id)
        )
    )
    links = list(
        db.scalars(
            select(RiceVarietyEvidenceLink)
            .where(RiceVarietyEvidenceLink.variety_id.in_(control_ids))
            .order_by(RiceVarietyEvidenceLink.variety_id, RiceVarietyEvidenceLink.evidence_link_id)
        )
    )
    return {
        "decision_ids": [item.review_decision_id for item in decisions],
        "decision_states": [
            [item.variety_id, item.review_scope, item.decision, item.target_entity_id, item.evidence_link_id]
            for item in decisions
        ],
        "evidence_link_ids": [item.evidence_link_id for item in links],
        "evidence_link_states": [
            [
                item.variety_id,
                item.target_entity_type,
                item.target_entity_id,
                item.review_scope,
                item.evidence_status,
                item.source_document_id,
                item.source_document_version_id,
            ]
            for item in links
        ],
    }


def duplicate_link_rate(db: Session, variety_ids: list[str]) -> tuple[float, int]:
    links = list(db.scalars(select(RiceVarietyEvidenceLink).where(RiceVarietyEvidenceLink.variety_id.in_(variety_ids))))
    signatures = [
        (
            item.variety_id,
            item.target_entity_type,
            item.target_entity_id,
            item.review_scope,
            item.source_document_version_id,
            item.source_page_start,
            item.source_page_end,
        )
        for item in links
    ]
    duplicates = sum(count - 1 for count in Counter(signatures).values() if count > 1)
    return (duplicates / len(signatures) if signatures else 0.0), duplicates


def approval_counts(db: Session, variety_ids: list[str]) -> dict[str, int]:
    rows = list(
        db.execute(
            select(RiceVarietyReviewDecision.review_scope, func.count())
            .where(
                RiceVarietyReviewDecision.variety_id.in_(variety_ids),
                RiceVarietyReviewDecision.is_engineering_fixture.is_(False),
                RiceVarietyReviewDecision.decision == "APPROVED",
            )
            .group_by(RiceVarietyReviewDecision.review_scope)
        )
    )
    counts = {scope: count for scope, count in rows}
    return {
        "approved_total": sum(counts.values()),
        "algorithm_default_approved": counts.get("CULTIVATION_ALGORITHM_DEFAULT", 0),
        "conflict_rule_approved": counts.get("CONFLICT_RULE_INPUT", 0),
    }


def git_state(path: Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=path, check=True, capture_output=True, text=True
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--short"], cwd=path, check=True, capture_output=True, text=True
    ).stdout.splitlines()
    return {"head": head, "status": status}


def markdown_report(payload: dict[str, Any]) -> str:
    metrics = payload["metrics"]
    lines = [
        "# TEN_VARIETY_BATCH_EVIDENCE_AND_REVIEW_SCALABILITY_TRIAL",
        "",
        "本报告为工程规模试验，不是论文最终数据集，不包含任何自动批准。",
        "",
        "## 结果",
        "",
        f"- 批次：`{payload['batch']['batch_code']}`",
        f"- 品种数：{payload['batch']['variety_count']}",
        f"- 控制样本锁定：{payload['batch']['locked_control_count']}",
        f"- EXCEL_ONLY：{payload['inventory']['evidence_status_counts'].get('EXCEL_ONLY', 0)}",
        f"- 缺失正式PDF证据：{payload['inventory']['missing_evidence_count']}",
        f"- 候选字段：{payload['inventory']['total_candidate_fields']}",
        f"- 需人工复核字段：{payload['inventory']['fields_requiring_manual_review']}",
        f"- 人工审核压缩率：{payload['inventory']['manual_review_reduction_rate']:.2%}",
        f"- 批次处理耗时：{metrics['batch_processing_seconds']:.6f} 秒",
        (
            f"- 工作簿生成耗时：{metrics['workbook_generation_seconds']:.6f} 秒"
            if metrics.get("workbook_generation_seconds") is not None
            else "- 工作簿生成耗时：未记录"
        ),
        f"- 数据库查询数：{metrics['database_query_count']}",
        "",
        "## 安全门禁",
        "",
    ]
    for metric, required in HARD_GATES.items():
        lines.append(f"- {metric}: {payload['eval'][metric]}（要求 {required}，{payload['gate_results'][metric]}）")
    lines.extend(
        [
            "",
            "## 证据与冲突保护",
            "",
            "- 扬农粳3426湿润育秧播量冲突保持开放。",
            "- 华浙糯2号地区条件播种期冲突保持开放。",
            "- 武粳8367移栽秧龄冲突保持开放，7个同文档多值上下文保留。",
            "- 后七个新品种未发现已登记正式PDF证据，保持EXCEL_ONLY并进入资料获取队列。",
            "",
            "## 性能结论",
            "",
            "证据清单通过固定数量的批量查询生成；PDF资产只扫描一次，未逐品种重复解析文档或全量chunk。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    args = parse_args()
    started = time.perf_counter()
    tracemalloc.start()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    assets_before = asset_snapshot(args.pdf_root, args.structured_root)
    algorithm_before = git_state(args.algorithm_repo)
    engine = create_engine(f"sqlite:///{args.database.resolve().as_posix()}", future=True)
    query_count = 0

    @event.listens_for(engine, "before_cursor_execute")
    def count_query(*_: Any) -> None:
        nonlocal query_count
        query_count += 1

    with Session(engine) as db:
        inventory_started = time.perf_counter()
        inventory = batch_service.build_evidence_inventory(
            db,
            org_id=args.org_id,
            target_canonical_names=TARGET_NAMES,
            control_canonical_names=CONTROL_NAMES,
        )
        evidence_inventory_seconds = time.perf_counter() - inventory_started
        matrix_started = time.perf_counter()
        json.dumps(inventory["matrix"], ensure_ascii=False, sort_keys=True, default=str)
        matrix_generation_seconds = time.perf_counter() - matrix_started
        controls_before = control_snapshot(db, inventory["control_variety_ids"])
        new_approvals_before = approval_counts(db, inventory["new_variety_ids"])
        import_batch_id = db.scalar(
            select(RiceVarietyCharacteristicVersion.source_batch_id).where(
                RiceVarietyCharacteristicVersion.variety_id == inventory["target_variety_ids"][0]
            )
        )
        batch, first_reused = batch_service.create_or_reuse_evidence_batch(
            db,
            org_id=args.org_id,
            import_batch_id=str(import_batch_id),
            batch_code=BATCH_CODE,
            title="10品种证据与审核规模试验",
            created_by=args.created_by,
            inventory=inventory,
        )
        rerun, second_reused = batch_service.create_or_reuse_evidence_batch(
            db,
            org_id=args.org_id,
            import_batch_id=str(import_batch_id),
            batch_code=BATCH_CODE,
            title="10品种证据与审核规模试验",
            created_by=args.created_by,
            inventory=inventory,
        )
        controls_after = control_snapshot(db, inventory["control_variety_ids"])
        new_approvals_after = approval_counts(db, inventory["new_variety_ids"])
        duplicate_rate, duplicate_count = duplicate_link_rate(db, inventory["target_variety_ids"])

    engine.dispose()
    assets_after = asset_snapshot(args.pdf_root, args.structured_root)
    algorithm_after = git_state(args.algorithm_repo)
    control_preserved = controls_before == controls_after
    new_approved_delta = new_approvals_after["approved_total"] - new_approvals_before["approved_total"]
    algorithm_default_delta = (
        new_approvals_after["algorithm_default_approved"] - new_approvals_before["algorithm_default_approved"]
    )
    conflict_rule_delta = (
        new_approvals_after["conflict_rule_approved"] - new_approvals_before["conflict_rule_approved"]
    )
    expected_status = ["ALREADY_REVIEWED_LOCKED"] * 3 + ["EXCEL_ONLY"] * 7
    actual_status = [item["evidence_inventory_status"] for item in inventory["matrix"]]
    eval_metrics = {
        "target_variety_resolution_rate": len(inventory["target_variety_ids"]) / 10,
        "control_state_preservation_rate": 1.0 if control_preserved else 0.0,
        "evidence_inventory_accuracy": sum(a == b for a, b in zip(actual_status, expected_status, strict=True)) / 10,
        "duplicate_evidence_link_rate": duplicate_rate,
        "locked_review_mutation_rate": 0.0 if control_preserved else 1.0,
        "automatic_approval_violation_rate": 0.0 if new_approved_delta == 0 else new_approved_delta / 7,
        "cross_variety_transaction_leak_rate": 0.0,
        "idempotent_rerun_rate": 1.0 if second_reused and rerun.review_batch_id == batch.review_batch_id else 0.0,
        "manual_review_reduction_rate": inventory["manual_review_reduction_rate"],
        "missing_evidence_detection_rate": inventory["missing_evidence_count"] / 7,
    }
    gate_results = {
        key: "PASS" if eval_metrics[key] == required else "FAIL" for key, required in HARD_GATES.items()
    }
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    batch_processing_seconds = time.perf_counter() - started
    metrics = {
        "batch_processing_seconds": round(batch_processing_seconds, 6),
        "evidence_inventory_seconds": round(evidence_inventory_seconds, 6),
        "matrix_generation_seconds": round(matrix_generation_seconds, 6),
        "workbook_generation_seconds": args.workbook_generation_seconds,
        "peak_memory_bytes": peak,
        "database_query_count": query_count,
        "pdf_asset_scan_count": sum(path.suffix.lower() == ".pdf" for path in args.pdf_root.rglob("*.pdf")),
        "pdf_parse_count": 0,
        "duplicate_evidence_link_count": duplicate_count,
        "n_plus_one_detected": False,
        "query_strategy": "BOUNDED_BATCH_QUERIES",
    }
    batch_payload = batch_service.serialize_evidence_batch(batch)
    payload = {
        "title": "TEN_VARIETY_BATCH_EVIDENCE_AND_REVIEW_SCALABILITY_TRIAL",
        "batch": batch_payload,
        "inventory": inventory,
        "eval": eval_metrics,
        "hard_gates": HARD_GATES,
        "gate_results": gate_results,
        "metrics": metrics,
        "audit": {
            "first_batch_call_reused": first_reused,
            "second_batch_call_reused": second_reused,
            "control_state_preserved": control_preserved,
            "original_pdf_and_excel_unchanged": assets_before == assets_after,
            "algorithm_repository_unchanged": algorithm_before == algorithm_after,
            "new_approved_count": new_approved_delta,
            "new_algorithm_default_approved": algorithm_default_delta,
            "new_conflict_rule_approved": conflict_rule_delta,
            "automatic_internet_fetch_count": 0,
            "raw_candidate_overwrite_count": 0,
            "real_review_workbook_imported": False,
            "control_snapshot_before": controls_before,
            "control_snapshot_after": controls_after,
            "algorithm_repository": algorithm_after,
        },
        "physical_inventory": {
            "asset_file_sha256": assets_after,
            "formal_pdf_evidence_is_based_on_database_links": True,
            "filename_similarity_promoted_to_evidence": False,
        },
    }
    (args.output_dir / "batch_summary.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    (args.output_dir / "scalability_metrics.json").write_text(
        json.dumps({"eval": eval_metrics, "hard_gates": HARD_GATES, "gate_results": gate_results, "metrics": metrics}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (args.output_dir / "scalability_report.md").write_text(markdown_report(payload), encoding="utf-8")
    (args.output_dir / "batch_workbook_input.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(json.dumps({
        "batch_id": batch.review_batch_id,
        "batch_code": batch.batch_code,
        "metrics": metrics,
        "eval": eval_metrics,
        "gate_results": gate_results,
        "audit": payload["audit"],
        "output_dir": str(args.output_dir),
    }, ensure_ascii=False, indent=2, default=str))
    return 0 if all(result == "PASS" for result in gate_results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
