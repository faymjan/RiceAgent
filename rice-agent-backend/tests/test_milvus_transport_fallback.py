from __future__ import annotations

import httpx
import pytest
from pymilvus import MilvusException

from app.adapters import milvus_client
from app.core.config import settings


@pytest.fixture(autouse=True)
def reset_milvus_transport(monkeypatch):
    monkeypatch.setattr(milvus_client, "_client", None)
    monkeypatch.setattr(milvus_client, "_use_rest_fallback", False)
    monkeypatch.setattr(milvus_client, "_transport_probe_complete", False)
    monkeypatch.setattr(milvus_client, "_last_connect_ms", 0)


def _rest_hit() -> dict:
    return {
        "knowledge_id": "K_T1_001",
        "topic_no": "专题一",
        "topic_name": "水稻基础科学",
        "source_file": "source.md",
        "source_title": "分蘖期管理",
        "section_path": "分蘖期",
        "section_title": "分蘖期",
        "content": "浅水促蘖，适时控蘖。",
        "reliability_level": 3,
        "can_be_used_for_prescription": "no",
        "keywords": "分蘖期 管理",
        "distance": 0.91,
    }


def test_verified_rest_transport_avoids_blocking_grpc_connect(monkeypatch):
    calls = {"grpc": 0, "rest": 0}

    def fail_grpc():
        calls["grpc"] += 1
        raise MilvusException(message="grpc unavailable")

    def rest_search(vector, *, top_k, topic_no):
        calls["rest"] += 1
        return [milvus_client._map_hit(_rest_hit(), 0.91)]

    monkeypatch.setattr(milvus_client, "_get_client", fail_grpc)
    monkeypatch.setattr(
        milvus_client,
        "_rest_collections",
        lambda: [settings.milvus_collection],
    )
    monkeypatch.setattr(milvus_client, "_rest_search", rest_search)

    first = milvus_client.search([0.0] * 512, top_k=5)
    second = milvus_client.search([0.0] * 512, top_k=5)

    assert first[0]["knowledge_id"] == second[0]["knowledge_id"] == "K_T1_001"
    assert calls == {"grpc": 0, "rest": 2}
    assert milvus_client._use_rest_fallback is True


def test_rest_probe_unavailable_retains_working_grpc_transport(monkeypatch):
    class FakeClient:
        def search(self, **kwargs):
            return [[{"entity": _rest_hit(), "distance": 0.91}]]

    monkeypatch.setattr(
        milvus_client,
        "_rest_collections",
        lambda: (_ for _ in ()).throw(RuntimeError("rest unavailable")),
    )
    monkeypatch.setattr(milvus_client, "_get_client", lambda: FakeClient())

    hits = milvus_client.search([0.0] * 512, top_k=5)

    assert hits[0]["knowledge_id"] == "K_T1_001"
    assert milvus_client._use_rest_fallback is False


def test_grpc_failure_only_selects_rest_after_successful_search(monkeypatch):
    monkeypatch.setattr(milvus_client, "_transport_probe_complete", True)
    monkeypatch.setattr(
        milvus_client,
        "_get_client",
        lambda: (_ for _ in ()).throw(MilvusException(message="grpc unavailable")),
    )
    monkeypatch.setattr(
        milvus_client,
        "_rest_search",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("rest unavailable")),
    )

    with pytest.raises(RuntimeError, match="rest unavailable"):
        milvus_client.search([0.0] * 512, top_k=5)

    assert milvus_client._use_rest_fallback is False


def test_rest_search_maps_valid_payload_and_filter(monkeypatch):
    captured = {}

    def fake_post(path, payload):
        captured["path"] = path
        captured["payload"] = payload
        return [_rest_hit()]

    monkeypatch.setattr(milvus_client, "_rest_post", fake_post)

    hits = milvus_client._rest_search([0.0] * 512, top_k=3, topic_no='专题"一')

    assert hits[0]["score"] == pytest.approx(0.91)
    assert hits[0]["content"] == "浅水促蘖，适时控蘖。"
    assert captured["path"] == "/v2/vectordb/entities/search"
    assert captured["payload"]["limit"] == 3
    assert captured["payload"]["filter"] == 'topic_no == "专题\\"一"'


@pytest.mark.parametrize("data", [None, {}, "invalid", ["invalid"]])
def test_rest_search_malformed_payload_fails_closed(monkeypatch, data):
    monkeypatch.setattr(milvus_client, "_rest_post", lambda path, payload: data)

    with pytest.raises(RuntimeError, match="malformed"):
        milvus_client._rest_search([0.0] * 512, top_k=3, topic_no=None)


def test_rest_transport_ignores_environment_proxy(monkeypatch):
    captured = {}

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"code": 0, "data": [settings.milvus_collection]}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, json):
            captured["url"] = url
            captured["json"] = json
            return FakeResponse()

    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9")
    monkeypatch.setattr(milvus_client.httpx, "Client", FakeClient)

    assert milvus_client._rest_collections() == [settings.milvus_collection]
    assert captured["trust_env"] is False
    assert captured["url"].endswith("/v2/vectordb/collections/list")


def test_rest_http_failure_is_not_reported_as_healthy(monkeypatch):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def post(self, url, json):
            return httpx.Response(503, request=httpx.Request("POST", url))

    monkeypatch.setattr(milvus_client.httpx, "Client", FakeClient)

    with pytest.raises(httpx.HTTPStatusError):
        milvus_client._rest_collections()
