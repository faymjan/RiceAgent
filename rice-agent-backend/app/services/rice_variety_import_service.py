from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import (
    Organization,
    RiceVariety,
    RiceVarietyAlias,
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyImportBatch,
    RiceVarietyNameObservation,
    RiceVarietyRawRow,
    RiceVarietyRecordLink,
    RiceVarietySourceFile,
    utc_now,
)


REVIEW_STATUSES = {"RAW", "NORMALIZED", "NEEDS_REVIEW", "APPROVED", "REJECTED", "SUPERSEDED"}
CHARACTERISTICS_ROLE = "VARIETY_CHARACTERISTICS"
CULTIVATION_ROLE = "CULTIVATION_PARAMETERS"
DASH_MARKERS = {"-", "—", "–", "－", "―"}
PERCENT_FIELDS = {"结实率", "整精米率", "垩白粒率", "垩白度", "直链淀粉含量"}
EXPECTED_HEADERS = {
    CHARACTERISTICS_ROLE: [
        "品种名称", "江苏审定编号", "品种特性", "全生育期", "株高", "亩有效穗数", "每穗粒数", "结实率",
        "千粒重", "抗病特性", "整精米率", "垩白粒率", "垩白度", "胶稠度", "直链淀粉含量", "长宽比",
    ],
    CULTIVATION_ROLE: [
        "No.", "品种名称", "生产试验亩产", "适种地区", "生产试验年份", "播种日期", "秧田播种量",
        "湿润育秧每亩播量", "旱育秧每亩播量", "机播秧每盘净种重", "大田用种量", "移栽日期",
        "移栽秧龄", "机插移栽秧龄", "每亩穴数", "机插每亩穴数", "基本苗数", "机插基本苗数",
        "机栽密度", "亩施纯氮", "氮磷钾比例", "基蘖肥与穗肥比例", "搁田时期", "育秧要点",
        "移栽要点", "施肥要点", "管水要点", "病虫草害防治要点",
    ],
}
FIELD_MAP = {
    CHARACTERISTICS_ROLE: {
        "全生育期": ("growth_duration_days", "day"),
        "株高": ("plant_height_cm", "cm"),
        "亩有效穗数": ("effective_panicles_per_mu_10k", "10k panicles/亩"),
        "每穗粒数": ("grains_per_panicle", "grain/panicle"),
        "结实率": ("seed_setting_rate_ratio", "ratio"),
        "千粒重": ("thousand_grain_weight_g", "g"),
        "整精米率": ("milled_rice_rate_ratio", "ratio"),
        "垩白粒率": ("chalky_grain_rate_ratio", "ratio"),
        "垩白度": ("chalkiness_degree_ratio", "ratio"),
        "胶稠度": ("gel_consistency_mm", "mm"),
        "直链淀粉含量": ("amylose_content_ratio", "ratio"),
        "长宽比": ("grain_length_width_ratio", "ratio_value"),
    },
    CULTIVATION_ROLE: {
        "生产试验亩产": ("yield_kg_per_mu", "kg/亩"),
        "大田用种量": ("seed_rate", "kg/亩"),
        "亩施纯氮": ("pure_nitrogen", "kg N/亩"),
    },
}
OUTLIER_RANGES = {
    "全生育期": (80.0, 220.0, "day"),
    "株高": (40.0, 200.0, "cm"),
    "亩有效穗数": (5.0, 40.0, "10k panicles/亩"),
    "每穗粒数": (50.0, 400.0, "grain/panicle"),
    "千粒重": (10.0, 50.0, "g"),
    "胶稠度": (20.0, 120.0, "mm"),
    "长宽比": (1.0, 5.0, "ratio_value"),
}
QUALIFIERS = ("左右", "不超过", "以内", "以上", "以下", "中上等肥力", "适当", "一般", "约", "前")
NUMERIC_RE = re.compile(r"(?<![\d.])(-?\d+(?:\.\d+)?)")
RANGE_RE = re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:~|～|—|–|-|－|至)\s*(-?\d+(?:\.\d+)?)")
PAREN_RE = re.compile(r"[（(]([^()（）]+)[）)]")


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _loads(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value or "")
    except (TypeError, ValueError):
        return default


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_id(prefix: str, *parts: object) -> str:
    digest = hashlib.sha256("\x1f".join(str(part) for part in parts).encode("utf-8")).hexdigest()[:32]
    return f"{prefix}_{digest}"


def normalize_variety_name(value: str | None) -> str | None:
    """Apply only Unicode, whitespace, and width-safe punctuation normalization."""
    if value is None:
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip()
    text = re.sub(r"\s+", " ", text)
    text = text.replace("（", "(").replace("）", ")")
    return text or None


def _raw_json_value(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _display_value(value: Any, data_type: str, number_format: str) -> str | None:
    if value is None:
        return None
    if data_type == "f":
        return str(value)
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, (int, float)) and "%" in (number_format or ""):
        decimals = max(0, len((number_format.split(".", 1)[1].split("%", 1)[0] if "." in number_format else "")))
        return f"{value * 100:.{decimals}f}%"
    return str(value)


def _cell_snapshot(cell: Any, header: str | None, column_number: int) -> dict[str, Any]:
    value = _raw_json_value(cell.value)
    display = _display_value(cell.value, cell.data_type, cell.number_format or "General")
    return {
        "column_number": column_number,
        "column_letter": get_column_letter(column_number),
        "header": header,
        "raw_value": value,
        "display_value": display,
        "data_type": cell.data_type,
        "number_format": cell.number_format or "General",
        "is_blank_null": cell.value is None,
        "is_empty_string": cell.value == "",
        "is_dash_marker": isinstance(cell.value, str) and cell.value.strip() in DASH_MARKERS,
    }


def _row_values(row: dict[str, Any]) -> dict[str, Any]:
    return {cell["header"]: cell["raw_value"] for cell in row["cells"] if cell.get("header")}


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text if text else None


def _is_placeholder_34(value: Any) -> bool:
    if isinstance(value, bool) or value is None:
        return False
    if isinstance(value, (int, float)):
        return float(value) == 34.0
    return bool(re.fullmatch(r"34(?:\.0+)?%?", str(value).strip()))


def _unit_from_text(text: str, fallback: str | None) -> str | None:
    if "%" in text:
        return "ratio"
    for marker, unit in (
        ("公斤", "kg"), ("千克", "kg"), ("kg", "kg"), ("克", "g"), ("毫米", "mm"), ("mm", "mm"),
        ("厘米", "cm"), ("cm", "cm"), ("天", "day"), ("万穴", "10k hills/亩"), ("万苗", "10k seedlings/亩"),
        ("万穗", "10k panicles/亩"), ("万", "10k/亩"), ("穴", "hill"), ("株", "plant"),
    ):
        if marker.lower() in text.lower():
            if fallback == "kg N/亩" and unit == "kg":
                return fallback
            if fallback in {"kg/亩", "kg N/亩"} and unit == "kg":
                return fallback
            return unit
    return fallback


def _ocr_suspected(role: str, field_name: str, text: str) -> bool:
    """Conservative semantic detector matching the pre-audit review categories."""
    if len(text) < 20:
        return False
    tokens = NUMERIC_RE.findall(text)
    digit_density = sum(char.isdigit() for char in text) / len(text)
    percent_count = text.count("%")
    if role == CHARACTERISTICS_ROLE and field_name == "品种特性":
        heavy_quote_damage = text.count("‘") >= 5 or text.count("“") >= 3
        repeated_percent_damage = "%%" in text
        compact_percent_damage = re.search(r"(?:%\d+){3,}", text) is not None
        annotated_dense_note = "（注：" in text and len(text) >= 300 and percent_count >= 5
        return heavy_quote_damage or repeated_percent_damage or compact_percent_damage or annotated_dense_note
    if role == CHARACTERISTICS_ROLE:
        return field_name == "全生育期" and len(tokens) >= 3 and digit_density >= 0.30
    if field_name in {"播种日期", "移栽秧龄"}:
        return len(text) >= 30 and len(tokens) >= 6 and digit_density >= 0.30
    if field_name == "基蘖肥与穗肥比例":
        return len(text) >= 30 and len(tokens) >= 4 and percent_count >= 3 and digit_density >= 0.20
    if field_name == "施肥要点":
        return len(text) >= 30 and len(tokens) >= 4 and percent_count >= 3 and digit_density >= 0.20
    if field_name == "育秧要点":
        return len(text) >= 60 and len(tokens) >= 8 and digit_density >= 0.25
    if field_name == "生产试验亩产":
        return len(text) >= 30 and len(tokens) >= 3 and digit_density >= 0.30
    if field_name == "氮磷钾比例":
        return len(text) >= 30 and len(tokens) >= 7 and digit_density >= 0.28
    return False


