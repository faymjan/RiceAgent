from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "rice-agent-backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.adapters import milvus_client  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.services import search_service  # noqa: E402


DEFAULT_QUERIES = [
    "查询南粳 9108 的适宜播期",
    "水稻分蘖期如何管理",
    "直播稻追肥怎么安排",
    "南粳9108栽培要点",
]


def _diagnose_milvus() -> dict[str, object]:
    diagnostics: dict[str, object] = {
        "host": settings.milvus_host,
        "port": settings.milvus_port,
        "collection": settings.milvus_collection,
        "connect_ok": False,
        "collection_exists": False,
        "index_status": "unknown",
        "row_count": None,
        "output_fields_count": len(milvus_client.SEARCH_OUTPUT_FIELDS),
        "output_fields": ",".join(milvus_client.SEARCH_OUTPUT_FIELDS),
        "suggestions": [],
    }
    try:
        client = milvus_client._get_client()
        diagnostics["connect_ok"] = True
        collections = client.list_collections()
        diagnostics["collection_exists"] = settings.milvus_collection in collections
        if not diagnostics["collection_exists"]:
            diagnostics["suggestions"].append("collection 不存在，请先导入知识库向量数据。")
            return diagnostics
        try:
            stats = client.get_collection_stats(settings.milvus_collection)
            diagnostics["row_count"] = stats.get("row_count") if isinstance(stats, dict) else stats
        except Exception as exc:
            diagnostics["suggestions"].append(f"无法读取 collection stats：{exc}")
        try:
            indexes = client.list_indexes(settings.milvus_collection)
            diagnostics["index_status"] = "present" if indexes else "missing"
            if not indexes:
                diagnostics["suggestions"].append("collection 未发现 index，Milvus 检索可能很慢。")
        except Exception as exc:
            diagnostics["suggestions"].append(f"无法读取 index 信息：{exc}")
        if len(milvus_client.SEARCH_OUTPUT_FIELDS) > 8:
            diagnostics["suggestions"].append(
                f"当前 output_fields={len(milvus_client.SEARCH_OUTPUT_FIELDS)}，如 Milvus search 偏慢，可评估减少大字段或延后拉取 content。"
            )
    except Exception as exc:
        diagnostics["suggestions"].append(f"Milvus 连接失败：{exc}")
    return diagnostics


def _print_diagnostics(diagnostics: dict[str, object]) -> None:
    print("== Milvus diagnostics ==")
    for key in (
        "host",
        "port",
        "collection",
        "connect_ok",
        "collection_exists",
        "index_status",
        "row_count",
        "output_fields_count",
        "output_fields",
    ):
        print(f"{key}: {diagnostics.get(key)}")
    suggestions = diagnostics.get("suggestions") or []
    if suggestions:
        print("suggestions:")
        for item in suggestions:
            print(f"- {item}")
    print()


def _profile_one(query: str, *, top_k: int) -> None:
    started = time.perf_counter()
    try:
        response = search_service.search_with_timeout(
            request_id=str(uuid4()),
            query=query,
            top_k=top_k,
        )
        status = "OK"
        error = ""
    except Exception as exc:
        response = None
        status = "ERROR"
        error = str(exc)
    total_ms = int((time.perf_counter() - started) * 1000)
    profile = search_service.last_profile()
    hit_count = len(response.results) if response else 0
    print(f"query: {query}")
    print(f"status: {status}")
    if error:
        print(f"error: {error}")
        if "embedding" in error or "model" in error:
            print("hint: 请先运行 scripts/prepare_rag_embedding_model.py --download 或配置 RAG_MODEL_LOCAL_PATH。")
    print(f"model_name: {profile.model_name}")
    print(f"model_local_path: {profile.model_local_path or '(empty)'}")
    print(f"local_only: {profile.model_local_only}")
    print(f"model_source: {profile.model_source}")
    print(f"model_load_ms: {profile.model_load_ms}")
    print(f"encode_ms: {profile.encode_ms}")
    print(f"milvus_connect_ms: {profile.milvus_connect_ms}")
    print(f"milvus_search_ms: {profile.milvus_search_ms}")
    print(f"postprocess_ms: {profile.postprocess_ms}")
    print(f"total_ms: {profile.total_ms or total_ms}")
    print(f"top_k: {top_k}")
    print(f"collection: {settings.milvus_collection}")
    print(f"hits: {hit_count}")
    print(f"embedding_cache_hit: {profile.embedding_cache_hit}")
    print(f"search_cache_hit: {profile.search_cache_hit}")
    print(f"cache_hit: {profile.cache_hit}")
    print("-" * 48)


def main() -> int:
    parser = argparse.ArgumentParser(description="Profile rice-agent RAG retrieval without calling LLM.")
    parser.add_argument("--query", action="append", help="Query to profile. Can be provided multiple times.")
    parser.add_argument("--repeat", type=int, default=1, help="Repeat count per query.")
    parser.add_argument("--top-k", type=int, default=5, help="Milvus top_k.")
    parser.add_argument("--warmup", action="store_true", help="Warm up embedding model before profiling.")
    parser.add_argument("--check-model", action="store_true", help="Only check whether the embedding model can load.")
    parser.add_argument("--local-only", action="store_true", help="Temporarily force local-only model loading.")
    args = parser.parse_args()

    if args.local_only:
        settings.rag_model_local_only = True

    model_diag = search_service.model_diagnostics()
    print("== Embedding model diagnostics ==")
    for key in (
        "model_name",
        "model_local_path",
        "model_local_path_complete",
        "model_local_path_missing",
        "local_only",
        "embedding_device",
        "model_source",
        "model_loaded",
    ):
        print(f"{key}: {model_diag.get(key)}")
    print()

    if args.warmup or args.check_model:
        ok = search_service.warmup_embedding_model()
        print(f"warmup_embedding_model: {'ok' if ok else 'failed'}")
        if not ok:
            print("hint: 请先运行 scripts/prepare_rag_embedding_model.py --download 或配置 RAG_MODEL_LOCAL_PATH。")
        print()
        if args.check_model:
            return 0 if ok else 2

    _print_diagnostics(_diagnose_milvus())

    queries = args.query or DEFAULT_QUERIES
    for query in queries:
        for index in range(max(1, args.repeat)):
            print(f"== Run {index + 1}/{max(1, args.repeat)} ==")
            _profile_one(query, top_k=args.top_k)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
