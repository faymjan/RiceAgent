from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

try:
    from openpyxl import load_workbook
except ImportError:  # pragma: no cover - depends on local environment
    load_workbook = None


SCAN_DIRS = [
    "rice_kb_tools/output",
    "rice_kb_tools/data",
    "rice_kb_tools/reports",
    "data",
    "docs",
]

EXPECTED_FILES = [
    "knowledge_items_from_markdown.xlsx",
    "knowledge_items.xlsx",
    "literature_index.xlsx",
    "data_sources_v1.xlsx",
    "source_registry_candidate.xlsx",
    "knowledge_candidates.xlsx",
    "cultivation_params_candidates.xlsx",
    "case_items_candidates.xlsx",
    "rule_items.xlsx",
    "risk_boundaries.xlsx",
    "cultivation_params.xlsx",
    "fertilizer_params.xlsx",
    "soil_thresholds.xlsx",
    "variety_params.xlsx",
    "case_items.xlsx",
    "eval_questions.xlsx",
    "eval_results.xlsx",
    "algorithm_registry.xlsx",
    "algorithm_runs.xlsx",
]

FIELD_ALIASES = {
    "source_id": {"source_id"},
    "source_basis": {"source_basis", "source_reference", "evidence_basis"},
    "candidate_id": {"candidate_id", "record_id", "case_id", "knowledge_id"},
    "review_status": {"review_status", "approval_status", "verified_status", "audit_status"},
    "confidence": {"confidence", "reliability_level", "source_reliability_level"},
    "topic": {"topic", "topic_no", "topic_name"},
    "category": {"category", "rule_category", "case_category"},
    "region": {"region", "province", "city", "district", "area"},
    "growth_stage": {"growth_stage", "stage", "phenology_stage"},
    "variety_type": {"variety_type", "variety", "rice_variety_type"},
    "cultivation_type": {"cultivation_type", "cultivation_method", "planting_mode"},
    "scenario": {"scenario", "application_scenario", "use_case"},
    "keywords": {"keywords", "keyword", "tags"},
    "recommendation": {
        "recommendation",
        "decision_suggestion",
        "management_advice",
        "advice",
        "suggestion",
    },
    "risk_warning": {"risk_warning", "warning", "warnings", "risk_note"},
    "can_be_used_for_prescription": {
        "can_be_used_for_prescription",
        "prescription_allowed",
        "can_generate_prescription",
    },
    "need_manual_review": {"need_manual_review", "manual_review_required"},
    "embedding_text": {"embedding_text", "text_for_embedding", "chunk_text", "content"},
    "rule_id": {"rule_id", "record_id"},
    "risk_id": {"risk_id", "record_id"},
}

METADATA_KEYS = ["topic", "category", "region", "growth_stage"]
APPROVED_REVIEW_STATUSES = {"approved", "verified", "pass", "passed", "reviewed", "已通过", "通过"}
SOURCE_ID_PATTERN = re.compile(r"^RICE_SRC_\d{6}$")

CSV_FIELDS = [
    "file_path",
    "sheet_name",
    "row_count",
    "issue_type",
    "missing_fields",
    "source_id_column",
    "review_status_column",
    "prescription_column",
    "note",
]

INVENTORY_FIELDS = [
    "file_path",
    "status",
    "file_type",
    "sheet_name",
    "row_count",
    "headers",
    "has_source_id",
    "has_candidate_or_record_id",
    "has_review_status",
    "has_confidence_or_reliability_level",
    "has_topic",
    "has_category",
    "has_region",
    "has_growth_stage",
    "has_variety_type",
    "has_cultivation_type",
    "has_scenario",
    "has_keywords",
    "has_recommendation_or_advice",
    "has_risk_warning",
    "has_can_be_used_for_prescription",
    "has_need_manual_review",
    "has_embedding_text",
    "source_id_column",
    "review_status_column",
    "prescription_column",
    "source_id_format_invalid_count",
    "prescription_risk_count",
    "note",
]


def _norm_header(value: Any) -> str:
    return str(value or "").strip().lower()


def _clean_header(value: Any) -> str:
    return str(value or "").strip()


def _rel(path: Path, root: Path) -> str:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def _find_column(headers: list[str], alias_key: str) -> str | None:
    aliases = FIELD_ALIASES[alias_key]
    for header in headers:
        if _norm_header(header) in aliases:
            return header
    return None


def _has(headers: list[str], alias_key: str) -> bool:
    return _find_column(headers, alias_key) is not None