def parse_value(value: Any, *, field_name: str, expected_unit: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "raw_value": _raw_json_value(value),
        "normalized_value": None,
        "min_value": None,
        "max_value": None,
        "unit": expected_unit,
        "parse_status": "MISSING",
        "parse_warnings": [],
        "conversion_formula": None,
        "qualifiers": [],
        "condition_text": None,
    }
    if value is None:
        return result
    if value == "":
        result["parse_status"] = "MISSING_EMPTY_STRING"
        return result
    text = str(value).strip()
    if text in DASH_MARKERS:
        result["parse_status"] = "NOT_REPORTED"
        return result
    if _is_placeholder_34(value):
        result["parse_status"] = "PLACEHOLDER_34_UNRESOLVED"
        result["parse_warnings"].append("possible_batch_placeholder_34_requires_source_review")
        return result

    result["qualifiers"] = [item for item in QUALIFIERS if item in text]
    result["condition_text"] = text if result["qualifiers"] or "（" in text or "(" in text else None
    result["unit"] = _unit_from_text(text, expected_unit)
    range_match = RANGE_RE.search(text)
    numbers = [float(item) for item in NUMERIC_RE.findall(text)]
    if not numbers:
        result["parse_status"] = "UNPARSED_TEXT"
        result["parse_warnings"].append("no_unambiguous_numeric_value")
        return result

    if range_match:
        low, high = float(range_match.group(1)), float(range_match.group(2))
        result["min_value"], result["max_value"] = min(low, high), max(low, high)
        result["normalized_value"] = None
        result["parse_status"] = "PARSED_RANGE_WITH_UNIT" if result["unit"] else "PARSED_RANGE"
    else:
        result["normalized_value"] = numbers[0]
        result["min_value"] = numbers[0]
        result["max_value"] = numbers[0]
        result["parse_status"] = "PARSED_WITH_UNIT" if result["unit"] else "PARSED_NUMBER"

    if field_name in PERCENT_FIELDS:
        candidate = result["normalized_value"] if result["normalized_value"] is not None else result["min_value"]
        if candidate is not None:
            if "%" in text or candidate > 1:
                converted = candidate / 100.0
                result["normalized_value"] = converted
                result["min_value"] = (result["min_value"] / 100.0) if result["min_value"] is not None else None
                result["max_value"] = (result["max_value"] / 100.0) if result["max_value"] is not None else None
                result["conversion_formula"] = "percent_points / 100"
                result["parse_status"] = "PARSED_PERCENT_POINTS_WITH_WARNING"
                result["parse_warnings"].append("percent_points_converted_to_ratio_candidate")
            else:
                result["unit"] = "ratio"
                result["parse_status"] = "PARSED_RATIO_DECIMAL"
                result["parse_warnings"].append("source_uses_zero_to_one_ratio_scale")
            if candidate < 0 or candidate > 100:
                result["parse_status"] = "OUTLIER_NEEDS_REVIEW"
                result["parse_warnings"].append("percent_out_of_range")

    bounds = OUTLIER_RANGES.get(field_name)
    raw_candidate = numbers[0]
    if bounds and not (bounds[0] <= raw_candidate <= bounds[1]):
        result["parse_status"] = "OUTLIER_NEEDS_REVIEW"
        result["parse_warnings"].append(f"outside_conservative_range:{bounds[0]}:{bounds[1]}:{bounds[2]}")
    return result


def normalize_year(value: Any) -> tuple[int | None, str]:
    if value is None or value == "":
        return None, "MISSING"
    if isinstance(value, bool):
        return None, "INVALID_NEEDS_REVIEW"
    if isinstance(value, (int, float)) and float(value).is_integer():
        year = int(value)
    else:
        match = re.fullmatch(r"\s*(\d{4})\s*年?\s*", str(value))
        if not match:
            return None, "INVALID_NEEDS_REVIEW"
        year = int(match.group(1))
    return (year, "NORMALIZED") if 1900 <= year <= 2100 else (None, "INVALID_NEEDS_REVIEW")


@dataclass
class CandidateBundle:
    manifest: dict[str, Any]
    files: list[dict[str, Any]] = field(default_factory=list)
    raw_rows: list[dict[str, Any]] = field(default_factory=list)
    varieties: list[dict[str, Any]] = field(default_factory=list)
    name_observations: list[dict[str, Any]] = field(default_factory=list)
    aliases: list[dict[str, Any]] = field(default_factory=list)
    approvals: list[dict[str, Any]] = field(default_factory=list)
    characteristics: list[dict[str, Any]] = field(default_factory=list)
    cultivation_parameters: list[dict[str, Any]] = field(default_factory=list)
    record_links: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)
    duplicate_groups: list[dict[str, Any]] = field(default_factory=list)
    conflict_groups: list[dict[str, Any]] = field(default_factory=list)
    missingness: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def workbook_payload(self) -> dict[str, Any]:
        return {
            "summary": self.summary,
            "varieties": self.varieties,
            "name_observations": self.name_observations,
            "aliases": self.aliases,
            "approvals": self.approvals,
            "characteristics": self.characteristics,
            "cultivation_parameters": self.cultivation_parameters,
            "duplicate_groups": self.duplicate_groups,
            "conflict_groups": self.conflict_groups,
            "issues": self.issues,
            "missingness": self.missingness,
            "record_links": self.record_links,
        }


