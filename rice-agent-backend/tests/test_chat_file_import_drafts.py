from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


client = TestClient(app)


def _use_tmp_chat_files(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "chat_file_storage_root", str(tmp_path / "chat_files"))
    monkeypatch.setattr(settings, "chat_file_max_size_mb", 30)


def _upload_csv(filename: str, text: str, *, headers: dict[str, str] | None = None):
    return client.post(
        "/api/chat-files/upload",
        files={"file": (filename, text.encode("utf-8"), "text/csv")},
        headers=headers,
    )


def _create_draft(
    file_id: str,
    target_type: str = "auto",
    *,
    headers: dict[str, str] | None = None,
):
    return client.post(
        f"/api/chat-files/{file_id}/import-draft",
        json={"target_type": target_type, "farm_id": None, "field_id": None, "season_id": None},
        headers=headers,
    )


def _headers(user_id: str = "base_a", role: str = "farm_admin", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def import_confirm_db(tmp_path: Path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                User(id="base_a", org_id="org_a", username="base_a", role="farm_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 水稻季",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_base_a",
                    org_id="org_a",
                    user_id="base_a",
                    farm_id="farm_a",
                    role_on_farm="manager",
                ),
            ]
        )
        db.commit()
    try:
        yield
    finally:
        reset_engine()


def _assert_draft_boundary(data: dict):
    payload = json.dumps(data, ensure_ascii=False).lower()
    assert data["can_write_business_record"] is False
    assert data["requires_user_confirmation"] is True
    assert data["source_boundary"] == "session_upload_only"
    assert "path" not in payload
    assert "storage" not in payload
    assert "source_id" not in payload


def _assert_confirm_boundary(data: dict):
    payload = json.dumps(data, ensure_ascii=False).lower()
    assert data["source_boundary"] == "session_upload_only"
    assert "path" not in payload
    assert "storage" not in payload
    assert "source_id" not in payload


def _confirm(draft_id: str, **overrides):
    payload = {
        "farm_id": "farm_a",
        "field_id": "field_a",
        "season_id": "season_a",
        "confirm_write": True,
    }
    payload.update(overrides)
    return client.post(
        f"/api/chat-file-import-drafts/{draft_id}/confirm",
        json=payload,
        headers=_headers(),
    )


