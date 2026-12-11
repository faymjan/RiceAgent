"""
Milvus adapter — wraps pymilvus for vector search.

Responsibilities:
- Manage connection lifecycle (connect on first use, reuse thereafter).
- Execute ANN search against the rice_knowledge collection.
- Map raw Milvus hits to plain dicts consumed by services.

Not responsible for:
- Writing or deleting data (read-only consumer of rice_kb_tools output).
- Generating embeddings (caller must supply the query vector).
- source_id assignment.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Optional

import httpx
from pymilvus import MilvusClient, MilvusException

from app.core.config import settings

logger = logging.getLogger(__name__)

# Module-level singleton; initialised lazily on first call.
_client: Optional[MilvusClient] = None
_use_rest_fallback = False
_transport_probe_complete = False
_last_connect_ms = 0
SEARCH_OUTPUT_FIELDS = [
    "knowledge_id",
    "topic_no",
    "topic_name",
    "source_file",
    "source_title",
    "section_path",
    "section_title",
    "content",
    "reliability_level",
    "can_be_used_for_prescription",
    "keywords",
]


def _get_client() -> MilvusClient:
    global _client, _last_connect_ms
    if _client is None:
        uri = f"http://{settings.milvus_host}:{settings.milvus_port}"
        started = time.perf_counter()
        try:
            _client = MilvusClient(uri=uri)
        finally:
            _last_connect_ms = int((time.perf_counter() - started) * 1000)
        logger.info("Milvus client connected to %s", uri)
    else:
        _last_connect_ms = 0
    return _client


def last_connect_ms() -> int:
    return _last_connect_ms


def _rest_url(path: str) -> str:
    return f"http://{settings.milvus_host}:{settings.milvus_port}/{path.lstrip('/')}"


def _rest_post(path: str, payload: dict[str, Any]) -> Any:
    timeout = httpx.Timeout(
        connect=max(0.1, min(settings.rag_search_timeout_seconds, 5.0)),
        read=max(0.1, settings.rag_search_timeout_seconds),
        write=max(0.1, settings.rag_search_timeout_seconds),
        pool=max(0.1, min(settings.rag_search_timeout_seconds, 5.0)),
    )
    with httpx.Client(timeout=timeout, trust_env=False) as client:
        response = client.post(_rest_url(path), json=payload)
    response.raise_for_status()
    raw = response.json()
    if not isinstance(raw, dict) or raw.get("code") != 0:
        message = raw.get("message") if isinstance(raw, dict) else "non-object response"
        raise RuntimeError(f"Milvus REST request failed: {message or 'unknown error'}")
    return raw.get("data")


def _rest_collections() -> list[str]:
    data = _rest_post("/v2/vectordb/collections/list", {"dbName": "default"})
    if not isinstance(data, list) or not all(isinstance(item, str) for item in data):
        raise RuntimeError("Milvus REST collections response is malformed")
    return data


def _select_transport() -> None:
    """Prefer a verified REST v2 endpoint before opening a blocking gRPC channel."""
    global _transport_probe_complete, _use_rest_fallback, _last_connect_ms
    if _transport_probe_complete:
        return

    started = time.perf_counter()
    try:
        _use_rest_fallback = settings.milvus_collection in _rest_collections()
    except Exception as exc:
        _use_rest_fallback = False
        logger.info("Milvus REST v2 probe unavailable; retaining gRPC transport: %s", exc)
    finally:
        _transport_probe_complete = True
        _last_connect_ms = int((time.perf_counter() - started) * 1000)


def _map_hit(entity: dict[str, Any], distance: Any) -> dict[str, Any]:
    return {
        "knowledge_id": entity.get("knowledge_id", ""),
        "topic_no": entity.get("topic_no", ""),
        "topic_name": entity.get("topic_name", ""),
        "source_file": entity.get("source_file", ""),
        "source_title": entity.get("source_title", ""),
        "section_path": entity.get("section_path", ""),
        "section_title": entity.get("section_title", ""),
        "content": entity.get("content", ""),
        "reliability_level": entity.get("reliability_level", 0),
        "can_be_used_for_prescription": entity.get("can_be_used_for_prescription", ""),
        "keywords": entity.get("keywords", ""),
        "score": float(distance or 0.0),
    }


def _rest_search(
    query_vector: list[float],
    *,
    top_k: int,
    topic_no: Optional[str],
) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {
        "collectionName": settings.milvus_collection,
        "data": [query_vector],
        "annsField": "embedding",
        "limit": top_k,
        "outputFields": SEARCH_OUTPUT_FIELDS,
    }
    if topic_no:
        escaped = topic_no.replace("\\", "\\\\").replace('"', '\\"')
        payload["filter"] = f'topic_no == "{escaped}"'
    data = _rest_post("/v2/vectordb/entities/search", payload)
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise RuntimeError("Milvus REST search response is malformed")
    return [_map_hit(item, item.get("distance")) for item in data]


def ping() -> bool:
    """Return True if Milvus is reachable and the collection exists."""
    global _use_rest_fallback
    _select_transport()
    if _use_rest_fallback:
        try:
            return settings.milvus_collection in _rest_collections()
        except Exception as exc:
            logger.warning("Milvus REST ping failed: %s", exc)
            return False
    try:
        client = _get_client()
        collections = client.list_collections()
        return settings.milvus_collection in collections
    except MilvusException as exc:
        logger.warning("Milvus gRPC ping failed; trying REST v2 transport: %s", exc)
        try:
            healthy = settings.milvus_collection in _rest_collections()
            _use_rest_fallback = healthy
            return healthy
        except Exception as rest_exc:
            logger.warning("Milvus REST ping failed: %s", rest_exc)
            return False
    except Exception as exc:
        logger.warning("Milvus ping error: %s", exc)
        return False


def search(
    query_vector: list[float],
    top_k: int = 5,
    topic_no: Optional[str] = None,
) -> list[dict[str, Any]]:
    """
    Execute ANN search and return a list of hit dicts.

    Each dict contains all scalar fields stored in the collection plus
    a 'score' key (inner-product or L2 distance, depending on index).
    """
    global _use_rest_fallback, _last_connect_ms

    _select_transport()
    if _use_rest_fallback:
        return _rest_search(query_vector, top_k=top_k, topic_no=topic_no)

    filter_expr = f'topic_no == "{topic_no}"' if topic_no else ""
    try:
        client = _get_client()
        results = client.search(
            collection_name=settings.milvus_collection,
            data=[query_vector],
            limit=top_k,
            filter=filter_expr or None,
            output_fields=SEARCH_OUTPUT_FIELDS,
        )
    except MilvusException as exc:
        logger.warning("Milvus gRPC search unavailable; using REST v2 transport: %s", exc)
        hits = _rest_search(query_vector, top_k=top_k, topic_no=topic_no)
        _use_rest_fallback = True
        return hits

    hits = []
    for hit in results[0]:
        entity = hit.get("entity", {})
        hits.append(_map_hit(entity, hit.get("distance")))
    return hits