def _read_source_file(batch_root: Path, file_entry: dict[str, Any], batch_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    path = (batch_root / file_entry["file_name"]).resolve()
    if batch_root.resolve() not in path.parents:
        raise ValueError("source file must stay inside batch root")
    actual_sha = sha256_file(path)
    expected_sha = str(file_entry["reference_sha256"]).lower()
    if actual_sha != expected_sha:
        raise ValueError(f"source SHA mismatch for {path.name}: expected {expected_sha}, got {actual_sha}")

    workbook = load_workbook(path, read_only=True, data_only=False)
    try:
        if len(workbook.sheetnames) != 1:
            raise ValueError(f"expected one worksheet in {path.name}, found {workbook.sheetnames}")
        sheet = workbook[workbook.sheetnames[0]]
        header_cells = next(sheet.iter_rows(min_row=1, max_row=1))
        logical_headers = [str(cell.value) for cell in header_cells if cell.value not in (None, "")]
        role = file_entry["role"]
        if logical_headers != EXPECTED_HEADERS[role]:
            raise ValueError(f"header mapping failed for {path.name}: {logical_headers}")
        logical_columns = len(logical_headers)
        last_nonempty = 1
        rows: list[dict[str, Any]] = []
        source_file_id = stable_id("rv_file", batch_id, role, actual_sha)
        for cells in sheet.iter_rows(min_row=2, min_col=1, max_col=logical_columns):
            if all(cell.value is None for cell in cells):
                continue
            last_nonempty = cells[0].row
            snapshots = [
                _cell_snapshot(cell, logical_headers[index], index + 1)
                for index, cell in enumerate(cells)
            ]
            row_hash_payload = {
                "file_sha256": actual_sha,
                "sheet_name": sheet.title,
                "source_row_number": cells[0].row,
                "cells": snapshots,
            }
            raw_hash = hashlib.sha256(_json(row_hash_payload).encode("utf-8")).hexdigest()
            rows.append(
                {
                    "raw_row_id": stable_id("rv_row", source_file_id, sheet.title, cells[0].row, raw_hash),
                    "import_batch_id": batch_id,
                    "source_file_id": source_file_id,
                    "role": role,
                    "sheet_name": sheet.title,
                    "source_row_number": cells[0].row,
                    "cells": snapshots,
                    "raw_row_hash": raw_hash,
                    "ingestion_status": "RAW",
                    "normalization_status": "NORMALIZED",
                }
            )
        info = {
            "source_file_id": source_file_id,
            "import_batch_id": batch_id,
            "file_role": role,
            "original_file_name": file_entry.get("original_file_name") or path.name,
            "stored_reference": f"batch:{batch_id}/{file_entry['file_name'].replace('\\', '/')}",
            "current_file_name": path.name,
            "file_sha256": actual_sha,
            "sheet_name": sheet.title,
            "worksheet_max_row": sheet.max_row,
            "worksheet_max_column": sheet.max_column,
            "last_nonempty_row": last_nonempty,
            "row_count": len(rows),
            "column_count": logical_columns,
            "headers": logical_headers,
        }
        return info, rows
    finally:
        workbook.close()


def _issue(
    bundle: CandidateBundle,
    *,
    issue_type: str,
    raw_rows: Iterable[dict[str, Any]],
    field_name: str | None,
    raw_values: Any,
    severity: str,
    description: str,
    recommended_action: str,
    variety_id: str | None = None,
) -> dict[str, Any]:
    rows = list(raw_rows)
    source_ids = [row["raw_row_id"] for row in rows]
    source_file_id = rows[0]["source_file_id"] if rows and len({row["source_file_id"] for row in rows}) == 1 else None
    item = {
        "issue_id": stable_id("rv_issue", bundle.manifest["batch_id"], issue_type, field_name or "", *source_ids, _json(raw_values)),
        "import_batch_id": bundle.manifest["batch_id"],
        "source_file_id": source_file_id,
        "source_raw_row_ids": source_ids,
        "variety_id": variety_id,
        "issue_type": issue_type,
        "field_name": field_name,
        "raw_values": raw_values if isinstance(raw_values, list) else [raw_values],
        "severity": severity,
        "status": "OPEN",
        "description": description,
        "recommended_action": recommended_action,
    }
    bundle.issues.append(item)
    return item


def _abnormal_issues(bundle: CandidateBundle, rows: list[dict[str, Any]]) -> dict[str, int]:
    counts: Counter[str] = Counter()
    for row in rows:
        values = _row_values(row)
        for cell in row["cells"]:
            field_name = cell["header"]
            value = cell["raw_value"]
            if cell["is_dash_marker"]:
                _issue(
                    bundle, issue_type="MISSING_MARKER_DASH", raw_rows=[row], field_name=field_name,
                    raw_values=value, severity="REVIEW", description="Source cell contains a dash missing marker, distinct from null and zero.",
                    recommended_action="Keep as NOT_REPORTED; verify only against source evidence.",
                )
                counts["MISSING_MARKER_DASH"] += 1
            if _is_placeholder_34(value):
                _issue(
                    bundle, issue_type="PLACEHOLDER_34", raw_rows=[row], field_name=field_name,
                    raw_values=value, severity="HIGH_REVIEW", description="Standalone 34/34% matches the batch placeholder candidate pattern.",
                    recommended_action="Do not use as a normalized algorithm value until source review resolves it.",
                )
                counts["PLACEHOLDER_34"] += 1

            if field_name in PERCENT_FIELDS and value not in (None, "") and not cell["is_dash_marker"] and not _is_placeholder_34(value):
                text = str(value).strip()
                numbers = [float(item) for item in NUMERIC_RE.findall(text)]
                if numbers:
                    number = numbers[0]
                    if "%" not in text and 0 <= number <= 1:
                        _issue(
                            bundle, issue_type="PERCENT_0_TO_1_DECIMAL", raw_rows=[row], field_name=field_name,
                            raw_values=value, severity="REVIEW", description="Percentage field uses a zero-to-one decimal scale.",
                            recommended_action="Preserve the ratio and raw scale; do not multiply automatically in stored raw values.",
                        )
                        counts["PERCENT_0_TO_1_DECIMAL"] += 1
                    if "%" in text and (number < 0 or number > 100):
                        _issue(
                            bundle, issue_type="PERCENT_OUT_OF_RANGE", raw_rows=[row], field_name=field_name,
                            raw_values=value, severity="HIGH_REVIEW", description=f"Parsed percentage {number} is outside 0-100.",
                            recommended_action="Retain candidate parsing but block automatic use pending source review.",
                        )
                        counts["PERCENT_OUT_OF_RANGE"] += 1

            parse = parse_value(value, field_name=field_name, expected_unit=FIELD_MAP.get(row["role"], {}).get(field_name, (None, None))[1])
            if parse["parse_status"] == "OUTLIER_NEEDS_REVIEW" and field_name in {*OUTLIER_RANGES, *PERCENT_FIELDS}:
                _issue(
                    bundle, issue_type="AGRONOMIC_VALUE_OUTLIER", raw_rows=[row], field_name=field_name,
                    raw_values=value, severity="HIGH_REVIEW", description="Value is outside a conservative parsing range; no correction was made.",
                    recommended_action="Compare with the original publication before approving any normalized value.",
                )
                counts["AGRONOMIC_VALUE_OUTLIER"] += 1

            text = _text(value) or ""
            unit_issue = (
                (field_name == "机播秧每盘净种重" and ("公斤" in text or "千克" in text))
                or (field_name == "每亩穴数" and ("万丛" in text or "万蔸" in text))
                or (
                    field_name in {"基本苗数", "机插基本苗数"}
                    and re.match(r"^\s*每穴", text) is not None
                    and "株" in text
                )
            )
            if unit_issue:
                _issue(
                    bundle, issue_type="UNIT_UNEXPECTED_OR_AMBIGUOUS", raw_rows=[row], field_name=field_name,
                    raw_values=value, severity="HIGH_REVIEW", description="Observed unit or basis does not match the field's expected per-mu meaning.",
                    recommended_action="Retain raw text; review unit, basis, and condition before any conversion.",
                )
                counts["UNIT_UNEXPECTED_OR_AMBIGUOUS"] += 1

            if _ocr_suspected(row["role"], field_name, text):
                _issue(
                    bundle, issue_type="OCR_SUSPECTED_DAMAGED_TEXT", raw_rows=[row], field_name=field_name,
                    raw_values=value, severity="HIGH_REVIEW", description="Long text has unusually dense numeric/percent/quote patterns and may be damaged.",
                    recommended_action="Retain verbatim text and compare with the original source; do not repair automatically.",
                )
                counts["OCR_SUSPECTED_DAMAGED_TEXT"] += 1
    return dict(counts)


def _missingness(rows: list[dict[str, Any]], files: list[dict[str, Any]]) -> list[dict[str, Any]]:
    file_by_id = {item["source_file_id"]: item for item in files}
    result: list[dict[str, Any]] = []
    for source_file_id, grouped in _group(rows, lambda item: item["source_file_id"]).items():
        total = len(grouped)
        headers = file_by_id[source_file_id]["headers"]
        for header in headers:
            cells = [next(cell for cell in row["cells"] if cell["header"] == header) for row in grouped]
            null_count = sum(cell["is_blank_null"] for cell in cells)
            empty_count = sum(cell["is_empty_string"] for cell in cells)
            dash_count = sum(cell["is_dash_marker"] for cell in cells)
            missing_count = null_count + empty_count + dash_count
            result.append({
                "source_file_id": source_file_id,
                "file_role": file_by_id[source_file_id]["file_role"],
                "sheet_name": file_by_id[source_file_id]["sheet_name"],
                "field_name": header,
                "data_row_count": total,
                "missing_count": missing_count,
                "missing_rate": missing_count / total if total else 0.0,
                "null_count": null_count,
                "empty_string_count": empty_count,
                "dash_marker_count": dash_count,
            })
    return result


def _group(items: Iterable[dict[str, Any]], key) -> dict[Any, list[dict[str, Any]]]:
    grouped: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        grouped[key(item)].append(item)
    return dict(grouped)


def _duplicate_key(row: dict[str, Any]) -> str:
    values = _row_values(row)
    if row["role"] == CULTIVATION_ROLE:
        values = {key: value for key, value in values.items() if key != "No."}
    return _json(values)


def _build_duplicates(bundle: CandidateBundle, rows: list[dict[str, Any]]) -> None:
    grouped = _group(rows, lambda row: (row["role"], _duplicate_key(row)))
    for (role, fingerprint), members in grouped.items():
        if len(members) <= 1:
            continue
        group = {
            "duplicate_group_id": stable_id("rv_dup", bundle.manifest["batch_id"], role, fingerprint),
            "file_role": role,
            "source_raw_row_ids": [row["raw_row_id"] for row in members],
            "source_row_numbers": [row["source_row_number"] for row in members],
            "group_size": len(members),
            "status": "EXACT_DUPLICATE_COLLAPSED",
        }
        bundle.duplicate_groups.append(group)
        _issue(
            bundle, issue_type="EXACT_DUPLICATE_COLLAPSED", raw_rows=members, field_name=None,
            raw_values=group["source_row_numbers"], severity="REVIEW", description="Rows are identical except for business sequence fields.",
            recommended_action="Keep every raw row; review the single normalized candidate linked to all source rows.",
        )


def _build_varieties(bundle: CandidateBundle, rows: list[dict[str, Any]]) -> dict[str, str]:
    names = sorted({_text(_row_values(row).get("品种名称")) for row in rows if _text(_row_values(row).get("品种名称"))})
    normalized_groups: dict[str, list[str]] = defaultdict(list)
    for name in names:
        normalized_groups[normalize_variety_name(name) or name].append(name)
    name_to_variety: dict[str, str] = {}
    for normalized, raw_names in normalized_groups.items():
        canonical = sorted(raw_names)[0]
        review_status = "NEEDS_REVIEW" if len(raw_names) > 1 or PAREN_RE.search(canonical) else "NORMALIZED"
        variety_id = stable_id("rv", bundle.manifest["batch_id"], normalized)
        item = {
            "variety_id": variety_id,
            "canonical_name": canonical,
            "normalized_name": normalized,
            "variety_type": None,
            "indica_japonica_type": "INDICA" if "籼" in canonical else "JAPONICA" if "粳" in canonical else None,
            "hybrid_type": "HYBRID" if any(marker in canonical for marker in ("优", "两优")) else None,
            "entity_status": "CANDIDATE",
            "review_status": review_status,
        }
        bundle.varieties.append(item)
        for raw_name in raw_names:
            name_to_variety[raw_name] = variety_id
    return name_to_variety


def _build_names_aliases(bundle: CandidateBundle, rows: list[dict[str, Any]], name_to_variety: dict[str, str]) -> None:
    alias_groups: dict[tuple[str, str], list[str]] = defaultdict(list)
    for row in rows:
        raw_name = _text(_row_values(row).get("品种名称"))
        if not raw_name:
            continue
        normalized = normalize_variety_name(raw_name) or raw_name
        variety_id = name_to_variety[raw_name]
        bundle.name_observations.append({
            "name_observation_id": stable_id("rv_name_obs", row["raw_row_id"], raw_name),
            "variety_id": variety_id,
            "raw_name": raw_name,
            "normalized_name": normalized,
            "source_raw_row_id": row["raw_row_id"],
            "source_row_number": row["source_row_number"],
            "source_role": row["role"],
            "observation_type": "SOURCE_NAME",
            "match_status": "EXACT_NAME_MATCH",
            "match_reason": "Exact source name mapped to a candidate entity; no fuzzy correction applied.",
            "confidence": 1.0,
            "review_status": "NEEDS_REVIEW" if PAREN_RE.search(raw_name) else "NORMALIZED",
        })
        for match in PAREN_RE.finditer(raw_name):
            alias = match.group(1).strip()
            if alias:
                alias_groups[(variety_id, alias)].append(row["raw_row_id"])
    for (variety_id, alias), source_ids in sorted(alias_groups.items()):
        bundle.aliases.append({
            "alias_id": stable_id("rv_alias", variety_id, alias),
            "variety_id": variety_id,
            "alias_name": alias,
            "alias_type": "ALIAS_CANDIDATE",
            "source_raw_row_ids": sorted(set(source_ids)),
            "review_status": "NEEDS_REVIEW",
        })


def _approval_year(value: str | None) -> int | None:
    match = re.search(r"(20\d{2})", value or "")
    return int(match.group(1)) if match else None


def _build_approvals(bundle: CandidateBundle, char_rows: list[dict[str, Any]], name_to_variety: dict[str, str]) -> dict[tuple[str, str], str]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in char_rows:
        values = _row_values(row)
        name, approval = _text(values.get("品种名称")), _text(values.get("江苏审定编号"))
        if name and approval:
            grouped[(name, approval)].append(row)
    result: dict[tuple[str, str], str] = {}
    approvals_by_name: dict[str, set[str]] = defaultdict(set)
    for (name, approval), members in sorted(grouped.items()):
        approvals_by_name[name].add(approval)
        approval_id = stable_id("rv_approval", name_to_variety[name], approval, "Jiangsu")
        result[(name, approval)] = approval_id
        bundle.approvals.append({
            "approval_id": approval_id,
            "variety_id": name_to_variety[name],
            "approval_number": approval,
            "approval_year": _approval_year(approval),
            "approval_region": "Jiangsu",
            "source_raw_row_ids": [row["raw_row_id"] for row in members],
            "review_status": "NORMALIZED",
        })
    for name, approval_numbers in approvals_by_name.items():
        if len(approval_numbers) <= 1:
            continue
        members = [row for row in char_rows if _text(_row_values(row).get("品种名称")) == name]
        _issue(
            bundle, issue_type="SAME_NAME_MULTIPLE_APPROVAL_NUMBERS", raw_rows=members, field_name="江苏审定编号",
            raw_values=sorted(approval_numbers), severity="HIGH_REVIEW",
            description="The same observed name has multiple approval numbers; approval records remain distinct.",
            recommended_action="Review identity and approval evidence; do not merge approval records automatically.",
            variety_id=name_to_variety[name],
        )
        for item in bundle.approvals:
            if item["variety_id"] == name_to_variety[name]:
                item["review_status"] = "NEEDS_REVIEW"
    return result


def _quality_score(values: dict[str, Any], details: dict[str, dict[str, Any]], *, penalties: int = 0) -> float:
    considered = [key for key in values if key not in {"No."}]
    complete = sum(values.get(key) not in (None, "") and str(values.get(key)).strip() not in DASH_MARKERS for key in considered)
    parsed = sum(
        detail["parse_status"].startswith("PARSED")
        for detail in details.values()
        if detail["raw_value"] not in (None, "") and str(detail["raw_value"]).strip() not in DASH_MARKERS
    )
    denominator = max(1, len(considered))
    score = (0.65 * complete / denominator) + (0.35 * parsed / max(1, len(details))) - (0.08 * penalties)
    return round(max(0.0, min(1.0, score)), 4)


def _characteristics(bundle: CandidateBundle, rows: list[dict[str, Any]], name_to_variety: dict[str, str], approval_ids: dict[tuple[str, str], str]) -> None:
    issue_rows = {raw_id for issue in bundle.issues for raw_id in issue["source_raw_row_ids"]}
    duplicate_lookup: dict[str, list[dict[str, Any]]] = {}
    for group in bundle.duplicate_groups:
        for raw_id in group["source_raw_row_ids"]:
            duplicate_lookup[raw_id] = [row for row in rows if row["raw_row_id"] in group["source_raw_row_ids"]]
    handled: set[str] = set()
    for row in rows:
        if row["raw_row_id"] in handled:
            continue
        source_rows = duplicate_lookup.get(row["raw_row_id"], [row])
        handled.update(item["raw_row_id"] for item in source_rows)
        values = _row_values(row)
        name = _text(values["品种名称"])
        approval = _text(values.get("江苏审定编号"))
        details: dict[str, dict[str, Any]] = {}
        normalized: dict[str, Any] = {}
        for field_name, (target, unit) in FIELD_MAP[CHARACTERISTICS_ROLE].items():
            detail = parse_value(values.get(field_name), field_name=field_name, expected_unit=unit)
            details[field_name] = detail
            normalized[target] = detail["normalized_value"]
        needs_review = any(item["raw_row_id"] in issue_rows for item in source_rows)
        bundle.characteristics.append({
            "characteristic_version_id": stable_id("rv_char", bundle.manifest["batch_id"], *[item["raw_row_hash"] for item in source_rows]),
            "variety_id": name_to_variety[name],
            "approval_id": approval_ids.get((name, approval)) if approval else None,
            "source_batch_id": bundle.manifest["batch_id"],
            **normalized,
            "disease_resistance_raw": _text(values.get("抗病特性")),
            "characteristic_text_raw": _text(values.get("品种特性")),
            "value_details": details,
            "review_status": "NEEDS_REVIEW" if needs_review else "NORMALIZED",
            "quality_score": _quality_score(values, details, penalties=1 if needs_review else 0),
            "source_raw_row_ids": [item["raw_row_id"] for item in source_rows],
            "source_row_numbers": [item["source_row_number"] for item in source_rows],
        })


def _conflict_differences(rows: list[dict[str, Any]]) -> dict[str, list[Any]]:
    skip = {"No.", "品种名称", "适种地区", "生产试验年份"}
    result: dict[str, list[Any]] = {}
    for field_name in EXPECTED_HEADERS[CULTIVATION_ROLE]:
        if field_name in skip:
            continue
        unique: list[Any] = []
        for row in rows:
            value = _row_values(row).get(field_name)
            if _json(value) not in {_json(item) for item in unique}:
                unique.append(value)
        if len(unique) > 1:
            result[field_name] = unique
    return result


def _build_characteristic_conflicts(
    bundle: CandidateBundle,
    rows: list[dict[str, Any]],
    name_to_variety: dict[str, str],
) -> set[str]:
    grouped: dict[tuple[str, int | None, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        values = _row_values(row)
        name = _text(values.get("品种名称")) or ""
        year = _approval_year(_text(values.get("江苏审定编号")))
        if year is None:
            continue
        grouped[(name, year, "江苏（审定来源推定）")].append(row)
    conflicting_raw_ids: set[str] = set()
    for (name, year, region), members in sorted(grouped.items(), key=lambda item: str(item[0])):
        if len(members) <= 1:
            continue
        differences: dict[str, list[Any]] = {}
        for field_name in EXPECTED_HEADERS[CHARACTERISTICS_ROLE]:
            if field_name == "品种名称":
                continue
            unique: list[Any] = []
            for row in members:
                value = _row_values(row).get(field_name)
                if _json(value) not in {_json(item) for item in unique}:
                    unique.append(value)
            if len(unique) > 1:
                differences[field_name] = unique
        conflicting_raw_ids.update(row["raw_row_id"] for row in members)
        group = {
            "conflict_group_id": stable_id("rv_conflict", bundle.manifest["batch_id"], CHARACTERISTICS_ROLE, name, year, region),
            "dataset_role": CHARACTERISTICS_ROLE,
            "variety_name": name,
            "production_trial_year": year,
            "region_raw": region,
            "source_raw_row_ids": [row["raw_row_id"] for row in members],
            "source_row_numbers": [row["source_row_number"] for row in members],
            "group_size": len(members),
            "field_differences": differences,
            "classification": "CONFLICTING_SOURCE_ROWS",
        }
        bundle.conflict_groups.append(group)
        _issue(
            bundle, issue_type="CONFLICTING_SOURCE_ROWS", raw_rows=members, field_name=None,
            raw_values=differences, severity="HIGH_REVIEW",
            description="The same characteristic variety/approval-year/derived-region key has multiple source rows.",
            recommended_action="Retain both characteristic versions and review source evidence without choosing a winner.",
            variety_id=name_to_variety.get(name),
        )
    return conflicting_raw_ids


def _build_conflicts(bundle: CandidateBundle, rows: list[dict[str, Any]], name_to_variety: dict[str, str]) -> set[str]:
    grouped: dict[tuple[str, int | None, str | None], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        values = _row_values(row)
        name = _text(values.get("品种名称"))
        year, _ = normalize_year(values.get("生产试验年份"))
        region = _text(values.get("适种地区"))
        grouped[(name or "", year, region)].append(row)
    conflicting_raw_ids: set[str] = set()
    for (name, year, region), members in sorted(grouped.items(), key=lambda item: str(item[0])):
        if len(members) <= 1:
            continue
        differences = _conflict_differences(members)
        sequence_values = [_row_values(row).get("No.") for row in members]
        if not differences:
            differences = {"No.": sequence_values}
            classification = "EXACT_DUPLICATE_EXCEPT_SEQUENCE"
        elif set(differences) == {"生产试验年份"}:
            classification = "NORMALIZATION_COLLISION_NEEDS_REVIEW"
        else:
            classification = "CONFLICTING_SOURCE_ROWS"
        conflicting_raw_ids.update(row["raw_row_id"] for row in members)
        group = {
            "conflict_group_id": stable_id("rv_conflict", bundle.manifest["batch_id"], name, year, region),
            "dataset_role": CULTIVATION_ROLE,
            "variety_name": name,
            "production_trial_year": year,
            "region_raw": region,
            "source_raw_row_ids": [row["raw_row_id"] for row in members],
            "source_row_numbers": [row["source_row_number"] for row in members],
            "group_size": len(members),
            "field_differences": differences,
            "classification": classification,
        }
        bundle.conflict_groups.append(group)
        _issue(
            bundle, issue_type="CONFLICTING_SOURCE_ROWS", raw_rows=members, field_name=None,
            raw_values=differences, severity="HIGH_REVIEW",
            description="The same variety/year/region has multiple source rows; raw rows and field-level differences are retained.",
            recommended_action="Review the source group; do not select or overwrite a winner automatically.",
            variety_id=name_to_variety.get(name),
        )
    return conflicting_raw_ids


def _condition_branches(values: dict[str, Any]) -> list[dict[str, str]]:
    branches: list[dict[str, str]] = []
    for field_name, value in values.items():
        text = _text(value)
        if not text:
            continue
        qualifiers = [item for item in QUALIFIERS if item in text]
        if qualifiers or "（" in text or "(" in text or "机插" in field_name or "湿润" in field_name or "旱育" in field_name:
            branches.append({"field": field_name, "raw_condition": text, "qualifiers": "、".join(qualifiers)})
    return branches


def _cultivation(bundle: CandidateBundle, rows: list[dict[str, Any]], name_to_variety: dict[str, str], conflicts: set[str]) -> None:
    issue_rows = {raw_id for issue in bundle.issues for raw_id in issue["source_raw_row_ids"]}
    duplicate_lookup: dict[str, list[dict[str, Any]]] = {}
    for group in bundle.duplicate_groups:
        for raw_id in group["source_raw_row_ids"]:
            duplicate_lookup[raw_id] = [row for row in rows if row["raw_row_id"] in group["source_raw_row_ids"]]
    handled: set[str] = set()
    for row in rows:
        if row["raw_row_id"] in handled:
            continue
        source_rows = duplicate_lookup.get(row["raw_row_id"], [row])
        handled.update(item["raw_row_id"] for item in source_rows)
        values = _row_values(row)
        name = _text(values["品种名称"])
        year, year_status = normalize_year(values.get("生产试验年份"))
        if year is None:
            _issue(
                bundle, issue_type="YEAR_MISSING_NEEDS_REVIEW", raw_rows=source_rows, field_name="生产试验年份",
                raw_values=values.get("生产试验年份"), severity="HIGH_REVIEW",
                description="Production trial year is missing or invalid and was not inferred.",
                recommended_action="Review source evidence; do not infer from approval year, adjacent rows, No., or other records.",
                variety_id=name_to_variety[name],
            )
            issue_rows.update(item["raw_row_id"] for item in source_rows)
        details = {
            field_name: parse_value(value, field_name=field_name, expected_unit=FIELD_MAP[CULTIVATION_ROLE].get(field_name, (None, None))[1])
            for field_name, value in values.items()
        }
        yield_detail = details["生产试验亩产"]
        seed_detail = details["大田用种量"]
        nitrogen_detail = details["亩施纯氮"]
        needs_review = any(item["raw_row_id"] in issue_rows or item["raw_row_id"] in conflicts for item in source_rows)
        bundle.cultivation_parameters.append({
            "parameter_version_id": stable_id("rv_cult", bundle.manifest["batch_id"], *[item["raw_row_hash"] for item in source_rows]),
            "variety_id": name_to_variety[name],
            "source_batch_id": bundle.manifest["batch_id"],
            "production_trial_year": year,
            "production_trial_year_raw": _raw_json_value(values.get("生产试验年份")),
            "production_trial_year_parse_status": year_status,
            "region_raw": _text(values.get("适种地区")),
            "region_code_candidate": None,
            "yield_kg_per_mu": yield_detail["normalized_value"],
            "sowing_window_raw": _text(values.get("播种日期")),
            "transplanting_window_raw": _text(values.get("移栽日期")),
            "seedling_age_raw": _text(values.get("移栽秧龄")),
            "machine_seedling_age_raw": _text(values.get("机插移栽秧龄")),
            "seed_rate_raw": _text(values.get("大田用种量")),
            "seed_rate_min": seed_detail["min_value"],
            "seed_rate_max": seed_detail["max_value"],
            "seed_rate_unit": seed_detail["unit"],
            "planting_density_raw": _text(values.get("机栽密度")) or _text(values.get("每亩穴数")) or _text(values.get("机插每亩穴数")),
            "basic_seedling_raw": _text(values.get("基本苗数")) or _text(values.get("机插基本苗数")),
            "pure_nitrogen_raw": _text(values.get("亩施纯氮")),
            "pure_nitrogen_min_kg_per_mu": nitrogen_detail["min_value"],
            "pure_nitrogen_max_kg_per_mu": nitrogen_detail["max_value"],
            "npk_ratio_raw": _text(values.get("氮磷钾比例")),
            "base_tillering_panicle_ratio_raw": _text(values.get("基蘖肥与穗肥比例")),
            "field_drying_raw": _text(values.get("搁田时期")),
            "seedling_management_raw": _text(values.get("育秧要点")),
            "transplanting_management_raw": _text(values.get("移栽要点")),
            "fertilization_management_raw": _text(values.get("施肥要点")),
            "water_management_raw": _text(values.get("管水要点")),
            "pest_disease_management_raw": _text(values.get("病虫草害防治要点")),
            "condition_branches": _condition_branches(values),
            "value_details": details,
            "review_status": "NEEDS_REVIEW" if needs_review else "NORMALIZED",
            "quality_score": _quality_score(values, details, penalties=1 if needs_review else 0),
            "source_raw_row_ids": [item["raw_row_id"] for item in source_rows],
            "source_row_numbers": [item["source_row_number"] for item in source_rows],
        })


def _build_links(bundle: CandidateBundle, char_rows: list[dict[str, Any]], cult_rows: list[dict[str, Any]], name_to_variety: dict[str, str]) -> dict[str, int]:
    char_by_name = _group(char_rows, lambda row: _text(_row_values(row).get("品种名称")))
    cult_by_name = _group(cult_rows, lambda row: _text(_row_values(row).get("品种名称")))
    char_names, cult_names = set(char_by_name), set(cult_by_name)
    exact_names = sorted((char_names & cult_names) - {None})
    for name in exact_names:
        for char_row in char_by_name[name]:
            for cult_row in cult_by_name[name]:
                bundle.record_links.append({
                    "link_id": stable_id("rv_link", char_row["raw_row_id"], cult_row["raw_row_id"], "EXACT_NAME_MATCH"),
                    "characteristic_raw_row_id": char_row["raw_row_id"],
                    "cultivation_raw_row_id": cult_row["raw_row_id"],
                    "variety_id": name_to_variety[name],
                    "match_type": "EXACT_NAME_MATCH",
                    "match_reason": "Exact raw variety name match; no spelling or alias inference.",
                    "confidence": 1.0,
                    "review_status": "NORMALIZED",
                })

    char_unmatched = sorted((char_names - cult_names) - {None})
    cult_unmatched = sorted((cult_names - char_names) - {None})
    char_norm: dict[str, list[str]] = defaultdict(list)
    cult_norm: dict[str, list[str]] = defaultdict(list)
    for name in char_unmatched:
        char_norm[normalize_variety_name(name) or name].append(name)
    for name in cult_unmatched:
        cult_norm[normalize_variety_name(name) or name].append(name)
    normalized_pairs: list[tuple[str, str]] = []
    for normalized in set(char_norm) & set(cult_norm):
        for char_name in char_norm[normalized]:
            for cult_name in cult_norm[normalized]:
                normalized_pairs.append((char_name, cult_name))

    paired_char = {pair[0] for pair in normalized_pairs}
    paired_cult = {pair[1] for pair in normalized_pairs}
    for char_name, cult_name in normalized_pairs:
        for char_row in char_by_name[char_name]:
            for cult_row in cult_by_name[cult_name]:
                bundle.record_links.append({
                    "link_id": stable_id("rv_link", char_row["raw_row_id"], cult_row["raw_row_id"], "NORMALIZED_NAME_MATCH"),
                    "characteristic_raw_row_id": char_row["raw_row_id"],
                    "cultivation_raw_row_id": cult_row["raw_row_id"],
                    "variety_id": None,
                    "match_type": "NORMALIZED_NAME_MATCH",
                    "match_reason": "Only safe Unicode/whitespace/punctuation normalization matches; manual entity review is still required.",
                    "confidence": 0.98,
                    "review_status": "NEEDS_REVIEW",
                })

    alias_pairs: list[tuple[str, str, float, str]] = []
    remaining_char = [name for name in char_unmatched if name not in paired_char]
    remaining_cult = [name for name in cult_unmatched if name not in paired_cult]
    alias_index: dict[str, set[str]] = defaultdict(set)
    for item in bundle.aliases:
        variety = next(v for v in bundle.varieties if v["variety_id"] == item["variety_id"])
        alias_index[item["alias_name"]].add(variety["canonical_name"])
    for char_name in remaining_char:
        for cult_name in remaining_cult:
            char_base = PAREN_RE.sub("", char_name).strip()
            cult_base = PAREN_RE.sub("", cult_name).strip()
            explicit_alias = (
                cult_name in alias_index and char_name in alias_index[cult_name]
            ) or (
                char_name in alias_index and cult_name in alias_index[char_name]
            ) or char_base == cult_name or cult_base == char_name
            score = SequenceMatcher(None, normalize_variety_name(char_name), normalize_variety_name(cult_name)).ratio()
            if explicit_alias:
                alias_pairs.append((char_name, cult_name, max(score, 0.9), "ALIAS_CANDIDATE_MATCH"))
            elif score >= 0.82:
                alias_pairs.append((char_name, cult_name, score, "AMBIGUOUS_MATCH"))

    used_char: set[str] = set()
    used_cult: set[str] = set()
    selected_candidates: list[tuple[str, str, float, str]] = []
    for candidate in sorted(alias_pairs, key=lambda item: item[2], reverse=True):
        if candidate[0] in used_char or candidate[1] in used_cult:
            continue
        used_char.add(candidate[0]); used_cult.add(candidate[1]); selected_candidates.append(candidate)
    for char_name, cult_name, score, match_type in selected_candidates:
        bundle.record_links.append({
            "link_id": stable_id("rv_link_candidate", char_name, cult_name, match_type),
            "characteristic_raw_row_id": char_by_name[char_name][0]["raw_row_id"],
            "cultivation_raw_row_id": cult_by_name[cult_name][0]["raw_row_id"],
            "variety_id": None,
            "match_type": match_type,
            "match_reason": "Candidate-only name relationship; no formal variety_id relationship was created.",
            "confidence": round(score, 4),
            "review_status": "NEEDS_REVIEW",
        })

    final_char_unmatched = [name for name in remaining_char if name not in used_char]
    final_cult_unmatched = [name for name in remaining_cult if name not in used_cult]
    for name in final_char_unmatched:
        for row in char_by_name[name]:
            bundle.record_links.append({
                "link_id": stable_id("rv_link", row["raw_row_id"], "UNMATCHED"),
                "characteristic_raw_row_id": row["raw_row_id"], "cultivation_raw_row_id": None,
                "variety_id": name_to_variety[name], "match_type": "UNMATCHED",
                "match_reason": "No exact or review-candidate cultivation name match.", "confidence": 0.0,
                "review_status": "NEEDS_REVIEW",
            })
    for name in final_cult_unmatched:
        for row in cult_by_name[name]:
            bundle.record_links.append({
                "link_id": stable_id("rv_link", row["raw_row_id"], "UNMATCHED"),
                "characteristic_raw_row_id": None, "cultivation_raw_row_id": row["raw_row_id"],
                "variety_id": name_to_variety[name], "match_type": "UNMATCHED",
                "match_reason": "No exact or review-candidate characteristic name match.", "confidence": 0.0,
                "review_status": "NEEDS_REVIEW",
            })
    return {
        "exact_match_count": len(exact_names),
        "normalized_match_count": len(normalized_pairs),
        "alias_candidate_count": sum(item[3] == "ALIAS_CANDIDATE_MATCH" for item in selected_candidates),
        "ambiguous_count": sum(item[3] == "AMBIGUOUS_MATCH" for item in selected_candidates),
        "unmatched_characteristics_count": len(final_char_unmatched),
        "unmatched_cultivation_count": len(final_cult_unmatched),
        "characteristics_exact_unmatched_before_candidates": len(char_unmatched),
        "cultivation_exact_unmatched_before_candidates": len(cult_unmatched),
    }


def build_candidate_bundle(batch_root: Path) -> CandidateBundle:
    batch_root = batch_root.resolve()
    manifest_path = batch_root / "batch_source.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    required_manifest = {"batch_id", "dataset_type", "crop", "region", "provenance_status", "source_origin_status", "usage_rights", "files"}
    missing_manifest = sorted(required_manifest - set(manifest))
    if missing_manifest:
        raise ValueError(f"batch_source missing required fields: {missing_manifest}")
    roles = {item.get("role") for item in manifest["files"]}
    if roles != {CHARACTERISTICS_ROLE, CULTIVATION_ROLE}:
        raise ValueError(f"batch_source must contain exactly the two expected roles, got {roles}")

    bundle = CandidateBundle(manifest=manifest)
    for entry in manifest["files"]:
        info, rows = _read_source_file(batch_root, entry, manifest["batch_id"])
        bundle.files.append(info)
        bundle.raw_rows.extend(rows)
    if len(bundle.raw_rows) != 689:
        raise ValueError(f"unexplained raw row count: expected 689, got {len(bundle.raw_rows)}")

    char_rows = [row for row in bundle.raw_rows if row["role"] == CHARACTERISTICS_ROLE]
    cult_rows = [row for row in bundle.raw_rows if row["role"] == CULTIVATION_ROLE]
    if len(char_rows) != 336 or len(cult_rows) != 353:
        raise ValueError(f"unexpected source row counts: characteristics={len(char_rows)}, cultivation={len(cult_rows)}")

    abnormal_counts = _abnormal_issues(bundle, bundle.raw_rows)
    bundle.missingness = _missingness(bundle.raw_rows, bundle.files)
    _build_duplicates(bundle, bundle.raw_rows)
    name_to_variety = _build_varieties(bundle, bundle.raw_rows)
    _build_names_aliases(bundle, bundle.raw_rows, name_to_variety)
    approval_ids = _build_approvals(bundle, char_rows, name_to_variety)
    _build_characteristic_conflicts(bundle, char_rows, name_to_variety)
    conflicts = _build_conflicts(bundle, cult_rows, name_to_variety)
    _characteristics(bundle, char_rows, name_to_variety, approval_ids)
    _cultivation(bundle, cult_rows, name_to_variety, conflicts)
    match_stats = _build_links(bundle, char_rows, cult_rows, name_to_variety)

    year_distribution = Counter()
    for row in cult_rows:
        year, _ = normalize_year(_row_values(row).get("生产试验年份"))
        year_distribution[str(year) if year is not None else "unknown"] += 1
    reviewables = [
        *bundle.varieties, *bundle.name_observations, *bundle.aliases, *bundle.approvals,
        *bundle.characteristics, *bundle.cultivation_parameters, *bundle.record_links,
    ]
    review_counts = Counter(item["review_status"] for item in reviewables)
    issue_counts = Counter(item["issue_type"] for item in bundle.issues)
    full_row_duplicate_groups = [
        members
        for members in _group(bundle.raw_rows, lambda row: (row["role"], _json(_row_values(row)))).values()
        if len(members) > 1
    ]
    expected_writes = {
        "import_batches": 1,
        "source_files": len(bundle.files),
        "raw_rows": len(bundle.raw_rows),
        "varieties": len(bundle.varieties),
        "name_observations": len(bundle.name_observations),
        "aliases": len(bundle.aliases),
        "approvals": len(bundle.approvals),
        "characteristic_versions": len(bundle.characteristics),
        "cultivation_parameter_versions": len(bundle.cultivation_parameters),
        "record_links": len(bundle.record_links),
        "data_issues": len(bundle.issues),
    }
    bundle.summary = {
        "title": "RICE_VARIETY_STRUCTURED_DATA_CANDIDATE_IMPORT_DRY_RUN",
        "batch_id": manifest["batch_id"],
        "status": "DRY_RUN_VALIDATED",
        "approval_policy": "CANDIDATE_ONLY_APPROVED_ZERO",
        "files": bundle.files,
        "raw_row_count": len(bundle.raw_rows),
        "raw_row_hash_unique_count": len({row["raw_row_hash"] for row in bundle.raw_rows}),
        "variety_candidate_count": len(bundle.varieties),
        "name_observation_count": len(bundle.name_observations),
        "alias_candidate_count": len(bundle.aliases),
        "alias_candidate_source_observation_count": sum(
            len(item["source_raw_row_ids"]) for item in bundle.aliases
        ),
        "approval_record_count": len(bundle.approvals),
        "characteristic_version_count": len(bundle.characteristics),
        "cultivation_parameter_version_count": len(bundle.cultivation_parameters),
        "exact_full_row_duplicate_group_count": len(full_row_duplicate_groups),
        "exact_full_row_duplicate_row_count": sum(len(items) for items in full_row_duplicate_groups),
        "duplicate_excluding_business_sequence_group_count": len(bundle.duplicate_groups),
        "duplicate_excluding_business_sequence_row_count": sum(
            item["group_size"] for item in bundle.duplicate_groups
        ),
        "conflict_group_count": len(bundle.conflict_groups),
        "conflict_row_count": len({raw_id for item in bundle.conflict_groups for raw_id in item["source_raw_row_ids"]}),
        "placeholder_34_count": issue_counts["PLACEHOLDER_34"],
        "abnormal_issue_count": sum(abnormal_counts.values()),
        "abnormal_issue_counts": dict(sorted(abnormal_counts.items())),
        "total_data_issue_count": len(bundle.issues),
        "year_missing_count": issue_counts["YEAR_MISSING_NEEDS_REVIEW"],
        "year_distribution": dict(sorted(year_distribution.items())),
        "name_matching": match_stats,
        "missingness": bundle.missingness,
        "review_status_counts": dict(sorted(review_counts.items())),
        "approved_count": review_counts["APPROVED"],
        "expected_database_writes": expected_writes,
        "parse_status_counts": dict(sorted(Counter(
            detail["parse_status"]
            for item in [*bundle.characteristics, *bundle.cultivation_parameters]
            for detail in item["value_details"].values()
        ).items())),
        "validation": {
            "manifest_sha_matched": True,
            "headers_mapped": True,
            "all_source_rows_accounted_for": True,
            "all_issues_registerable": True,
            "approved_expected_zero": review_counts["APPROVED"] == 0,
            "safe_to_import_candidates": review_counts["APPROVED"] == 0,
        },
    }
    return bundle


def write_dry_run_reports(bundle: CandidateBundle, report_dir: Path) -> tuple[Path, Path, Path]:
    report_dir.mkdir(parents=True, exist_ok=True)
    summary_path = report_dir / "dry_run_summary.json"
    detail_path = report_dir / "candidate_import_detail.json"
    report_path = report_dir / "dry_run_report.md"
    summary_path.write_text(json.dumps(bundle.summary, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    detail_path.write_text(json.dumps(bundle.workbook_payload(), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    lines = [
        "# RICE_VARIETY_STRUCTURED_DATA_CANDIDATE_IMPORT_DRY_RUN",
        "",
        f"- Batch: `{bundle.summary['batch_id']}`",
        f"- Raw rows: **{bundle.summary['raw_row_count']}**",
        f"- Variety candidates: **{bundle.summary['variety_candidate_count']}**",
        f"- Characteristic versions: **{bundle.summary['characteristic_version_count']}**",
        f"- Cultivation parameter versions: **{bundle.summary['cultivation_parameter_version_count']}**",
        f"- Exact full-row duplicates: **{bundle.summary['exact_full_row_duplicate_group_count']} groups / {bundle.summary['exact_full_row_duplicate_row_count']} rows**",
        f"- Duplicates excluding business sequence: **{bundle.summary['duplicate_excluding_business_sequence_group_count']} groups / {bundle.summary['duplicate_excluding_business_sequence_row_count']} rows**",
        f"- Conflicts: **{bundle.summary['conflict_group_count']} groups / {bundle.summary['conflict_row_count']} rows**",
        f"- Placeholder 34: **{bundle.summary['placeholder_34_count']}**",
        f"- Abnormal issue entries: **{bundle.summary['abnormal_issue_count']}**",
        f"- APPROVED: **{bundle.summary['approved_count']}**",
        "",
        "The report was recalculated from the original Excel files. Candidate values are not approved and are not eligible for automatic numeric recommendations.",
    ]
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return summary_path, detail_path, report_path


def _ensure_import_org(db: Session, org_id: str) -> None:
    if db.get(Organization, org_id):
        return
    db.add(Organization(id=org_id, name=f"Rice variety candidate import ({org_id})"))
    db.flush()


def _model_kwargs(item: dict[str, Any], keys: Iterable[str], *, json_keys: Iterable[str] = ()) -> dict[str, Any]:
    json_set = set(json_keys)
    return {key: _json(item.get(key)) if key in json_set else item.get(key) for key in keys}


def import_candidate_bundle(db: Session, bundle: CandidateBundle, *, org_id: str) -> dict[str, Any]:
    batch_id = bundle.manifest["batch_id"]
    existing = db.get(RiceVarietyImportBatch, batch_id)
    if existing:
        summary = _loads(existing.import_summary, {})
        return {"idempotent": True, "created": False, "batch_id": batch_id, "summary": summary}
    if not bundle.summary.get("validation", {}).get("safe_to_import_candidates"):
        raise ValueError("dry-run validation did not authorize candidate import")
    if bundle.summary.get("approved_count") != 0:
        raise ValueError("candidate import must have APPROVED=0")

    _ensure_import_org(db, org_id)
    file_by_role = {item["file_role"]: item for item in bundle.files}
    batch = RiceVarietyImportBatch(
        import_batch_id=batch_id,
        org_id=org_id,
        batch_code=batch_id,
        dataset_type=bundle.manifest["dataset_type"],
        crop=bundle.manifest["crop"],
        region=bundle.manifest.get("region"),
        source_origin_status=bundle.manifest["source_origin_status"],
        provenance_status=bundle.manifest["provenance_status"],
        usage_rights=bundle.manifest["usage_rights"],
        characteristics_file_sha256=file_by_role[CHARACTERISTICS_ROLE]["file_sha256"],
        cultivation_file_sha256=file_by_role[CULTIVATION_ROLE]["file_sha256"],
        status="NORMALIZED",
        dry_run_summary=_json(bundle.summary),
        import_summary="{}",
        completed_at=None,
    )
    db.add(batch)
    db.flush()

    for item in bundle.files:
        db.add(RiceVarietySourceFile(
            **_model_kwargs(item, (
                "source_file_id", "import_batch_id", "file_role", "original_file_name", "stored_reference", "file_sha256",
                "sheet_name", "row_count", "column_count",
            )),
            header_snapshot=_json(item["headers"]),
        ))

    for item in bundle.raw_rows:
        db.add(RiceVarietyRawRow(
            raw_row_id=item["raw_row_id"], import_batch_id=batch_id, source_file_id=item["source_file_id"],
            sheet_name=item["sheet_name"], source_row_number=item["source_row_number"],
            raw_payload=_json({"role": item["role"], "cells": item["cells"]}), raw_row_hash=item["raw_row_hash"],
            ingestion_status="NORMALIZED", normalization_status=item["normalization_status"],
        ))
    for item in bundle.varieties:
        db.add(RiceVariety(org_id=org_id, **_model_kwargs(item, (
            "variety_id", "canonical_name", "normalized_name", "variety_type", "indica_japonica_type", "hybrid_type",
            "entity_status", "review_status",
        ))))
    for item in bundle.name_observations:
        db.add(RiceVarietyNameObservation(**_model_kwargs(item, (
            "name_observation_id", "variety_id", "raw_name", "normalized_name", "source_raw_row_id", "observation_type",
            "match_status", "match_reason", "confidence", "review_status",
        ))))
    for item in bundle.aliases:
        db.add(RiceVarietyAlias(**_model_kwargs(item, (
            "alias_id", "variety_id", "alias_name", "alias_type", "source_raw_row_ids", "review_status",
        ), json_keys=("source_raw_row_ids",))))
    for item in bundle.approvals:
        db.add(RiceVarietyApproval(**_model_kwargs(item, (
            "approval_id", "variety_id", "approval_number", "approval_year", "approval_region", "source_raw_row_ids", "review_status",
        ), json_keys=("source_raw_row_ids",))))
    for item in bundle.characteristics:
        db.add(RiceVarietyCharacteristicVersion(**_model_kwargs(item, (
            "characteristic_version_id", "variety_id", "approval_id", "source_batch_id", "growth_duration_days", "plant_height_cm",
            "effective_panicles_per_mu_10k", "grains_per_panicle", "seed_setting_rate_ratio", "thousand_grain_weight_g",
            "disease_resistance_raw", "milled_rice_rate_ratio", "chalky_grain_rate_ratio", "chalkiness_degree_ratio",
            "gel_consistency_mm", "amylose_content_ratio", "grain_length_width_ratio", "characteristic_text_raw", "value_details",
            "review_status", "quality_score", "source_raw_row_ids",
        ), json_keys=("value_details", "source_raw_row_ids"))))
    for item in bundle.cultivation_parameters:
        db.add(RiceVarietyCultivationParameterVersion(**_model_kwargs(item, (
            "parameter_version_id", "variety_id", "source_batch_id", "production_trial_year", "region_raw", "region_code_candidate",
            "yield_kg_per_mu", "sowing_window_raw", "transplanting_window_raw", "seedling_age_raw", "machine_seedling_age_raw",
            "seed_rate_raw", "seed_rate_min", "seed_rate_max", "seed_rate_unit", "planting_density_raw", "basic_seedling_raw",
            "pure_nitrogen_raw", "pure_nitrogen_min_kg_per_mu", "pure_nitrogen_max_kg_per_mu", "npk_ratio_raw",
            "base_tillering_panicle_ratio_raw", "field_drying_raw", "seedling_management_raw", "transplanting_management_raw",
            "fertilization_management_raw", "water_management_raw", "pest_disease_management_raw", "condition_branches", "value_details",
            "review_status", "quality_score", "source_raw_row_ids",
        ), json_keys=("condition_branches", "value_details", "source_raw_row_ids"))))
    for item in bundle.record_links:
        db.add(RiceVarietyRecordLink(**_model_kwargs(item, (
            "link_id", "characteristic_raw_row_id", "cultivation_raw_row_id", "variety_id", "match_type", "match_reason",
            "confidence", "review_status",
        ))))
    for item in bundle.issues:
        db.add(RiceVarietyDataIssue(**_model_kwargs(item, (
            "issue_id", "import_batch_id", "source_file_id", "source_raw_row_ids", "variety_id", "issue_type", "field_name",
            "raw_values", "severity", "status", "description", "recommended_action",
        ), json_keys=("source_raw_row_ids", "raw_values"))))

    approved_count = sum(
        db.scalar(select(func.count()).select_from(model).where(model.review_status == "APPROVED")) or 0
        for model in (
            RiceVariety, RiceVarietyNameObservation, RiceVarietyAlias, RiceVarietyApproval,
            RiceVarietyCharacteristicVersion, RiceVarietyCultivationParameterVersion, RiceVarietyRecordLink,
        )
    )
    if approved_count:
        raise ValueError(f"candidate import safety violation: APPROVED={approved_count}")
    import_summary = {
        **bundle.summary,
        "status": "CANDIDATE_IMPORT_COMPLETE",
        "approved_count": 0,
        "database_counts": {
            "source_files": len(bundle.files), "raw_rows": len(bundle.raw_rows), "varieties": len(bundle.varieties),
            "name_observations": len(bundle.name_observations), "aliases": len(bundle.aliases), "approvals": len(bundle.approvals),
            "characteristic_versions": len(bundle.characteristics), "cultivation_parameter_versions": len(bundle.cultivation_parameters),
            "record_links": len(bundle.record_links), "data_issues": len(bundle.issues),
        },
    }
    batch.import_summary = _json(import_summary)
    batch.completed_at = utc_now()
    db.commit()
    return {"idempotent": False, "created": True, "batch_id": batch_id, "summary": import_summary}
