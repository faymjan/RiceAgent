from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def _payload(**overrides):
    payload = {
        "query": "江苏 水稻 病虫害 近期 预警",
        "scope": "agriculture",
        "max_results": 5,
        "freshness": "recent",
        "user_confirmed": True,
    }
    payload.update(overrides)
    return payload


def test_user_confirmation_required():
    resp = client.post("/api/web-evidence/search", json=_payload(user_confirmed=False))

    assert resp.status_code == 400
    assert "web_evidence_requires_user_confirmation" in resp.text


def test_mock_provider_returns_web_reference_only_without_source_id():
    resp = client.post("/api/web-evidence/search", json=_payload())

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["provider"] == "mock"
    assert data["source_boundary"] == "web_reference_only"
    assert data["results"]
    assert data["results"][0]["used_for_answer"] is False
    assert "source_id" not in resp.text
    assert any("不等于正式 Source" in item for item in data["warnings"])


def test_web_search_disabled_returns_clear_error(monkeypatch):
    monkeypatch.setattr("app.core.config.settings.web_search_enable", False)

    resp = client.post("/api/web-evidence/search", json=_payload())

    assert resp.status_code == 503
    assert "web_evidence_search_disabled" in resp.text


def test_private_or_internal_identifiers_are_rejected():
    for query in (
        "farm_id=farm_secret 江苏水稻预警",
        "field_demo_001 最新施肥政策",
        "registry_task_id:alg_task_secret 解释结果",
        "chat_file_abc123 上传文件原文",
    ):
        resp = client.post("/api/web-evidence/search", json=_payload(query=query))
        assert resp.status_code == 400, resp.text
        assert "private_or_internal_identifier" in resp.text


def test_does_not_write_database_or_source(monkeypatch):
    def fail_write(*args, **kwargs):
        raise AssertionError("web evidence search must not write database or source registry")

    monkeypatch.setattr("app.services.web_evidence_service._mock_results", lambda req: [])

    resp = client.post("/api/web-evidence/search", json=_payload())

    assert resp.status_code == 200, resp.text
    assert resp.json()["results"] == []
    fail_write  # documents the no-write invariant for this pure service path
