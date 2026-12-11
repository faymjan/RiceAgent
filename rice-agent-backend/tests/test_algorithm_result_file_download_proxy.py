from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import (
    Farm,
    Field,
    Organization,
    User,
    UserFarmAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import algorithm_registry_service, algorithm_results_service


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


@pytest.fixture()
def result_file_proxy_db(tmp_path: Path, monkeypatch):
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(registry_dir / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(registry_dir / "result_files.json"))
    monkeypatch.setattr(settings, "algorithm_result_artifact_root", str(tmp_path / "outputs"))

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="user_assigned", org_id="org_a", username="user_assigned", role="user"),
                User(id="user_none", org_id="org_a", username="user_none", role="user"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O001",
                    name="Field Other",
                ),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                UserFarmAssignment(
                    assignment_id="ufa_result_file",
                    org_id="org_a",
                    user_id="user_assigned",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()

    assigned_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-assigned",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        created_by="admin_a",
    )
    other_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-other",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_other",
        field_id="field_other",
        created_by="admin_a",
    )
    cross_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-cross",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_b",
        farm_id="farm_b",
        field_id="field_b",
    )
    unfinished_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-running",
        status="running",
        pct=50,
        message="running",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
    )
    error_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-error",
        status="error",
        pct=100,
        message="error",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        error_message="failed",
    )
    no_result_task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-no-result",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
    )

    local_file = tmp_path / "outputs" / "assigned-result.zip"
    local_file.parent.mkdir(parents=True, exist_ok=True)
    local_file.write_bytes(b"assigned-result-zip")
    other_file = tmp_path / "outputs" / "other-result.zip"
    other_file.write_bytes(b"other-result-zip")
    cross_file = tmp_path / "outputs" / "cross-result.zip"
    cross_file.write_bytes(b"cross-result-zip")
    outside_file = tmp_path / "host-secret.txt"
    outside_file.write_bytes(b"must-not-download")
    now = "2026-05-29T00:00:00+00:00"

    algorithm_registry_store.save_results(
        {
            "updated_at": now,
            "results": {
                "result-assigned": {
                    "id": "result-assigned",
                    "task_id": assigned_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"summary": "ready"},
                    "metrics_json": {},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": now,
                    "updated_at": now,
                },
                "result-other": {
                    "id": "result-other",
                    "task_id": other_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {},
                    "metrics_json": {},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": now,
                    "updated_at": now,
                },
                "result-cross": {
                    "id": "result-cross",
                    "task_id": cross_task.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {},
                    "metrics_json": {},
                    "quality_json": {},
                    "warnings_json": [],
                    "risk_tags_json": [],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "created_at": now,
                    "updated_at": now,
                },
            },
        }
    )
    algorithm_registry_store.save_result_files(
        {
            "updated_at": now,
            "result_files": {
                "file-assigned": {
                    "id": "file-assigned",
                    "task_id": assigned_task.task_id,
                    "result_id": "result-assigned",
                    "file_type": "zip",
                    "file_name": "assigned-result.zip",
                    "storage_path": str(local_file),
                    "download_url": "http://127.0.0.1:18256/download/assigned-result.zip",
                    "file_size": len(b"assigned-result-zip"),
                    "checksum": "checksum-assigned",
                    "created_at": now,
                },
                "file-other": {
                    "id": "file-other",
                    "task_id": other_task.task_id,
                    "result_id": "result-other",
                    "file_type": "zip",
                    "file_name": "other-result.zip",
                    "storage_path": str(other_file),
                    "download_url": "http://127.0.0.1:18256/download/other-result.zip",
                    "file_size": len(b"other-result-zip"),
                    "checksum": "checksum-other",
                    "created_at": now,
                },
                "file-cross": {
                    "id": "file-cross",
                    "task_id": cross_task.task_id,
                    "result_id": "result-cross",
                    "file_type": "zip",
                    "file_name": "cross-result.zip",
                    "storage_path": str(cross_file),
                    "download_url": "http://127.0.0.1:18256/download/cross-result.zip",
                    "file_size": len(b"cross-result-zip"),
                    "checksum": "checksum-cross",
                    "created_at": now,
                },
                "file-absolute-outside-root": {
                    "id": "file-absolute-outside-root",
                    "task_id": assigned_task.task_id,
                    "result_id": "result-assigned",
                    "file_type": "text",
                    "file_name": "host-secret.txt",
                    "storage_path": str(outside_file),
                    "download_url": None,
                    "file_size": len(b"must-not-download"),
                    "checksum": "not-trusted",
                    "created_at": now,
                },
                "file-traversal-outside-root": {
                    "id": "file-traversal-outside-root",
                    "task_id": assigned_task.task_id,
                    "result_id": "result-assigned",
                    "file_type": "text",
                    "file_name": "host-secret.txt",
                    "storage_path": str(tmp_path / "outputs" / ".." / "host-secret.txt"),
                    "download_url": None,
                    "file_size": len(b"must-not-download"),
                    "checksum": "not-trusted",
                    "created_at": now,
                },
            },
        }
    )

    try:
        yield SimpleNamespace(
            assigned_task=assigned_task,
            other_task=other_task,
            cross_task=cross_task,
            unfinished_task=unfinished_task,
            error_task=error_task,
            no_result_task=no_result_task,
        )
    finally:
        reset_engine()


