from __future__ import annotations

import json
import re
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.farm_operation import FarmOperationRecordCreate
from app.schemas.fertilizer_application import FertilizerApplicationRecordCreate
from app.schemas.chat_file_import_drafts import (
    ChatFileImportDraftConfirmRequest,
    ChatFileImportDraftConfirmResponse,
    ChatFileImportDraftConfirmRowResult,
    ChatFileImportDraftRequest,
    ChatFileImportDraftResponse,
    ChatFileImportDraftTargetType,
)
from app.services import chat_file_service, farm_operation_service, fertilizer_application_service
from app.services.auth_context_service import CurrentUserContext


TABLE_EXTENSIONS = {"csv", "xlsx"}
BUSINESS_TARGETS: tuple[ChatFileImportDraftTargetType, ...] = (
    "fertilizer_record",
    "farm_operation_record",
    "soil_sample_record",
    "yield_record",
)

TARGET_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fertilizer_record": (
        "施肥", "肥料", "尿素", "复合肥", "氮肥", "磷肥", "钾肥", "用量",
        "kg", "亩", "日期", "田块", "fertilizer", "amount", "urea",
    ),
    "farm_operation_record": (
        "农事", "播种", "移栽", "灌溉", "除草", "打药", "收割", "作业",
        "日期", "田块", "operation", "work", "activity",
    ),
    "soil_sample_record": (
        "土壤", "ph", "有机质", "速效氮", "速效磷", "速效钾", "采样点",
        "检测值", "日期", "organic", "available_n", "available_p", "available_k",
    ),
    "yield_record": (
        "产量", "亩产", "实收", "测产", "含水率", "收获", "kg", "日期",
        "田块", "yield", "harvest", "moisture",
    ),
}

FIELD_KEYWORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "fertilizer_record": {
        "date": ("日期", "施肥日期", "date", "time"),
        "field_name": ("田块", "地块", "field", "plot"),
        "fertilizer_type": ("肥料", "肥料类型", "尿素", "复合肥", "氮肥", "fertilizer", "type"),
        "amount": ("用量", "数量", "施用量", "amount", "dosage", "kg"),
        "unit": ("单位", "unit", "kg", "亩"),
        "method": ("方式", "方法", "method"),
        "operator": ("操作人", "负责人", "operator", "person"),
        "note": ("备注", "说明", "note", "remark"),
    },
    "farm_operation_record": {
        "date": ("日期", "作业日期", "date", "time"),
        "field_name": ("田块", "地块", "field", "plot"),
        "operation_type": ("农事", "作业", "类型", "播种", "移栽", "灌溉", "除草", "打药", "收割", "operation"),
        "description": ("描述", "内容", "说明", "description", "activity"),
        "operator": ("操作人", "负责人", "operator", "person"),
        "note": ("备注", "note", "remark"),
    },
    "soil_sample_record": {
        "sample_date": ("采样日期", "检测日期", "日期", "sample_date", "date"),
        "field_name": ("田块", "地块", "field", "plot"),
        "ph": ("ph", "酸碱度"),
        "organic_matter": ("有机质", "organic"),
        "available_n": ("速效氮", "碱解氮", "available_n", "n"),
        "available_p": ("速效磷", "有效磷", "available_p", "p"),
        "available_k": ("速效钾", "available_k", "k"),
        "note": ("备注", "note", "remark"),
    },
    "yield_record": {
        "harvest_date": ("收获日期", "测产日期", "日期", "harvest_date", "date"),
        "field_name": ("田块", "地块", "field", "plot"),
        "yield_value": ("产量", "亩产", "实收", "测产", "yield", "value"),
        "unit": ("单位", "unit", "kg", "亩"),
        "moisture": ("含水率", "水分", "moisture"),
        "note": ("备注", "note", "remark"),
    },
}

REQUIRED_FIELDS: dict[str, tuple[str, ...]] = {
    "fertilizer_record": ("date", "field_name", "fertilizer_type", "amount"),
    "farm_operation_record": ("date", "field_name", "operation_type"),
    "soil_sample_record": ("sample_date", "field_name", "ph"),
    "yield_record": ("harvest_date", "field_name", "yield_value"),
}

CONFIRM_SUPPORTED_TARGETS = {"farm_operation_record", "fertilizer_record"}
CONFIRM_UNSUPPORTED_TARGETS = {"soil_sample_record", "yield_record"}


