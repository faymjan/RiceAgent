from __future__ import annotations

import csv
import json
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

from fastapi import HTTPException, UploadFile

from app.core.config import settings
from app.schemas.chat_files import (
    SOURCE_BOUNDARY,
    ChatFileAnalyzeResponse,
    ChatFileContext,
    ChatFilePublic,
    ChatFileTablePreview,
    public_to_context_item,
)
from app.services.auth_context_service import CurrentUserContext


SUPPORTED_EXTENSIONS = {".txt", ".md", ".csv", ".xlsx", ".docx", ".pdf", ".jpg", ".jpeg", ".png"}
TEXT_EXTENSIONS = {".txt", ".md"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}
PREVIEW_TEXT_LIMIT = 4000
SUMMARY_TEXT_LIMIT = 280
TABLE_PREVIEW_ROWS = 12


def _storage_root() -> Path:
    root = Path(settings.chat_file_storage_root)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root
    root.mkdir(parents=True, exist_ok=True)
    return root


def _index_path() -> Path:
    return _storage_root() / "index.json"


def _files_root() -> Path:
    root = _storage_root() / "files"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _safe_filename(filename: str | None) -> str:
    value = Path(filename or "upload").name.strip()
    return value or "upload"


def _extension(filename: str) -> str:
    return Path(filename).suffix.lower()


def _read_index() -> dict[str, dict[str, Any]]:
    path = _index_path()
    if not path.exists():
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            payload = json.load(f)
    except Exception:
        return {}
    return payload if isinstance(payload, dict) else {}


def _write_index(index: dict[str, dict[str, Any]]) -> None:
    path = _index_path()
    tmp_path = path.with_suffix(".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=2)
        f.write("\n")
    tmp_path.replace(path)


def _decode_text(data: bytes, warnings: list[str]) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    warnings.append("text_decode_fallback_replacement")
    return data.decode("utf-8", errors="replace")


def _preview_text(text: str) -> str:
    cleaned = "\n".join(line.rstrip() for line in text.replace("\x00", "").splitlines())
    return cleaned.strip()[:PREVIEW_TEXT_LIMIT]


def _summary_from_text(text: str, *, prefix: str = "文件文本预览") -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return f"{prefix}为空或暂不可解析。"
    return f"{prefix}：{cleaned[:SUMMARY_TEXT_LIMIT]}"


def _table_preview_from_rows(rows: list[list[Any]]) -> ChatFileTablePreview | None:
    if not rows:
        return None
    normalized = [
        ["" if cell is None else str(cell) for cell in row]
        for row in rows
    ]
    columns = normalized[0]
    body = normalized[1:TABLE_PREVIEW_ROWS + 1]
    return ChatFileTablePreview(columns=columns, rows=body, row_count=max(0, len(normalized) - 1))


def _parse_csv(data: bytes, warnings: list[str]) -> tuple[str, ChatFileTablePreview | None, str]:
    text = _decode_text(data, warnings)
    sample = text[:2048]
    try:
        dialect = csv.Sniffer().sniff(sample) if sample.strip() else csv.excel
    except csv.Error:
        dialect = csv.excel
        warnings.append("csv_dialect_fallback")
    rows = list(csv.reader(text.splitlines(), dialect=dialect))[:TABLE_PREVIEW_ROWS + 1]
    table = _table_preview_from_rows(rows)
    preview = _preview_text(text)
    summary = f"CSV 表格预览：{len(rows)} 行已读取，正式分析前需人工确认列含义和数据质量。"
    return preview, table, summary


def _parse_xlsx(path: Path, warnings: list[str]) -> tuple[str, ChatFileTablePreview | None, str]:
    try:
        from openpyxl import load_workbook
    except Exception:
        warnings.append("xlsx_parser_unavailable")
        return "", None, "xlsx 文件已上传，但当前环境缺少稳定表格解析依赖。"

    try:
        workbook = load_workbook(path, read_only=True, data_only=True)
        sheet = workbook[workbook.sheetnames[0]]
        rows: list[list[Any]] = []
        for row in sheet.iter_rows(max_row=TABLE_PREVIEW_ROWS + 1, values_only=True):
            rows.append(list(row))
        table = _table_preview_from_rows(rows)
        preview_lines = [", ".join("" if cell is None else str(cell) for cell in row) for row in rows]
        summary = f"xlsx 表格预览：工作表 {sheet.title}，已读取前 {len(rows)} 行。"
        workbook.close()
        return _preview_text("\n".join(preview_lines)), table, summary
    except Exception as exc:
        warnings.append(f"xlsx_parse_failed:{type(exc).__name__}")
        return "", None, "xlsx 文件已上传，但解析失败；请检查文件格式。"


def _parse_docx(path: Path, warnings: list[str]) -> tuple[str, None, str]:
    try:
        with zipfile.ZipFile(path) as archive:
            xml_bytes = archive.read("word/document.xml")
        root = ElementTree.fromstring(xml_bytes)
        namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs: list[str] = []
        for paragraph in root.iter(f"{namespace}p"):
            parts = [
                node.text or ""
                for node in paragraph.iter(f"{namespace}t")
                if node.text
            ]
            if parts:
                paragraphs.append("".join(parts))
        text = "\n".join(paragraphs)
        preview = _preview_text(text)
        return preview, None, _summary_from_text(preview, prefix="docx 文本预览")
    except Exception as exc:
        warnings.append(f"docx_parse_failed:{type(exc).__name__}")
        return "", None, "docx 文件已上传，但基础文本解析失败。"


def _parse_file(path: Path, *, data: bytes, extension: str) -> tuple[str, ChatFileTablePreview | None, str, list[str]]:
    warnings: list[str] = [
        "session_upload_only_not_source",
        "not_for_formal_prescription",
    ]
    if extension in TEXT_EXTENSIONS:
        text = _preview_text(_decode_text(data, warnings))
        return text, None, _summary_from_text(text), warnings
    if extension == ".csv":
        text, table, summary = _parse_csv(data, warnings)
        return text, table, summary, warnings
    if extension == ".xlsx":
        text, table, summary = _parse_xlsx(path, warnings)
        return text, table, summary, warnings
    if extension == ".docx":
        text, table, summary = _parse_docx(path, warnings)
        return text, table, summary, warnings
    if extension == ".pdf":
        warnings.append("pdf_text_parser_unavailable")
        return "", None, "PDF 已上传；当前 MVP 不做 PDF 正文解析，仅保留文件元信息。", warnings
    if extension in IMAGE_EXTENSIONS:
        warnings.append("image_recognition_not_performed")
        return "", None, "图片已上传；当前 MVP 只记录元信息，不识别病虫害、长势或处方结论。", warnings
    warnings.append("unsupported_extension")
    return "", None, "文件已上传，但当前类型暂不支持解析。", warnings


def _public_from_record(record: dict[str, Any]) -> ChatFilePublic:
    public_payload = {key: value for key, value in record.items() if key != "storage_name"}
    return ChatFilePublic(**public_payload)


async def create_chat_file(upload: UploadFile, *, current_user: CurrentUserContext) -> ChatFilePublic:
    filename = _safe_filename(upload.filename)
    extension = _extension(filename)
    if extension not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail={
                "error": "unsupported_chat_file_type",
                "allowed_extensions": sorted(SUPPORTED_EXTENSIONS),
            },
        )

    data = await upload.read()
    max_size = settings.chat_file_max_size_mb * 1024 * 1024
    if len(data) > max_size:
        raise HTTPException(
            status_code=413,
            detail={
                "error": "chat_file_too_large",
                "max_size_bytes": max_size,
            },
        )

    file_id = f"chat_file_{uuid.uuid4().hex}"
    storage_name = f"{file_id}{extension}"
    path = _files_root() / storage_name
    path.write_bytes(data)

    text_preview, table_preview, summary, warnings = _parse_file(path, data=data, extension=extension)
    record = {
        "file_id": file_id,
        "filename": filename,
        "content_type": upload.content_type,
        "extension": extension.lstrip("."),
        "size_bytes": len(data),
        "uploaded_at": _utc_now(),
        "source_boundary": SOURCE_BOUNDARY,
        "can_be_used_for_formal_prescription": False,
        "text_preview": text_preview,
        "table_preview": table_preview.model_dump() if table_preview else None,
        "summary": summary,
        "warnings": warnings,
        "storage_name": storage_name,
        "org_id": current_user.org_id,
        "user_id": current_user.user_id,
    }
    index = _read_index()
    index[file_id] = record
    _write_index(index)
    return _public_from_record(record)