def _truthy(value: Any) -> bool:
    text = str(value or "").strip().lower()
    return text in {"true", "1", "yes", "y", "是", "可", "允许", "approved", "verified"}


def _review_approved(value: Any) -> bool:
    return str(value or "").strip().lower() in APPROVED_REVIEW_STATUSES


def _asset_kind(file_path: str, headers: list[str]) -> str:
    name = Path(file_path).name.lower()
    header_text = " ".join(_norm_header(h) for h in headers)
    if "source" in name or "data_sources" in name or "source_id" in header_text:
        return "source"
    if "knowledge" in name or "embedding_text" in header_text:
        return "knowledge"
    if "risk_bound" in name:
        return "risk_boundary"
    if "rule_item" in name or "rules" in name:
        return "rule"
    if any(key in name for key in ("params", "threshold", "variety")):
        return "parameter"
    if "case" in name:
        return "case"
    if "eval_" in name or "qa" in name:
        return "eval"
    if "algorithm_registry" in name or "algorithm_runs" in name:
        return "algorithm_snapshot"
    return "other"


def _empty_table(
    *,
    file_path: str,
    status: str,
    file_type: str,
    sheet_name: str = "",
    note: str = "",
) -> dict[str, Any]:
    row = {field: "" for field in INVENTORY_FIELDS}
    row.update(
        {
            "file_path": file_path,
            "status": status,
            "file_type": file_type,
            "sheet_name": sheet_name,
            "row_count": 0,
            "headers": "",
            "note": note,
        }
    )
    return row


def _issue_row(table: dict[str, Any], issue_type: str, missing_fields: Iterable[str], note: str) -> dict[str, Any]:
    return {
        "file_path": table["file_path"],
        "sheet_name": table.get("sheet_name", ""),
        "row_count": table.get("row_count", 0),
        "issue_type": issue_type,
        "missing_fields": ";".join(missing_fields),
        "source_id_column": table.get("source_id_column", ""),
        "review_status_column": table.get("review_status_column", ""),
        "prescription_column": table.get("prescription_column", ""),
        "note": note,
    }


def _sample_rows_from_records(
    records: Iterable[dict[str, Any]],
    *,
    source_col: str | None,
    review_col: str | None,
    prescription_col: str | None,
) -> tuple[int, int, int]:
    invalid_source_count = 0
    prescription_risk_count = 0
    scanned = 0
    for record in records:
        scanned += 1
        if source_col:
            source_value = str(record.get(source_col) or "").strip()
            if source_value and not SOURCE_ID_PATTERN.match(source_value):
                invalid_source_count += 1
        if prescription_col and _truthy(record.get(prescription_col)):
            source_ok = bool(source_col and str(record.get(source_col) or "").strip())
            review_ok = bool(review_col and _review_approved(record.get(review_col)))
            if not source_ok or not review_ok:
                prescription_risk_count += 1
    return scanned, invalid_source_count, prescription_risk_count