def _storage_root() -> Path:
    root = Path(settings.chat_file_storage_root)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _draft_index_path() -> Path:
    return _storage_root() / "import_drafts.json"


def _read_drafts() -> dict[str, dict[str, Any]]:
    path = _draft_index_path()
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_drafts(index: dict[str, dict[str, Any]]) -> None:
    path = _draft_index_path()
    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp_path.replace(path)


def _update_draft_record(draft_id: str, updates: dict[str, Any]) -> None:
    index = _read_drafts()
    record = index.get(draft_id)
    if not record:
        return
    record.update(updates)
    index[draft_id] = record
    _write_drafts(index)


def _normalize(value: str) -> str:
    return re.sub(r"[\s_（）()\-/：:]+", "", value.strip().lower())


def _contains_keyword(text: str, keyword: str) -> bool:
    return _normalize(keyword) in _normalize(text)


def _score_target(columns: list[str], file_text: str, target: str) -> int:
    text = " ".join(columns + [file_text])
    return sum(1 for keyword in TARGET_KEYWORDS[target] if _contains_keyword(text, keyword))


def _detect_target(columns: list[str], file_text: str, requested: ChatFileImportDraftTargetType) -> tuple[ChatFileImportDraftTargetType, int]:
    if requested in BUSINESS_TARGETS:
        return requested, _score_target(columns, file_text, requested)
    scores = [(target, _score_target(columns, file_text, target)) for target in BUSINESS_TARGETS]
    target, score = max(scores, key=lambda item: item[1])
    if score <= 0:
        return "unknown", 0
    return target, score


def _map_fields(columns: list[str], target: ChatFileImportDraftTargetType) -> dict[str, str]:
    if target not in FIELD_KEYWORDS:
        return {}
    mapping: dict[str, str] = {}
    used_columns: set[str] = set()
    for field_name, keywords in FIELD_KEYWORDS[target].items():
        for column in columns:
            if column in used_columns:
                continue
            if any(_contains_keyword(column, keyword) for keyword in keywords):
                mapping[field_name] = column
                used_columns.add(column)
                break
    return mapping


def _missing_required(
    target: ChatFileImportDraftTargetType,
    mapping: dict[str, str],
    request: ChatFileImportDraftRequest,
) -> list[str]:
    if target not in REQUIRED_FIELDS:
        return []
    missing = []
    for field in REQUIRED_FIELDS[target]:
        if field == "field_name" and (mapping.get(field) or request.field_id):
            continue
        if field not in mapping:
            missing.append("field_name/field_id" if field == "field_name" else field)
    return missing


def _preview_rows(columns: list[str], rows: list[list[str]]) -> list[dict[str, str]]:
    preview: list[dict[str, str]] = []
    for row in rows[:5]:
        item = {}
        for idx, column in enumerate(columns):
            item[column] = row[idx] if idx < len(row) else ""
        preview.append(item)
    return preview


def _confidence(target: ChatFileImportDraftTargetType, score: int, mapping: dict[str, str]) -> float:
    if target == "unknown":
        return 0.0
    required = REQUIRED_FIELDS.get(target, ())
    coverage = len([field for field in required if field in mapping]) / max(1, len(required))
    keyword_score = min(1.0, score / 6)
    mapped_score = min(1.0, len(mapping) / max(1, len(FIELD_KEYWORDS.get(target, {}))))
    return round(max(0.25, min(0.96, keyword_score * 0.45 + coverage * 0.4 + mapped_score * 0.15)), 2)