def get_chat_file(file_id: str, *, current_user: CurrentUserContext) -> ChatFilePublic | None:
    record = _read_index().get(file_id)
    if not record:
        return None
    if record.get("org_id") != current_user.org_id or record.get("user_id") != current_user.user_id:
        return None
    try:
        return _public_from_record(record)
    except Exception:
        return None


def analyze_chat_file(
    file_id: str,
    *,
    current_user: CurrentUserContext,
) -> ChatFileAnalyzeResponse | None:
    record = get_chat_file(file_id, current_user=current_user)
    if not record:
        return None
    return ChatFileAnalyzeResponse(**record.model_dump(), analysis_status="available")


def build_chat_file_context(
    file_ids: list[str] | None,
    *,
    current_user: CurrentUserContext,
) -> ChatFileContext:
    clean_ids = []
    for value in file_ids or []:
        text = str(value).strip()
        if text and text not in clean_ids:
            clean_ids.append(text)

    files = []
    missing = []
    warnings = []
    for file_id in clean_ids:
        record = get_chat_file(file_id, current_user=current_user)
        if not record:
            missing.append(file_id)
            warnings.append(f"chat_file_not_found:{file_id}")
            continue
        files.append(public_to_context_item(record))
        warnings.extend(record.warnings)

    return ChatFileContext(
        files=files,
        missing_file_ids=missing,
        warnings=sorted(set(warnings)),
    )


def build_prompt_context(context: ChatFileContext) -> str:
    if not context.files and not context.missing_file_ids:
        return ""
    lines = [
        "\n\n【会话上传文件上下文】",
        "- source_boundary=session_upload_only：这些文件只用于本次会话分析，不生成 source_id，不进入 Source 登记系统，不进入正式知识库，不写业务记录，也不能作为正式处方依据。",
        "- can_be_used_for_formal_prescription=false：如涉及施肥、处方、算法结果或执行记录，必须继续使用可信 result_id、业务记录和人工复核。",
    ]
    for item in context.files:
        lines.append(
            f"- 文件：file_id={item.file_id}；filename={item.filename}；type={item.extension}；summary={item.summary}"
        )
        if item.text_preview:
            lines.append("  text_preview：" + item.text_preview[:1200])
        if item.table_preview:
            lines.append(
                "  table_preview：columns="
                + json.dumps(item.table_preview.columns, ensure_ascii=False)
                + "；rows="
                + json.dumps(item.table_preview.rows[:5], ensure_ascii=False)
            )
        if item.warnings:
            lines.append("  warnings：" + "、".join(item.warnings[:8]))
    if context.missing_file_ids:
        lines.append("- 缺失 file_id：" + "、".join(context.missing_file_ids))
    return "\n".join(lines)