def test_assigned_user_can_list_result_files_without_sensitive_fields(result_file_proxy_db):
    response = TestClient(app).get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files",
        headers=_headers("user_assigned"),
    )
    assert response.status_code == 200, response.text
    text = response.text
    assert '"download_url"' not in text
    assert '"storage_path"' not in text
    assert "127.0.0.1" not in text
    assert "18256" not in text
    assert str(Path("assigned-result.zip")) in text
    data = response.json()
    assert data["files"][0]["file_id"] == "file-assigned"
    assert data["files"][0]["proxy_download_url"].endswith("/file-assigned/download")


def test_assigned_user_can_download_local_result_file(result_file_proxy_db):
    response = TestClient(app).get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files/file-assigned/download",
        headers=_headers("user_assigned"),
    )
    assert response.status_code == 200, response.text
    assert response.content == b"assigned-result-zip"
    assert "attachment" in response.headers["content-disposition"]


def test_unassigned_user_cannot_list_or_download_same_org_result_file(result_file_proxy_db):
    client = TestClient(app)
    list_response = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files",
        headers=_headers("user_none"),
    )
    assert list_response.status_code == 403

    download_response = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files/file-assigned/download",
        headers=_headers("user_none"),
    )
    assert download_response.status_code == 403


def test_cross_org_cannot_list_or_download_result_file(result_file_proxy_db):
    client = TestClient(app)
    list_response = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.cross_task.task_id}/result/files",
        headers=_headers("user_assigned", org_id="org_a"),
    )
    assert list_response.status_code == 403

    download_response = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.cross_task.task_id}/result/files/file-cross/download",
        headers=_headers("user_assigned", org_id="org_a"),
    )
    assert download_response.status_code == 403


def test_file_id_must_belong_to_task_result(result_file_proxy_db):
    response = TestClient(app).get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files/file-other/download",
        headers=_headers("user_assigned"),
    )
    assert response.status_code == 404


def test_unfinished_error_or_missing_result_cannot_download_file(result_file_proxy_db):
    client = TestClient(app)
    unfinished = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.unfinished_task.task_id}/result/files/file-assigned/download",
        headers=_headers("user_assigned"),
    )
    assert unfinished.status_code == 409

    error = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.error_task.task_id}/result/files/file-assigned/download",
        headers=_headers("user_assigned"),
    )
    assert error.status_code == 409

    missing = client.get(
        f"/api/algorithms/tasks/{result_file_proxy_db.no_result_task.task_id}/result/files/file-assigned/download",
        headers=_headers("user_assigned"),
    )
    assert missing.status_code == 404


@pytest.mark.parametrize(
    "file_id",
    ["file-absolute-outside-root", "file-traversal-outside-root"],
)
def test_local_result_file_outside_explicit_root_is_blocked(result_file_proxy_db, file_id):
    response = TestClient(app).get(
        f"/api/algorithms/tasks/{result_file_proxy_db.assigned_task.task_id}/result/files/{file_id}/download",
        headers=_headers("user_assigned"),
    )

    assert response.status_code == 403
    assert "host-secret" not in response.text
    assert b"must-not-download" not in response.content


def test_result_file_checksum_never_opens_path_outside_root(result_file_proxy_db, monkeypatch):
    monkeypatch.setattr(
        algorithm_results_service,
        "_checksum",
        lambda _path: pytest.fail("outside-root artifact reached checksum/open"),
    )
    records = algorithm_results_service._coerce_files(
        {
            "result_files": [
                {
                    "file_name": "host-secret.txt",
                    "storage_path": str(Path(settings.algorithm_result_artifact_root).parent / "host-secret.txt"),
                }
            ]
        },
        "task-test",
        "result-test",
        "2026-08-10T00:00:00+00:00",
    )

    assert len(records) == 1
    assert records[0].file_size is None
    assert records[0].checksum is None


def test_result_metadata_outside_artifact_root_is_not_read(result_file_proxy_db, monkeypatch):
    outside_metadata = Path(settings.algorithm_result_artifact_root).parent / "host-metadata.json"
    outside_metadata.write_text('{"status":"finished","secret":"must-not-read"}', encoding="utf-8")
    original_read_text = Path.read_text

    def guarded_read_text(path: Path, *args, **kwargs):
        if path.resolve(strict=False) == outside_metadata.resolve(strict=False):
            pytest.fail("outside-root metadata reached read_text")
        return original_read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", guarded_read_text)
    task = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-outside-metadata",
        status="finished",
        pct=100,
        message="finished",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        created_by="admin_a",
        raw_progress_json={"data": {"result_metadata_path": str(outside_metadata)}},
    )

    response = TestClient(app).get(
        f"/api/algorithms/tasks/{task.task_id}/result",
        headers=_headers("user_assigned"),
    )

    assert response.status_code == 200, response.text
    assert response.json()["status"] == "metadata_missing"
    assert "must-not-read" not in response.text