def create_import_draft(
    file_id: str,
    request: ChatFileImportDraftRequest,
    *,
    current_user: CurrentUserContext,
) -> ChatFileImportDraftResponse:
    chat_file = chat_file_service.get_chat_file(file_id, current_user=current_user)
    if not chat_file:
        raise HTTPException(status_code=404, detail="chat file not found")
    if chat_file.extension.lower() not in TABLE_EXTENSIONS or not chat_file.table_preview:
        raise HTTPException(status_code=400, detail="only csv/xlsx table chat files can create import drafts")

    columns = chat_file.table_preview.columns
    file_text = f"{chat_file.filename} {chat_file.summary}"
    target, score = _detect_target(columns, file_text, request.target_type)
    mapping = _map_fields(columns, target)
    missing = _missing_required(target, mapping, request)
    warnings = [
        "session_upload_only_not_source",
        "import_draft_only_not_business_record",
        "requires_user_confirmation_before_write",
    ]
    if target == "unknown":
        warnings.append("target_type_unrecognized")
    if missing:
        warnings.append("missing_required_fields_need_review")

    response = ChatFileImportDraftResponse(
        draft_id=f"import_draft_{uuid.uuid4().hex}",
        file_id=file_id,
        target_type=target,
        confidence=_confidence(target, score, mapping),
        status="needs_review",
        detected_columns=columns,
        field_mapping=mapping,
        preview_rows=_preview_rows(columns, chat_file.table_preview.rows),
        missing_required_fields=missing,
        warnings=warnings,
        can_write_business_record=False,
        requires_user_confirmation=True,
        source_boundary="session_upload_only",
    )
    index = _read_drafts()
    record = response.model_dump()
    record["org_id"] = current_user.org_id
    record["user_id"] = current_user.user_id
    index[response.draft_id] = record
    _write_drafts(index)
    return response


def get_import_draft(
    draft_id: str,
    *,
    current_user: CurrentUserContext,
) -> ChatFileImportDraftResponse | None:
    record = _read_drafts().get(draft_id)
    if not record:
        return None
    if record.get("org_id") != current_user.org_id or record.get("user_id") != current_user.user_id:
        return None
    try:
        return ChatFileImportDraftResponse(**record)
    except Exception:
        return None


def _unsupported_for_confirm(detail: str = "unsupported_for_confirm") -> None:
    raise HTTPException(status_code=400, detail={"error": "unsupported_for_confirm", "message": detail})


def _value(row: dict[str, str], mapping: dict[str, str], field: str) -> str:
    direct = row.get(field)
    if direct not in (None, ""):
        return str(direct).strip()
    column = mapping.get(field)
    if column:
        value = row.get(column)
        if value not in (None, ""):
            return str(value).strip()
    return ""


def _required_text(row: dict[str, str], mapping: dict[str, str], field: str) -> str:
    value = _value(row, mapping, field)
    if not value:
        raise ValueError(f"missing required field: {field}")
    return value


def _parse_date(value: str, field: str) -> date:
    text = value.strip().replace("/", "-").replace(".", "-")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"invalid {field}: {value}") from exc


def _parse_float(value: str) -> float | None:
    text = str(value or "").strip()
    if not text:
        return None
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        raise ValueError(f"invalid number: {value}")
    number = float(match.group(0))
    if number < 0:
        raise ValueError(f"number must be non-negative: {value}")
    return number


def _draft_rows(draft: ChatFileImportDraftResponse, request: ChatFileImportDraftConfirmRequest) -> list[dict[str, str]]:
    return request.rows if request.rows else draft.preview_rows


def _validate_confirm_context(request: ChatFileImportDraftConfirmRequest) -> None:
    if not request.confirm_write:
        raise HTTPException(status_code=400, detail="confirm_write must be true")
    missing = [
        field
        for field in ("farm_id", "field_id", "season_id")
        if not str(getattr(request, field) or "").strip()
    ]
    if missing:
        raise HTTPException(status_code=422, detail=f"missing required context fields: {', '.join(missing)}")


def _farm_operation_payload(
    draft: ChatFileImportDraftResponse,
    request: ChatFileImportDraftConfirmRequest,
    row: dict[str, str],
) -> FarmOperationRecordCreate:
    mapping = draft.field_mapping
    operation_type = _required_text(row, mapping, "operation_type")
    operation_date = _parse_date(_required_text(row, mapping, "date"), "date")
    description = _value(row, mapping, "description")
    note = _value(row, mapping, "note")
    title = description or f"{operation_date.isoformat()} {operation_type}"
    return FarmOperationRecordCreate(
        farm_id=request.farm_id,
        field_id=request.field_id,
        season_id=request.season_id,
        operation_type=operation_type,
        operation_date=operation_date,
        title=title[:200],
        description=description or note or None,
        operator_name=_value(row, mapping, "operator") or None,
        source_type="imported",
        confidence_level="unreviewed",
        review_status="pending",
        attachments_summary=f"由会话上传文件 {draft.file_id} 生成的导入草稿 {draft.draft_id}，经用户确认写入。",
    )