def _build_table(
    *,
    file_path: str,
    file_type: str,
    sheet_name: str,
    headers: list[str],
    row_count: int,
    note: str = "",
    records: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    source_col = _find_column(headers, "source_id")
    review_col = _find_column(headers, "review_status")
    prescription_col = _find_column(headers, "can_be_used_for_prescription")
    invalid_source_count = 0
    prescription_risk_count = 0
    if records is not None:
        _, invalid_source_count, prescription_risk_count = _sample_rows_from_records(
            records,
            source_col=source_col,
            review_col=review_col,
            prescription_col=prescription_col,
        )

    candidate_or_record = any(_has(headers, key) for key in ("candidate_id", "rule_id", "risk_id"))
    return {
        "file_path": file_path,
        "status": "found",
        "file_type": file_type,
        "sheet_name": sheet_name,
        "row_count": row_count,
        "headers": "|".join(headers),
        "has_source_id": _has(headers, "source_id"),
        "has_candidate_or_record_id": candidate_or_record,
        "has_review_status": _has(headers, "review_status"),
        "has_confidence_or_reliability_level": _has(headers, "confidence"),
        "has_topic": _has(headers, "topic"),
        "has_category": _has(headers, "category"),
        "has_region": _has(headers, "region"),
        "has_growth_stage": _has(headers, "growth_stage"),
        "has_variety_type": _has(headers, "variety_type"),
        "has_cultivation_type": _has(headers, "cultivation_type"),
        "has_scenario": _has(headers, "scenario"),
        "has_keywords": _has(headers, "keywords"),
        "has_recommendation_or_advice": _has(headers, "recommendation"),
        "has_risk_warning": _has(headers, "risk_warning"),
        "has_can_be_used_for_prescription": _has(headers, "can_be_used_for_prescription"),
        "has_need_manual_review": _has(headers, "need_manual_review"),
        "has_embedding_text": _has(headers, "embedding_text"),
        "source_id_column": source_col or "",
        "review_status_column": review_col or "",
        "prescription_column": prescription_col or "",
        "source_id_format_invalid_count": invalid_source_count,
        "prescription_risk_count": prescription_risk_count,
        "note": note,
    }


def _records_from_row(headers: list[str], row: Iterable[Any]) -> dict[str, Any]:
    return {header: value for header, value in zip(headers, row)}


def _read_xlsx(path: Path, root: Path, max_preview_rows: int) -> list[dict[str, Any]]:
    if load_workbook is None:
        return [
            _empty_table(
                file_path=_rel(path, root),
                status="read_error",
                file_type="xlsx",
                note="openpyxl is not available",
            )
        ]
    tables: list[dict[str, Any]] = []
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        return [
            _empty_table(
                file_path=_rel(path, root),
                status="read_error",
                file_type="xlsx",
                note=str(exc),
            )
        ]

    for ws in wb.worksheets:
        first_row = next(ws.iter_rows(min_row=1, max_row=1, values_only=True), None)
        headers = [_clean_header(value) for value in (first_row or []) if _clean_header(value)]
        row_count = max(0, int(ws.max_row or 0) - 1)
        records: list[dict[str, Any]] = []
        if headers:
            interesting = {
                _find_column(headers, "source_id"),
                _find_column(headers, "review_status"),
                _find_column(headers, "can_be_used_for_prescription"),
            }
            interesting = {item for item in interesting if item}
            if interesting or max_preview_rows:
                for row in ws.iter_rows(min_row=2, values_only=True):
                    if not any(value not in (None, "") for value in row):
                        continue
                    records.append(_records_from_row(headers, row))
        tables.append(
            _build_table(
                file_path=_rel(path, root),
                file_type="xlsx",
                sheet_name=ws.title,
                headers=headers,
                row_count=row_count,
                records=records,
            )
        )
    wb.close()
    return tables


def _read_csv(path: Path, root: Path, max_preview_rows: int) -> list[dict[str, Any]]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.reader(fh)
            raw_headers = next(reader, [])
            headers = [_clean_header(value) for value in raw_headers if _clean_header(value)]
            records: list[dict[str, Any]] = []
            row_count = 0
            for row in reader:
                if not any(value.strip() for value in row if isinstance(value, str)):
                    continue
                row_count += 1
                records.append(_records_from_row(headers, row))
        return [
            _build_table(
                file_path=_rel(path, root),
                file_type="csv",
                sheet_name="",
                headers=headers,
                row_count=row_count,
                records=records,
            )
        ]
    except UnicodeDecodeError:
        try:
            with path.open("r", encoding="gbk", errors="replace", newline="") as fh:
                reader = csv.reader(fh)
                raw_headers = next(reader, [])
                headers = [_clean_header(value) for value in raw_headers if _clean_header(value)]
                records = []
                row_count = 0
                for row in reader:
                    if not any(value.strip() for value in row if isinstance(value, str)):
                        continue
                    row_count += 1
                    records.append(_records_from_row(headers, row))
            return [
                _build_table(
                    file_path=_rel(path, root),
                    file_type="csv",
                    sheet_name="",
                    headers=headers,
                    row_count=row_count,
                    note="read with gbk fallback",
                    records=records,
                )
            ]
        except Exception as exc:
            return [_empty_table(file_path=_rel(path, root), status="read_error", file_type="csv", note=str(exc))]
    except Exception as exc:
        return [_empty_table(file_path=_rel(path, root), status="read_error", file_type="csv", note=str(exc))]


def _json_records(value: Any) -> tuple[list[str], int, list[dict[str, Any]], str]:
    if isinstance(value, list):
        records = [item for item in value if isinstance(item, dict)]
        headers = sorted({str(key) for record in records for key in record.keys()})
        return headers, len(value), records, "json list"
    if isinstance(value, dict):
        for key in ("items", "records", "data", "sources", "results", "tasks", "candidates"):
            nested = value.get(key)
            if isinstance(nested, list):
                records = [item for item in nested if isinstance(item, dict)]
                headers = sorted({str(k) for record in records for k in record.keys()})
                return headers, len(nested), records, f"json dict.{key}"
            if isinstance(nested, dict):
                records = [item for item in nested.values() if isinstance(item, dict)]
                headers = sorted({str(k) for record in records for k in record.keys()})
                return headers, len(records), records, f"json dict.{key} values"
        headers = sorted(str(key) for key in value.keys())
        return headers, 1, [value], "json object"
    return [], 0, [], "json scalar"


def _read_json(path: Path, root: Path, max_preview_rows: int) -> list[dict[str, Any]]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        try:
            value = json.loads(path.read_text(encoding="gbk", errors="replace"))
        except Exception as exc:
            return [_empty_table(file_path=_rel(path, root), status="read_error", file_type="json", note=str(exc))]
    except Exception as exc:
        return [_empty_table(file_path=_rel(path, root), status="read_error", file_type="json", note=str(exc))]

    headers, row_count, records, note = _json_records(value)
    return [
        _build_table(
            file_path=_rel(path, root),
            file_type="json",
            sheet_name="",
            headers=headers,
            row_count=row_count,
            note=note,
            records=records,
        )
    ]


def _is_relative_to(path: Path, parent: Path) -> bool:
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _iter_files(root: Path, exclude_dir: Path | None = None) -> list[Path]:
    paths: list[Path] = []
    for rel_dir in SCAN_DIRS:
        base = root / rel_dir
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if exclude_dir and _is_relative_to(path, exclude_dir):
                continue
            if path.is_file() and path.suffix.lower() in {".xlsx", ".csv", ".json"}:
                paths.append(path)
    return sorted(set(paths), key=lambda p: _rel(p, root).lower())


def _scan_file(path: Path, root: Path, max_preview_rows: int) -> list[dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return _read_xlsx(path, root, max_preview_rows)
    if suffix == ".csv":
        return _read_csv(path, root, max_preview_rows)
    if suffix == ".json":
        return _read_json(path, root, max_preview_rows)
    return []


def _classify_issues(tables: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    issues = {
        "missing_source_id": [],
        "missing_review_status": [],
        "metadata_incomplete": [],
        "prescription_risk_candidates": [],
        "candidate_only_assets": [],
    }

    for table in tables:
        if table.get("status") != "found":
            continue
        headers = str(table.get("headers") or "").split("|") if table.get("headers") else []
        kind = _asset_kind(str(table["file_path"]), headers)
        has_source = bool(table.get("has_source_id")) or _has(headers, "source_basis")
        has_review = bool(table.get("has_review_status"))
        missing_metadata = [key for key in METADATA_KEYS if not _has(headers, key)]
        name = Path(str(table["file_path"])).name.lower()

        if kind in {"knowledge", "parameter", "case"} and not has_source:
            issues["missing_source_id"].append(
                _issue_row(table, "missing_source_id", ["source_id"], "formal knowledge/rule/parameter/case asset lacks source_id/source_basis")
            )
        if kind in {"knowledge", "source", "rule", "risk_boundary", "parameter", "case"} and not has_review:
            issues["missing_review_status"].append(
                _issue_row(table, "missing_review_status", ["review_status"], "review status is required before trusted ingestion")
            )
        if kind in {"knowledge", "case"} and missing_metadata:
            issues["metadata_incomplete"].append(
                _issue_row(table, "metadata_incomplete", missing_metadata, "topic/category/region/growth_stage metadata is incomplete")
            )
        if kind == "rule" and not any(_has(headers, key) for key in ("rule_id", "candidate_id")):
            issues["metadata_incomplete"].append(
                _issue_row(table, "metadata_incomplete", ["rule_id or record_id"], "rule_items require rule_id or record_id")
            )
        if kind == "risk_boundary" and not any(_has(headers, key) for key in ("risk_id", "candidate_id")):
            issues["metadata_incomplete"].append(
                _issue_row(table, "metadata_incomplete", ["risk_id or record_id"], "risk_boundaries require risk_id or record_id")
            )
        if kind in {"rule", "risk_boundary"} and not has_source:
            issues["missing_source_id"].append(
                _issue_row(table, "missing_source_id", ["source_id or source_basis"], "rules and risk boundaries require source evidence")
            )
        if kind == "parameter" and not has_source:
            issues["candidate_only_assets"].append(
                _issue_row(table, "candidate_only", ["source_id or source_basis"], "parameter table lacks source evidence and remains candidate/staging")
            )
        if "candidate" in name or "mock_" in name or "template" in name:
            issues["candidate_only_assets"].append(
                _issue_row(table, "candidate_only", [], "candidate/mock/template asset is not verified production knowledge")
            )
        if int(table.get("prescription_risk_count") or 0) > 0:
            issues["prescription_risk_candidates"].append(
                _issue_row(
                    table,
                    "prescription_risk",
                    [],
                    f"{table.get('prescription_risk_count')} rows allow prescription without approved source/review status",
                )
            )
        if kind == "algorithm_snapshot":
            issues["candidate_only_assets"].append(
                _issue_row(
                    table,
                    "algorithm_snapshot_only",
                    [],
                    "Excel algorithm registry/run files are snapshots only; Algorithm Task/Results Registry is the real ledger",
                )
            )
    return issues


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")


def run_audit(root: Path, out_dir: Path, max_preview_rows: int) -> dict[str, Any]:
    root = root.resolve()
    out_dir = out_dir.resolve()
    scanned_files = _iter_files(root, exclude_dir=out_dir)
    tables: list[dict[str, Any]] = []
    for path in scanned_files:
        tables.extend(_scan_file(path, root, max_preview_rows))

    found_names = {path.name.lower() for path in scanned_files}
    expected_status = []
    for expected in EXPECTED_FILES:
        matches = [_rel(path, root) for path in scanned_files if path.name.lower() == expected.lower()]
        if matches:
            expected_status.append({"file_name": expected, "status": "found", "paths": matches})
        else:
            expected_status.append({"file_name": expected, "status": "not_found", "paths": []})
            tables.append(
                _empty_table(
                    file_path=expected,
                    status="not_found",
                    file_type=Path(expected).suffix.lstrip("."),
                    note="expected priority asset not found in scan roots",
                )
            )

    issues = _classify_issues(tables)
    _write_csv(out_dir / "inventory_tables.csv", tables, INVENTORY_FIELDS)
    _write_csv(out_dir / "missing_source_id.csv", issues["missing_source_id"], CSV_FIELDS)
    _write_csv(out_dir / "missing_review_status.csv", issues["missing_review_status"], CSV_FIELDS)
    _write_csv(out_dir / "metadata_incomplete.csv", issues["metadata_incomplete"], CSV_FIELDS)
    _write_csv(out_dir / "prescription_risk_candidates.csv", issues["prescription_risk_candidates"], CSV_FIELDS)
    _write_csv(out_dir / "candidate_only_assets.csv", issues["candidate_only_assets"], CSV_FIELDS)

    status_counts = Counter(str(table.get("status") or "") for table in tables)
    file_type_counts = Counter(str(table.get("file_type") or "") for table in tables if table.get("status") == "found")
    issue_counts = {key: len(value) for key, value in issues.items()}
    summary = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "root": str(root),
        "scan_dirs": SCAN_DIRS,
        "output_dir": str(out_dir),
        "files_scanned_count": len(scanned_files),
        "tables_count": len([table for table in tables if table.get("status") == "found"]),
        "status_counts": dict(status_counts),
        "file_type_counts": dict(file_type_counts),
        "expected_assets": expected_status,
        "issue_counts": issue_counts,
        "scanned_files": [_rel(path, root) for path in scanned_files],
        "rules": {
            "source_id_pattern": SOURCE_ID_PATTERN.pattern,
            "candidate_not_verified": True,
            "prescription_requires_source_id_and_approved_review": True,
            "algorithm_excel_is_snapshot_only": True,
        },
    }
    _write_json(out_dir / "inventory_summary.json", summary)
    return summary


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit trusted ingestion readiness for rice knowledge assets.")
    parser.add_argument("--root", default=".", help="Project root. Run from rice_agent_system root by default.")
    parser.add_argument(
        "--out-dir",
        default="rice_kb_tools/reports/trustworthy_data_audit",
        help="Output directory for audit CSV/JSON reports.",
    )
    parser.add_argument(
        "--max-preview-rows",
        type=int,
        default=0,
        help="Reserved for local debugging; raw row content is not printed by default.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = run_audit(Path(args.root), Path(args.out_dir), max(0, args.max_preview_rows))
    print("trustworthy data audit completed")
    print(f"files_scanned={summary['files_scanned_count']}")
    print(f"tables={summary['tables_count']}")
    print(f"issues={summary['issue_counts']}")
    print(f"output_dir={summary['output_dir']}")


if __name__ == "__main__":
    main()