def test_fertilizer_csv_generates_fertilizer_record_draft(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("施肥记录.csv", "日期,田块,肥料类型,用量,单位\n2026-06-01,A1,尿素,15,kg/亩\n").json()

    response = _create_draft(uploaded["file_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["draft_id"].startswith("import_draft_")
    assert data["target_type"] == "fertilizer_record"
    assert data["status"] == "needs_review"
    assert data["field_mapping"]["fertilizer_type"] == "肥料类型"
    assert data["preview_rows"][0]["田块"] == "A1"
    _assert_draft_boundary(data)

    detail = client.get(f"/api/chat-file-import-drafts/{data['draft_id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["draft_id"] == data["draft_id"]


def test_farm_operation_csv_generates_farm_operation_record_draft(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("农事作业.csv", "日期,田块,作业类型,描述,操作人\n2026-06-02,A1,灌溉,浅水灌溉,张三\n").json()

    response = _create_draft(uploaded["file_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["target_type"] == "farm_operation_record"
    assert data["field_mapping"]["operation_type"] == "作业类型"
    _assert_draft_boundary(data)


def test_soil_csv_generates_soil_sample_record_draft(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("土壤检测.csv", "采样日期,田块,pH,有机质,速效氮,速效磷,速效钾\n2026-06-03,A1,6.8,32,120,18,90\n").json()

    response = _create_draft(uploaded["file_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["target_type"] == "soil_sample_record"
    assert data["field_mapping"]["ph"] == "pH"
    assert "available_n" in data["field_mapping"]
    _assert_draft_boundary(data)


def test_yield_csv_generates_yield_record_draft(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("测产记录.csv", "收获日期,田块,亩产,单位,含水率\n2026-10-01,A1,680,kg/亩,14%\n").json()

    response = _create_draft(uploaded["file_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["target_type"] == "yield_record"
    assert data["field_mapping"]["yield_value"] == "亩产"
    _assert_draft_boundary(data)


def test_unknown_table_returns_unknown_needs_review(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("random.csv", "姓名,电话,地址\n张三,123,江苏\n").json()

    response = _create_draft(uploaded["file_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["target_type"] == "unknown"
    assert data["status"] == "needs_review"
    assert "target_type_unrecognized" in data["warnings"]
    _assert_draft_boundary(data)


def test_non_table_file_cannot_create_import_draft(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    upload = client.post(
        "/api/chat-files/upload",
        files={"file": ("note.txt", "这不是表格".encode("utf-8"), "text/plain")},
    )
    assert upload.status_code == 200, upload.text

    response = _create_draft(upload.json()["file_id"])

    assert response.status_code == 400
    assert "only csv/xlsx table chat files" in response.json()["detail"]


def test_import_draft_is_not_visible_or_confirmable_by_another_user(tmp_path, monkeypatch):
    _use_tmp_chat_files(tmp_path, monkeypatch)
    uploaded = _upload_csv("private.csv", "日期,田块,作业类型\n2026-06-02,A1,灌溉\n").json()
    draft = _create_draft(uploaded["file_id"], target_type="farm_operation_record").json()
    foreign_headers = {"X-User-Id": "other_test_user"}

    detail = client.get(
        f"/api/chat-file-import-drafts/{draft['draft_id']}",
        headers=foreign_headers,
    )
    confirm = client.post(
        f"/api/chat-file-import-drafts/{draft['draft_id']}/confirm",
        json={
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
            "confirm_write": True,
        },
        headers=foreign_headers,
    )

    assert detail.status_code == 404
    assert confirm.status_code == 404


def test_confirm_farm_operation_draft_writes_official_record(import_confirm_db):
    uploaded = _upload_csv("农事作业.csv", "日期,田块,作业类型,描述,操作人\n2026-06-02,A1,灌溉,浅水灌溉,张三\n", headers=_headers()).json()
    draft = _create_draft(uploaded["file_id"], target_type="farm_operation_record", headers=_headers()).json()

    response = _confirm(draft["draft_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["status"] == "confirmed_written"
    assert data["created_count"] == 1
    assert data["failed_count"] == 0
    assert data["created_record_ids"][0].startswith("oprec_")
    assert data["row_results"][0]["status"] == "created"
    _assert_confirm_boundary(data)

    detail = client.get(f"/api/farm-operations/{data['created_record_ids'][0]}", headers=_headers())
    assert detail.status_code == 200, detail.text
    assert detail.json()["operation_type"] == "灌溉"
    assert detail.json()["source_type"] == "imported"


def test_confirm_fertilizer_draft_writes_official_record(import_confirm_db):
    uploaded = _upload_csv("施肥记录.csv", "日期,田块,肥料类型,用量,单位\n2026-06-01,A1,尿素,15,kg/亩\n", headers=_headers()).json()
    draft = _create_draft(uploaded["file_id"], target_type="fertilizer_record", headers=_headers()).json()

    response = _confirm(draft["draft_id"])

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["created_count"] == 1
    assert data["created_record_ids"][0].startswith("fertrec_")
    assert data["row_results"][0]["status"] == "created"
    _assert_confirm_boundary(data)

    detail = client.get(f"/api/fertilizer-records/{data['created_record_ids'][0]}", headers=_headers())
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["fertilizer_name"] == "尿素"
    assert body["amount_value"] == 15
    assert body["source_type"] == "imported"


def test_confirm_write_false_and_missing_draft_are_rejected(import_confirm_db):
    false_response = client.post(
        "/api/chat-file-import-drafts/import_draft_missing/confirm",
        json={"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a", "confirm_write": False},
        headers=_headers(),
    )
    missing_response = _confirm("import_draft_missing")

    assert false_response.status_code == 400
    assert missing_response.status_code == 404


def test_unknown_draft_cannot_confirm(import_confirm_db):
    uploaded = _upload_csv("random.csv", "姓名,电话,地址\n张三,123,江苏\n", headers=_headers()).json()
    draft = _create_draft(uploaded["file_id"], headers=_headers()).json()

    response = _confirm(draft["draft_id"])

    assert response.status_code == 400
    assert response.json()["detail"]["error"] == "unknown_draft_cannot_confirm"


def test_soil_and_yield_drafts_are_unsupported_for_confirm(import_confirm_db):
    soil = _upload_csv("土壤检测.csv", "采样日期,田块,pH\n2026-06-03,A1,6.8\n", headers=_headers()).json()
    soil_draft = _create_draft(soil["file_id"], target_type="soil_sample_record", headers=_headers()).json()
    yield_file = _upload_csv("测产记录.csv", "收获日期,田块,亩产\n2026-10-01,A1,680\n", headers=_headers()).json()
    yield_draft = _create_draft(yield_file["file_id"], target_type="yield_record", headers=_headers()).json()

    soil_response = _confirm(soil_draft["draft_id"])
    yield_response = _confirm(yield_draft["draft_id"])

    assert soil_response.status_code == 400
    assert soil_response.json()["detail"]["error"] == "unsupported_for_confirm"
    assert yield_response.status_code == 400
    assert yield_response.json()["detail"]["error"] == "unsupported_for_confirm"


def test_confirm_requires_context_and_prevents_duplicate_write(import_confirm_db):
    uploaded = _upload_csv("农事作业.csv", "日期,田块,作业类型\n2026-06-02,A1,灌溉\n", headers=_headers()).json()
    draft = _create_draft(uploaded["file_id"], target_type="farm_operation_record", headers=_headers()).json()

    missing_context = client.post(
        f"/api/chat-file-import-drafts/{draft['draft_id']}/confirm",
        json={"farm_id": "farm_a", "field_id": "field_a", "confirm_write": True},
        headers=_headers(),
    )
    first = _confirm(draft["draft_id"])
    second = _confirm(draft["draft_id"])

    assert missing_context.status_code == 422
    assert first.status_code == 200, first.text
    assert second.status_code == 409


def test_confirm_row_results_include_failures_without_paths(import_confirm_db):
    uploaded = _upload_csv("施肥记录.csv", "日期,田块,肥料类型,用量,单位\n2026-06-01,A1,尿素,15,kg/亩\n", headers=_headers()).json()
    draft = _create_draft(uploaded["file_id"], target_type="fertilizer_record", headers=_headers()).json()

    response = _confirm(
        draft["draft_id"],
        rows=[
            {"日期": "2026-06-01", "田块": "A1", "肥料类型": "尿素", "用量": "15", "单位": "kg/亩"},
            {"日期": "", "田块": "A1", "肥料类型": "尿素", "用量": "bad", "单位": "kg/亩"},
        ],
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["created_count"] == 1
    assert data["failed_count"] == 1
    assert data["row_results"][1]["status"] == "failed"
    _assert_confirm_boundary(data)