def _fertilizer_payload(
    draft: ChatFileImportDraftResponse,
    request: ChatFileImportDraftConfirmRequest,
    row: dict[str, str],
) -> FertilizerApplicationRecordCreate:
    mapping = draft.field_mapping
    application_date = _parse_date(_required_text(row, mapping, "date"), "date")
    fertilizer_name = _required_text(row, mapping, "fertilizer_type")
    amount = _parse_float(_required_text(row, mapping, "amount"))
    unit = _value(row, mapping, "unit")
    method = _value(row, mapping, "method")
    note = _value(row, mapping, "note")
    return FertilizerApplicationRecordCreate(
        farm_id=request.farm_id,
        field_id=request.field_id,
        season_id=request.season_id,
        application_date=application_date,
        fertilizer_stage="imported",
        title=f"{application_date.isoformat()} {fertilizer_name}导入记录",
        description=note or None,
        fertilizer_name=fertilizer_name,
        fertilizer_type=fertilizer_name,
        application_method=method or None,
        amount_value=amount,
        amount_unit=unit or None,
        operator_name=_value(row, mapping, "operator") or None,
        notes=f"由会话上传文件 {draft.file_id} 生成的导入草稿 {draft.draft_id}，经用户确认写入。",
        source_type="imported",
        confidence_level="unreviewed",
        review_status="draft",
    )


def confirm_import_draft(
    db: Session,
    current_user: CurrentUserContext,
    draft_id: str,
    request: ChatFileImportDraftConfirmRequest,
) -> ChatFileImportDraftConfirmResponse:
    _validate_confirm_context(request)
    draft = get_import_draft(draft_id, current_user=current_user)
    if not draft:
        raise HTTPException(status_code=404, detail="import draft not found")
    if draft.status == "confirmed_written":
        raise HTTPException(status_code=409, detail="import draft already confirmed_written")
    if draft.target_type == "unknown":
        raise HTTPException(status_code=400, detail={"error": "unknown_draft_cannot_confirm"})
    if draft.target_type in CONFIRM_UNSUPPORTED_TARGETS:
        _unsupported_for_confirm(f"{draft.target_type} is not supported for confirm in this MVP")
    if draft.target_type not in CONFIRM_SUPPORTED_TARGETS:
        _unsupported_for_confirm(f"{draft.target_type} is not supported for confirm")

    rows = _draft_rows(draft, request)
    if not rows:
        raise HTTPException(status_code=422, detail="no rows available for confirm")

    row_results: list[ChatFileImportDraftConfirmRowResult] = []
    created_ids: list[str] = []
    for idx, row in enumerate(rows):
        try:
            if draft.target_type == "farm_operation_record":
                created = farm_operation_service.create_record(
                    db,
                    _farm_operation_payload(draft, request, row),
                    current_user,
                )
                record_id = created.operation_id
            else:
                created = fertilizer_application_service.create_record(
                    db,
                    _fertilizer_payload(draft, request, row),
                    current_user,
                )
                record_id = created.fertilizer_record_id
            created_ids.append(record_id)
            row_results.append(
                ChatFileImportDraftConfirmRowResult(
                    row_index=idx,
                    status="created",
                    created_record_id=record_id,
                )
            )
        except ValueError as exc:
            row_results.append(
                ChatFileImportDraftConfirmRowResult(row_index=idx, status="failed", error=str(exc))
            )
        except HTTPException:
            raise
        except Exception as exc:
            row_results.append(
                ChatFileImportDraftConfirmRowResult(
                    row_index=idx,
                    status="failed",
                    error=f"{type(exc).__name__}: {exc}",
                )
            )

    failed_count = len([item for item in row_results if item.status == "failed"])
    response = ChatFileImportDraftConfirmResponse(
        draft_id=draft_id,
        target_type=draft.target_type,
        status="confirmed_written",
        created_count=len(created_ids),
        skipped_count=0,
        failed_count=failed_count,
        created_record_ids=created_ids,
        row_results=row_results,
        warnings=[
            "session_upload_only_not_source",
            "confirmed_by_user_before_business_record_write",
            "uploaded_file_not_formal_source_or_prescription",
        ],
        source_boundary="session_upload_only",
    )
    if created_ids:
        _update_draft_record(
            draft_id,
            {
                "status": "confirmed_written",
                "confirmed_record_ids": created_ids,
                "confirm_result": response.model_dump(),
            },
        )
    return response
