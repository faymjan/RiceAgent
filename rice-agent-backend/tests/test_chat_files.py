from __future__ import annotations

import io
import json
import zipfile

from fastapi.testclient import TestClient
from openpyxl import Workbook

from app.core.config import settings
from app.main import app


client = TestClient(app)


def _use_chat_file_tmp(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "chat_file_storage_root", str(tmp_path / "chat_files"))
    monkeypatch.setattr(settings, "chat_file_max_size_mb", 30)


def _upload(filename: str, content: bytes, content_type: str = "text/plain"):
    return client.post(
        "/api/chat-files/upload",
        files={"file": (filename, content, content_type)},
    )


def _xlsx_bytes() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "soil"
    sheet.append(["field", "ph", "available_n"])
    sheet.append(["A1", 6.8, 120])
    stream = io.BytesIO()
    workbook.save(stream)
    return stream.getvalue()


def _docx_bytes(text: str) -> bytes:
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("[Content_Types].xml", "")
        archive.writestr(
            "word/document.xml",
            (
                '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                "<w:body><w:p><w:r><w:t>"
                + text
                + "</w:t></w:r></w:p></w:body></w:document>"
            ),
        )
    return stream.getvalue()


def test_upload_txt_and_get_does_not_expose_path(tmp_path, monkeypatch):
    _use_chat_file_tmp(tmp_path, monkeypatch)

    response = _upload("note.txt", "这是一份会话上传材料。\n不能作为正式处方。".encode("utf-8"))

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["file_id"].startswith("chat_file_")
    assert data["source_boundary"] == "session_upload_only"
    assert data["can_be_used_for_formal_prescription"] is False
    assert "会话上传材料" in data["text_preview"]
    assert "session_upload_only_not_source" in data["warnings"]
    assert "storage" not in json.dumps(data, ensure_ascii=False).lower()
    assert "path" not in json.dumps(data, ensure_ascii=False).lower()

    detail = client.get(f"/api/chat-files/{data['file_id']}")
    assert detail.status_code == 200, detail.text
    detail_payload = detail.json()
    assert detail_payload["file_id"] == data["file_id"]
    assert "storage_name" not in detail_payload
    assert "path" not in json.dumps(detail_payload, ensure_ascii=False).lower()


def test_upload_csv_xlsx_docx_and_pdf_image_boundaries(tmp_path, monkeypatch):
    _use_chat_file_tmp(tmp_path, monkeypatch)

    csv_resp = _upload("soil.csv", "field,ph\nA1,6.8\n".encode("utf-8"), "text/csv")
    assert csv_resp.status_code == 200, csv_resp.text
    csv_data = csv_resp.json()
    assert csv_data["table_preview"]["columns"] == ["field", "ph"]
    assert csv_data["table_preview"]["rows"][0] == ["A1", "6.8"]

    xlsx_resp = _upload(
        "soil.xlsx",
        _xlsx_bytes(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    assert xlsx_resp.status_code == 200, xlsx_resp.text
    assert xlsx_resp.json()["table_preview"]["columns"] == ["field", "ph", "available_n"]

    docx_resp = _upload(
        "note.docx",
        _docx_bytes("docx 会话文本"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    assert docx_resp.status_code == 200, docx_resp.text
    assert "docx 会话文本" in docx_resp.json()["text_preview"]

    pdf_resp = _upload("report.pdf", b"%PDF-1.4 fake", "application/pdf")
    assert pdf_resp.status_code == 200, pdf_resp.text
    assert "pdf_text_parser_unavailable" in pdf_resp.json()["warnings"]

    image_resp = _upload("leaf.png", b"\x89PNG\r\n", "image/png")
    assert image_resp.status_code == 200, image_resp.text
    assert "image_recognition_not_performed" in image_resp.json()["warnings"]


def test_analyze_and_missing_file_id_do_not_500(tmp_path, monkeypatch):
    _use_chat_file_tmp(tmp_path, monkeypatch)
    uploaded = _upload("note.md", b"# title\ntext").json()

    analyze = client.post(f"/api/chat-files/{uploaded['file_id']}/analyze")
    assert analyze.status_code == 200, analyze.text
    assert analyze.json()["analysis_status"] == "available"

    missing_get = client.get("/api/chat-files/chat_file_missing")
    assert missing_get.status_code == 404
    missing_analyze = client.post("/api/chat-files/chat_file_missing/analyze")
    assert missing_analyze.status_code == 404


def test_chat_file_is_not_a_bearer_secret_across_users(tmp_path, monkeypatch):
    _use_chat_file_tmp(tmp_path, monkeypatch)
    uploaded = _upload("private-note.txt", b"private session data").json()
    foreign_headers = {"X-User-Id": "other_test_user"}

    detail = client.get(
        f"/api/chat-files/{uploaded['file_id']}",
        headers=foreign_headers,
    )
    analyze = client.post(
        f"/api/chat-files/{uploaded['file_id']}/analyze",
        headers=foreign_headers,
    )

    assert detail.status_code == 404
    assert analyze.status_code == 404


def test_upload_rejects_unsupported_type_and_large_file(tmp_path, monkeypatch):
    _use_chat_file_tmp(tmp_path, monkeypatch)

    unsupported = _upload("bad.exe", b"hello", "application/octet-stream")
    assert unsupported.status_code == 400

    monkeypatch.setattr(settings, "chat_file_max_size_mb", 0)
    too_large = _upload("big.txt", b"x", "text/plain")
    assert too_large.status_code == 413
