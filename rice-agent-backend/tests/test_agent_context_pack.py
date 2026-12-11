from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_registry_store
from app.core.config import settings
from app.db.models import (
    Farm,
    Field,
    GrowingSeason,
    Organization,
    SoilSamplePoint,
    User,
    UserFarmAssignment,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import algorithm_registry_service


def _headers(user_id: str, role: str = "user", org_id: str = "org_a") -> dict[str, str]:
    return {"X-Org-Id": org_id, "X-User-Id": user_id, "X-Role": role}


def _text(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


@pytest.fixture()
def context_pack_fixture(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(
        settings,
        "algorithm_registry_services_path",
        str(tmp_path / "algorithm_registry" / "services.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_tasks_path",
        str(tmp_path / "algorithm_registry" / "tasks.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_results_path",
        str(tmp_path / "algorithm_registry" / "results.json"),
    )
    monkeypatch.setattr(
        settings,
        "algorithm_registry_result_files_path",
        str(tmp_path / "algorithm_registry" / "result_files.json"),
    )
    monkeypatch.setattr(settings, "imagery_storage_root", str(tmp_path / "imagery"))
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A Context Pack"),
                Organization(id="org_b", name="Org B Context Pack"),
                User(id="user_farm", org_id="org_a", username="ctx_user_farm", role="user"),
                User(id="user_none", org_id="org_a", username="ctx_user_none", role="user"),
                User(id="admin_a", org_id="org_a", username="ctx_admin_a", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A", province="江苏", city="上海"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(
                    id="field_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_code="A-CTX",
                    name="Field A",
                    area_mu=12.5,
                ),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O-CTX",
                    name="Field Other",
                ),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 Context Rice",
                    crop="rice",
                ),
                SoilSamplePoint(
                    id="soil_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    season_id="season_a",
                    sample_code="ctx-S001",
                    lon=121.0,
                    lat=31.0,
                    ph=6.4,
                    organic_matter_g_kg=28.0,
                    alkali_hydrolyzable_n_mg_kg=105.0,
                    available_p_mg_kg=18.0,
                    available_k_mg_kg=92.0,
                ),
                UserFarmAssignment(
                    assignment_id="ufa_ctx_user_farm_a",
                    org_id="org_a",
                    user_id="user_farm",
                    farm_id="farm_a",
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()

    now = "2026-05-31T00:00:00+00:00"
    raw_file = tmp_path / "imagery" / "farm_a" / "field_a" / "season_a" / "img_ctx_rgb" / "raw" / "rgb.tif"
    raw_file.parent.mkdir(parents=True, exist_ok=True)
    raw_file.write_bytes(b"context-pack-rgb")
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(
            {
                "farms": {
                    "farm_a": {
                        "farm_id": "farm_a",
                        "org_id": "org_a",
                        "farm_name": "Farm A",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "fields": {
                    "field_a": {
                        "field_id": "field_a",
                        "org_id": "org_a",
                        "farm_id": "farm_a",
                        "field_name": "Field A",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "seasons": {
                    "season_a": {
                        "season_id": "season_a",
                        "org_id": "org_a",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_name": "2026 Context Rice",
                        "year": 2026,
                        "crop": "rice",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
                "assets": {
                    "img_ctx_rgb": {
                        "asset_id": "img_ctx_rgb",
                        "org_id": "org_a",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_id": "season_a",
                        "asset_name": "Context RGB",
                        "crop": "rice",
                        "capture_date": "2026-05-30",
                        "sensor_type": "rgb_uav",
                        "file_type": "geotiff",
                        "file_size": len(b"context-pack-rgb"),
                        "file_hash": "hash-context-rgb",
                        "storage_backend": "local",
                        "storage_path": str(raw_file),
                        "boundary_path": "C:/private/boundary.zip",
                        "quality_status": "ok",
                        "analysis_status": "analyzed",
                        "algorithm_task_id": "alg_task_existing",
                        "result_id": "alg_result_ctx",
                        "has_algorithm_task": True,
                        "has_result": True,
                        "created_at": now,
                        "updated_at": now,
                    },
                    "img_ctx_foreign": {
                        "asset_id": "img_ctx_foreign",
                        "org_id": "org_b",
                        "farm_id": "farm_a",
                        "field_id": "field_a",
                        "season_id": "season_a",
                        "asset_name": "Foreign Context Asset",
                        "crop": "rice",
                        "capture_date": "2026-05-31",
                        "sensor_type": "rgb_uav",
                        "file_type": "geotiff",
                        "file_size": 1,
                        "file_hash": "foreign-hash",
                        "storage_backend": "local",
                        "storage_path": str(raw_file),
                        "quality_status": "ok",
                        "analysis_status": "not_analyzed",
                        "created_at": now,
                        "updated_at": now,
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    finished = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-finished",
        status="success",
        pct=100,
        message="success",
        source_module="context_pack_test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        asset_id="img_ctx_rgb",
        created_by="admin_a",
    )
    running = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-running",
        status="running",
        pct=40,
        message="running",
        source_module="context_pack_test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="admin_a",
    )
    failed = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-failed",
        status="error",
        pct=100,
        message="CALCULATION_FAILED",
        source_module="context_pack_test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="admin_a",
        error_message="CALCULATION_FAILED",
    )
    missing_result = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-missing",
        status="finished",
        pct=100,
        message="finished without metadata",
        source_module="context_pack_test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="admin_a",
    )
    other = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-other",
        status="finished",
        pct=100,
        message="other",
        source_module="context_pack_test",
        org_id="org_a",
        farm_id="farm_other",
        field_id="field_other",
        created_by="admin_a",
    )

    result_file = tmp_path / "results" / "ctx.txt"
    result_file.parent.mkdir(parents=True, exist_ok=True)
    result_file.write_text("safe proxy content", encoding="utf-8")
    algorithm_registry_store.save_results(
        {
            "updated_at": now,
            "results": {
                "alg_result_ctx": {
                    "id": "alg_result_ctx",
                    "task_id": finished.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"diagnosis": "safe context result"},
                    "metrics_json": {"ndvi_mean": 0.64},
                    "quality_json": {},
                    "warnings_json": ["remote sensing needs field validation"],
                    "risk_tags_json": ["remote_sensing_not_direct_prescription"],
                    "numeric_result_allowed": False,
                    "metadata_path": None,
                    "raw_metadata_json": {},
                    "runtime_source_identity": {
                        "algorithm_repository_head": "a77ad66c1cd6f4444b5e83a77aa73fff552a5741"
                    },
                    "created_at": now,
                    "updated_at": now,
                },
                "alg_result_other": {
                    "id": "alg_result_other",
                    "task_id": other.task_id,
                    "algorithm_id": "rgb-fertilizer",
                    "algorithm_version": "test",
                    "status": "finished",
                    "result_summary_json": {"diagnosis": "should not leak"},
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
                "alg_file_ctx": {
                    "id": "alg_file_ctx",
                    "task_id": finished.task_id,
                    "result_id": "alg_result_ctx",
                    "file_type": "summary",
                    "file_name": "ctx.txt",
                    "storage_path": str(result_file),
                    "download_url": "http://127.0.0.1:18256/private/ctx.txt",
                    "file_size": result_file.stat().st_size,
                    "checksum": "checksum-ctx",
                    "created_at": now,
                }
            },
        }
    )

    try:
        yield SimpleNamespace(
            finished=finished,
            running=running,
            failed=failed,
            missing_result=missing_result,
            other=other,
        )
    finally:
        reset_engine()


def test_context_pack_general_scope_is_safe(context_pack_fixture):
    response = TestClient(app).get("/api/agent/context-pack", headers=_headers("user_none"))

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope"]["scope_level"] == "general"
    assert data["agent_guardrails"]["can_generate_prescription"] is False
    assert "no_numeric_fertilizer_prescription_without_result_id" in data["agent_guardrails"]["blocked_actions"]


def test_context_pack_field_scope_returns_safe_summaries(context_pack_fixture):
    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a"},
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["scope"]["scope_level"] == "season"
    assert data["farm"]["farm_id"] == "farm_a"
    assert data["field"]["field_id"] == "field_a"
    assert data["soil"]["sample_count"] == 1
    assert data["soil"]["trend_ready"] is False
    assert data["imagery"]["latest_assets"][0]["asset_id"] == "img_ctx_rgb"
    assert data["imagery"]["asset_count"] == 1
    assert data["algorithm_results"]["latest_tasks"]
    assert any(
        task["status"] == "success" and task["result_id"] == "alg_result_ctx"
        for task in data["algorithm_results"]["latest_tasks"]
    )
    assert data["algorithm_results"]["latest_results"][0]["result_id"] == "alg_result_ctx"
    assert data["algorithm_results"]["numeric_result_allowed"] is False
    assert data["agent_guardrails"]["can_generate_prescription"] is False

    payload = _text(data)
    assert "storage_path" not in payload
    assert "boundary_path" not in payload
    assert "raw download_url" not in payload
    assert "raw_download_url" not in payload
    assert "127.0.0.1" not in payload
    assert "rice.vin" not in payload
    assert "img_ctx_foreign" not in payload
    assert "proxy_download_url" in payload


def test_context_pack_rejects_unassigned_scope(context_pack_fixture):
    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_a", "field_id": "field_a"},
        headers=_headers("user_none"),
    )

    assert response.status_code == 403
    assert "Farm A" not in response.text
    assert "Field A" not in response.text


def test_context_pack_rejects_field_farm_mismatch(context_pack_fixture):
    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_other", "field_id": "field_a"},
        headers=_headers("admin_a", "org_admin"),
    )

    assert response.status_code in {400, 403}


def test_context_pack_unfinished_and_failed_tasks_do_not_fabricate_result_id(context_pack_fixture):
    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_a", "field_id": "field_a", "include_soil": False, "include_imagery": False},
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    tasks_by_status = {task["status"]: task for task in data["algorithm_results"]["latest_tasks"]}
    assert tasks_by_status["running"]["result_id"] is None
    assert tasks_by_status["error"]["result_id"] is None
    assert any(
        task["task_id"] == context_pack_fixture.missing_result.task_id and task["result_id"] is None
        for task in data["algorithm_results"]["latest_tasks"]
    )
    assert data["agent_guardrails"]["can_generate_prescription"] is False
    assert "no_numeric_fertilizer_prescription_without_result_id" in data["agent_guardrails"]["blocked_actions"]


def test_context_pack_numeric_result_allowed_false_blocks_prescription(context_pack_fixture):
    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_a", "field_id": "field_a"},
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["algorithm_results"]["latest_results"][0]["numeric_result_allowed"] is False
    assert data["agent_guardrails"]["can_generate_prescription"] is False
    assert "no_raw_algorithm_file_url_exposure" in data["agent_guardrails"]["blocked_actions"]
    assert "no_verified_claim_from_candidate_or_pending_data" in data["agent_guardrails"]["blocked_actions"]


def test_context_pack_does_not_trust_p0_invalidated_history(context_pack_fixture):
    payload = algorithm_registry_store.load_results()
    result = payload["results"]["alg_result_ctx"]
    result.update(
        {
            "scientific_validity": "INVALIDATED",
            "invalidation_reason": "RGB_P0_001_SYNTHETIC_GRADIENT",
            "recompute_required": True,
            "superseded_by_algorithm_commit": "a77ad66c1cd6f4444b5e83a77aa73fff552a5741",
        }
    )
    algorithm_registry_store.save_results(payload)

    response = TestClient(app).get(
        "/api/agent/context-pack",
        params={"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a"},
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    root = response.json()
    data = root["algorithm_results"]
    assert data["latest_results"] == []
    historical_task = next(item for item in data["latest_tasks"] if item["status"] == "success")
    assert historical_task["has_result"] is True
    assert historical_task["result_id"] is None
    assert "invalidated" in historical_task["warnings"]
    assert root["agent_guardrails"]["can_generate_prescription"] is False


def test_rule_aware_answer_uses_safe_context_pack(context_pack_fixture, monkeypatch):
    captured: dict[str, object] = {}

    def fake_chat(messages, max_tokens=None):
        captured["messages"] = messages
        return SimpleNamespace(
            content="已加载授权田块上下文。当前只能解释土壤、影像和算法任务状态，不能输出正式数值处方。",
            tokens=42,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        )

    monkeypatch.setattr("app.services.search_service.search_with_timeout", lambda **kwargs: SimpleNamespace(results=[]))
    monkeypatch.setattr("app.llm.client.chat_with_metadata", fake_chat)
    monkeypatch.setattr(settings, "openai_api_key", "test-key")

    response = TestClient(app).post(
        "/api/rule-aware-answer",
        json={
            "question": "这个田块目前可以怎么分析？",
            "context_mode": "farm",
            "context_focus": "field",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
        },
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["context_pack_used"] is True
    assert data["context_scope"] == "season"
    assert data["context_guardrails"]["can_generate_prescription"] is False
    assert "no_numeric_fertilizer_prescription_without_result_id" in data["context_guardrails"]["blocked_actions"]
    assert "algorithm_results" not in data["context_unavailable_sections"]
    assert data["algorithm_context"]["algorithm_result_summary"]["result_id"] == "alg_result_ctx"
    assert data["algorithm_context"]["algorithm_result_summary"]["trusted_result_id"] == "alg_result_ctx"
    assert data["answer_boundary"]["has_trusted_result"] is True
    assert data["answer_boundary"]["trusted_result_id"] == "alg_result_ctx"
    assert data["algorithm_context"]["algorithm_result_summary"]["numeric_result_allowed"] is False

    prompt_text = "\n".join(message["content"] for message in captured["messages"])
    assert "Agent Safe Context Pack" in prompt_text
    assert "scope_level=season" in prompt_text
    assert "Farm A" in prompt_text
    assert "Field A" in prompt_text
    assert "sample_count=1" in prompt_text
    assert "asset_id=img_ctx_rgb" in prompt_text
    assert "numeric_result_allowed=false" in prompt_text
    assert "storage_path" not in prompt_text
    assert "boundary_path" not in prompt_text
    assert "download_url" not in prompt_text
    assert "127.0.0.1" not in prompt_text
    assert "rice.vin" not in prompt_text


def test_rule_aware_answer_rejects_unauthorized_context_pack_scope(context_pack_fixture, monkeypatch):
    monkeypatch.setattr("app.services.search_service.search_with_timeout", lambda **kwargs: SimpleNamespace(results=[]))
    monkeypatch.setattr(settings, "openai_api_key", "test-key")

    response = TestClient(app).post(
        "/api/rule-aware-answer",
        json={
            "question": "这个田块怎么样？",
            "context_mode": "farm",
            "context_focus": "field",
            "farm_id": "farm_a",
            "field_id": "field_a",
        },
        headers=_headers("user_none"),
    )

    assert response.status_code == 403
    assert "Farm A" not in response.text
    assert "Field A" not in response.text


def test_rule_aware_answer_context_guardrails_sanitize_numeric_prescription(context_pack_fixture, monkeypatch):
    def fake_chat(messages, max_tokens=None):
        return SimpleNamespace(
            content="推荐追肥量 12 kg/亩，并且已生成处方图。",
            tokens=42,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        )

    monkeypatch.setattr("app.services.search_service.search_with_timeout", lambda **kwargs: SimpleNamespace(results=[]))
    monkeypatch.setattr("app.llm.client.chat_with_metadata", fake_chat)
    monkeypatch.setattr(settings, "openai_api_key", "test-key")

    response = TestClient(app).post(
        "/api/rule-aware-answer",
        json={
            "question": "这个田块追肥量是多少？",
            "context_mode": "farm",
            "context_focus": "field",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
        },
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["context_pack_used"] is True
    assert data["can_generate_prescription"] is False
    assert data["context_guardrails"]["can_generate_prescription"] is False
    assert data["answer_safety_status"] == "sanitized"
    assert data["answer_boundary"]["used_farm_context"] is True
    assert data["answer_boundary"]["has_trusted_result"] is True
    assert data["answer_boundary"]["trusted_result_id"] == "alg_result_ctx"
    assert data["answer_boundary"]["numeric_result_allowed"] is False
    assert "no_numeric_fertilizer_prescription_without_result_id" in data["answer_boundary"]["blocked_actions"]
    assert "12 kg/亩" not in data["answer"]
    assert "已生成处方图" not in data["answer"]
    assert "forbidden_numeric_fertilizer_output" in data["answer_violations"]


def test_rule_aware_answer_context_pack_notes_insufficient_soil_trend(context_pack_fixture, monkeypatch):
    captured: dict[str, object] = {}

    def fake_chat(messages, max_tokens=None):
        captured["messages"] = messages
        return SimpleNamespace(
            content="当前土壤样本不足两期，只能说明已有采样状态，不能判断趋势。",
            tokens=42,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        )

    monkeypatch.setattr("app.services.search_service.search_with_timeout", lambda **kwargs: SimpleNamespace(results=[]))
    monkeypatch.setattr("app.llm.client.chat_with_metadata", fake_chat)
    monkeypatch.setattr(settings, "openai_api_key", "test-key")

    response = TestClient(app).post(
        "/api/rule-aware-answer",
        json={
            "question": "这个田块土壤趋势如何？",
            "context_mode": "farm",
            "context_focus": "field",
            "farm_id": "farm_a",
            "field_id": "field_a",
            "season_id": "season_a",
        },
        headers=_headers("user_farm"),
    )

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["context_pack_used"] is True
    assert "不能判断趋势" in data["answer"]
    prompt_text = "\n".join(message["content"] for message in captured["messages"])
    assert "trend_ready=false" in prompt_text
    assert "不得编造趋势改善或恶化判断" in prompt_text
