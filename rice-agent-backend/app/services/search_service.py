"""
Search service — orchestrates embedding + Milvus retrieval.

Embedding uses BAAI/bge-small-zh-v1.5 via transformers + torch directly.
The tokenizer and model are loaded once on first call (lazy singleton).
Dimension: 512, matching the Milvus rice_knowledge index.
"""

from __future__ import annotations

import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, asdict
from hashlib import sha256
from pathlib import Path
from threading import RLock
from typing import Optional

from app.adapters import milvus_client
from app.core.config import settings
from app.schemas.search import EvidenceItem, SearchResponse
from app.services.intent_service import detect_intents

logger = logging.getLogger(__name__)

# Lazy singletons — populated on first call to _embed().
_tokenizer = None
_model = None
_last_embedding_load_ms = 0
_last_encode_ms = 0
_last_milvus_connect_ms = 0
_last_milvus_search_ms = 0
_last_postprocess_ms = 0
_last_total_ms = 0
_last_embedding_cache_hit = False
_last_search_cache_hit = False
_model_source = "not_loaded"
_model_load_error: str | None = None
_embedding_cache: OrderedDict[str, tuple[float, list[float]]] = OrderedDict()
_search_cache: OrderedDict[str, tuple[float, SearchResponse]] = OrderedDict()
_cache_lock = RLock()


@dataclass(slots=True)
class RetrievalProfile:
    model_load_ms: int = 0
    encode_ms: int = 0
    milvus_connect_ms: int = 0
    milvus_search_ms: int = 0
    postprocess_ms: int = 0
    total_ms: int = 0
    embedding_cache_hit: bool = False
    search_cache_hit: bool = False
    cache_hit: bool = False
    top_k: int = 0
    collection: str = ""
    hit_count: int = 0
    model_name: str = ""
    model_local_path: str = ""
    model_local_only: bool = False
    model_source: str = "not_loaded"

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


_last_profile = RetrievalProfile(
    collection=settings.milvus_collection,
    model_name=settings.rag_model_name or settings.embedding_model_name,
    model_local_path=settings.rag_model_local_path,
    model_local_only=settings.rag_model_local_only,
)


class SearchTimeoutError(TimeoutError):
    """Raised when embedding or Milvus retrieval exceeds the configured budget."""

    def __init__(self, phase: str, timeout_seconds: float) -> None:
        super().__init__(f"{phase}_timeout_after_{timeout_seconds:g}s")
        self.phase = phase
        self.timeout_seconds = timeout_seconds


class EmbeddingModelMissingError(RuntimeError):
    """Raised when local-only embedding configuration cannot be satisfied."""

    phase = "embedding_model_missing"


def _run_with_timeout(fn: Callable[[], object], *, timeout_seconds: float, phase: str):
    if timeout_seconds <= 0:
        return fn()
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=f"rice-{phase}")
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_seconds)
    except FutureTimeout as exc:
        future.cancel()
        raise SearchTimeoutError(phase, timeout_seconds) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _configured_model_name() -> str:
    return settings.rag_model_name or settings.embedding_model_name


def _configured_embedding_device() -> str:
    return settings.rag_embedding_device or settings.embedding_device


def _required_model_files_status(path: Path) -> tuple[bool, list[str]]:
    missing: list[str] = []
    if not path.exists() or not path.is_dir():
        return False, ["model_directory"]

    if not (path / "config.json").exists():
        missing.append("config.json")
    if not any((path / name).exists() for name in ("vocab.txt", "tokenizer.json")):
        missing.append("vocab.txt_or_tokenizer.json")
    if not any((path / name).exists() for name in ("pytorch_model.bin", "model.safetensors", "tf_model.h5")):
        missing.append("model_weights")
    return not missing, missing


def _resolve_model_source() -> tuple[str, str]:
    local_path = (settings.rag_model_local_path or "").strip()
    if local_path:
        path = Path(local_path).expanduser()
        ok, missing = _required_model_files_status(path)
        if not ok:
            message = (
                f"RAG_MODEL_LOCAL_PATH is not a complete embedding model directory: {path}; "
                f"missing={','.join(missing)}"
            )
            if settings.rag_model_local_only:
                raise EmbeddingModelMissingError(message)
            logger.warning("%s; falling back to RAG_MODEL_NAME=%s", message, _configured_model_name())
        else:
            return str(path), "local_path"

    if settings.rag_model_local_only:
        raise EmbeddingModelMissingError(
            "RAG_MODEL_LOCAL_ONLY=true but RAG_MODEL_LOCAL_PATH is empty or incomplete; "
            "run scripts/prepare_rag_embedding_model.py --download or set a valid local path."
        )
    return _configured_model_name(), "model_name"


def _model_available_in_local_hf_cache(model_name: str) -> bool:
    """Check the Hugging Face cache without initiating a network request."""
    try:
        from huggingface_hub import try_to_load_from_cache

        required = ("config.json", "tokenizer.json", "model.safetensors")
        return all(
            isinstance((cached := try_to_load_from_cache(model_name, filename)), str)
            and Path(cached).is_file()
            for filename in required
        )
    except Exception:
        return False


def _get_model():
    global _tokenizer, _model, _last_embedding_load_ms, _model_source, _model_load_error
    if _model is None:
        os.environ.setdefault("USE_TF", "0")
        os.environ.setdefault("TRANSFORMERS_NO_TF", "1")
        os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
        try:
            name, source = _resolve_model_source()
            device = _configured_embedding_device()
            local_files_only = bool(
                settings.rag_model_local_only
                or source == "local_path"
                or (source == "model_name" and _model_available_in_local_hf_cache(name))
            )
            started = time.perf_counter()
            from transformers import BertModel, BertTokenizer

            logger.info(
                "Loading embedding model source=%s name=%s device=%s local_only=%s",
                source,
                name,
                device,
                local_files_only,
            )
            _tokenizer = BertTokenizer.from_pretrained(
                name,
                local_files_only=local_files_only,
            )
            _model = BertModel.from_pretrained(
                name,
                local_files_only=local_files_only,
            )
            _model.eval()
            _model.to(device)
            _last_embedding_load_ms = int((time.perf_counter() - started) * 1000)
            _model_source = source
            _model_load_error = None
            logger.info("Embedding model loaded (dim=%d source=%s)", settings.embedding_dim, source)
        except Exception as exc:
            _tokenizer = None
            _model = None
            _model_source = "error"
            _model_load_error = str(exc)
            raise
    else:
        _last_embedding_load_ms = 0
    return _tokenizer, _model


def last_embedding_load_ms() -> int:
    return _last_embedding_load_ms


def last_profile() -> RetrievalProfile:
    return _last_profile


def model_diagnostics() -> dict[str, object]:
    local_path = (settings.rag_model_local_path or "").strip()
    missing: list[str] = []
    local_path_complete = False
    if local_path:
        local_path_complete, missing = _required_model_files_status(Path(local_path).expanduser())
    return {
        "model_name": _configured_model_name(),
        "model_local_path": local_path,
        "model_local_path_complete": local_path_complete,
        "model_local_path_missing": missing,
        "local_only": settings.rag_model_local_only,
        "embedding_device": _configured_embedding_device(),
        "model_source": _model_source,
        "model_loaded": _model is not None,
        "last_load_error": _model_load_error,
    }


def clear_caches() -> None:
    with _cache_lock:
        _embedding_cache.clear()
        _search_cache.clear()


def _normalize_query(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip()).lower()


def _cache_digest(*parts: object) -> str:
    payload = "|".join(str(part) for part in parts)
    return sha256(payload.encode("utf-8")).hexdigest()


def _embedding_cache_key(text: str) -> str:
    model_name = settings.rag_model_local_path or _configured_model_name()
    return _cache_digest("embedding", model_name, _normalize_query(text))


def _search_cache_key(
    *,
    query: str,
    top_k: int,
    topic_no: str | None,
    intents: list[str] | None,
    region: str | None,
) -> str:
    model_name = settings.rag_model_local_path or _configured_model_name()
    intent_key = ",".join(intents or [])
    return _cache_digest(
        "search",
        model_name,
        settings.milvus_collection,
        _normalize_query(query),
        top_k,
        topic_no or "",
        intent_key,
        _normalize_query(region or ""),
    )


def _cache_get(cache: OrderedDict[str, tuple[float, object]], key: str):
    now = time.time()
    with _cache_lock:
        entry = cache.get(key)
        if not entry:
            return None
        expires_at, value = entry
        if expires_at <= now:
            cache.pop(key, None)
            return None
        cache.move_to_end(key)
        return value


def _cache_set(cache: OrderedDict[str, tuple[float, object]], key: str, value: object) -> None:
    ttl = max(0, int(settings.rag_query_cache_ttl_seconds))
    if ttl <= 0:
        return
    max_size = max(1, int(settings.rag_search_cache_max_size))
    expires_at = time.time() + ttl
    with _cache_lock:
        cache[key] = (expires_at, value)
        cache.move_to_end(key)
        while len(cache) > max_size:
            cache.popitem(last=False)


def _set_last_profile(**updates: object) -> None:
    global _last_profile
    data = _last_profile.as_dict()
    data.update(
        {
            "model_name": _configured_model_name(),
            "model_local_path": settings.rag_model_local_path,
            "model_local_only": settings.rag_model_local_only,
            "model_source": _model_source,
        }
    )
    data.update(updates)
    _last_profile = RetrievalProfile(**data)


def _encode_uncached(text: str) -> list[float]:
    """Encode text with BGE-small-zh-v1.5; returns a normalised 512-dim vector."""
    import torch

    global _last_encode_ms
    tokenizer, model = _get_model()
    device = _configured_embedding_device()
    started = time.perf_counter()
    inputs = tokenizer(
        text,
        return_tensors="pt",
        padding=True,
        truncation=True,
        max_length=512,
    )
    inputs = {k: v.to(device) for k, v in inputs.items()}
    with torch.no_grad():
        outputs = model(**inputs)
        # CLS token; normalise for cosine / inner-product consistency
        embedding = outputs.last_hidden_state[:, 0, :]
        embedding = torch.nn.functional.normalize(embedding, p=2, dim=1)
    vector = embedding[0].tolist()
    _last_encode_ms = int((time.perf_counter() - started) * 1000)
    return vector


def _embed(text: str) -> list[float]:
    """Encode text, using an in-process TTL cache for repeated public queries."""
    global _last_embedding_cache_hit, _last_encode_ms, _last_embedding_load_ms
    _last_embedding_cache_hit = False
    if settings.rag_embedding_cache_enabled:
        key = _embedding_cache_key(text)
        cached = _cache_get(_embedding_cache, key)
        if cached is not None:
            _last_embedding_cache_hit = True
            _last_encode_ms = 0
            _last_embedding_load_ms = 0
            return list(cached)

    vector = _encode_uncached(text)
    if settings.rag_embedding_cache_enabled:
        _cache_set(_embedding_cache, _embedding_cache_key(text), list(vector))
    return vector


def warmup_embedding_model() -> bool:
    """Preload the embedding model without making app startup fail."""
    try:
        _get_model()
        _embed("水稻知识检索预热")
        logger.info("Embedding model warmup completed")
        return True
    except Exception as exc:
        logger.warning("Embedding model warmup failed: %s", exc)
        return False


# ── Topic routing ─────────────────────────────────────────────────────────────
#
# Score adjustments per intent → topic mapping.
# Positive = boost, negative = penalty.
# topic_no values in Milvus: 专题一 专题二 专题三 专题四 专题五

_TOPIC_BOOSTS: dict[str, dict[str, float]] = {
    # fertilization: strongly prefer 专题二, penalise 专题一
    "fertilization": {"专题二": 0.12, "专题一": -0.15},
    # cultivation: prefer 专题二
    "cultivation":   {"专题二": 0.10, "专题一": -0.12},
    # pest_disease: strongly prefer 专题三
    "pest_disease":  {"专题三": 0.12, "专题一": -0.12},
    # policy: prefer 专题四
    "policy":        {"专题四": 0.12},
    # breeding: prefer 专题一
    "breeding":      {"专题一": 0.10},
    # smart_agriculture: prefer 专题五
    "smart_agriculture": {"专题五": 0.10},
    # remote_sensing: prefer 专题五; if fertilization also present, 专题二 gets extra boost
    "remote_sensing": {"专题五": 0.08},
    # variety: mild 专题一 boost (constrained by VAR-001 rule)
    "variety":       {"专题一": 0.04},
}


def _compute_score_deltas(intents: list[str]) -> dict[str, float]:
    """Merge per-intent topic boosts into a single delta map."""
    deltas: dict[str, float] = {}
    for intent in intents:
        for topic, delta in _TOPIC_BOOSTS.get(intent, {}).items():
            deltas[topic] = deltas.get(topic, 0.0) + delta

    # Special case: remote_sensing + fertilization → extra 专题二 boost
    if "remote_sensing" in intents and "fertilization" in intents:
        deltas["专题二"] = deltas.get("专题二", 0.0) + 0.06

    return deltas


def _rerank(items: list[EvidenceItem], intents: list[str]) -> list[EvidenceItem]:
    """Apply intent-driven score adjustments and re-sort."""
    if not intents or intents == ["general"]:
        return items

    deltas = _compute_score_deltas(intents)
    if not deltas:
        return items

    adjusted = []
    for item in items:
        topic = (item.topic_no or "").strip()
        delta = deltas.get(topic, 0.0)
        new_score = max(0.0, min(1.0, item.score + delta))
        adjusted.append(item.model_copy(update={"score": new_score}))

    adjusted.sort(key=lambda x: x.score, reverse=True)
    return adjusted


_GENERAL_REGION_TERMS = (
    "全国",
    "通用",
    "水稻",
    "栽培技术",
    "技术规程",
    "规程",
    "标准",
    "生育期",
    "高产",
)

_REGION_ECOLOGY_TERMS: dict[str, tuple[str, ...]] = {
    "江苏": ("江苏", "苏南", "苏中", "江淮", "长江中下游", "粳稻"),
    "南京": ("南京", "江苏", "苏南", "长江中下游", "江淮", "粳稻"),
    "浙江": ("浙江", "长江中下游", "江南", "粳稻"),
    "上海": ("上海", "长江中下游", "江南", "粳稻"),
    "安徽": ("安徽", "江淮", "长江中下游"),
    "湖北": ("湖北", "长江中游", "长江中下游"),
    "湖南": ("湖南", "长江中游", "双季稻"),
    "江西": ("江西", "长江中游", "双季稻"),
    "广东": ("广东", "华南", "双季稻"),
    "广西": ("广西", "华南", "双季稻"),
    "四川": ("四川", "西南", "籼稻"),
    "重庆": ("重庆", "西南", "籼稻"),
    "黑龙江": ("黑龙江", "东北", "寒地粳稻"),
    "吉林": ("吉林", "东北", "粳稻"),
    "辽宁": ("辽宁", "东北", "粳稻"),
}


def _region_terms(region: str) -> list[str]:
    raw = region.strip()
    if not raw:
        return []

    terms: list[str] = [raw]
    compact = re.sub(r"[省市县区镇乡\s]+", "", raw)
    if compact and compact != raw:
        terms.append(compact)

    for key, mapped_terms in _REGION_ECOLOGY_TERMS.items():
        if key in raw:
            terms.extend(mapped_terms)

    for suffix in ("省", "市", "县", "区"):
        for part in raw.split(suffix):
            part = part.strip()
            if len(part) >= 2:
                terms.append(part)

    deduped: list[str] = []
    for term in terms:
        if term and term not in deduped:
            deduped.append(term)
    return deduped


def _evidence_text(item: EvidenceItem) -> str:
    return " ".join(
        str(value or "")
        for value in (
            item.source_file,
            item.source_title,
            item.section_path,
            item.topic_name,
            item.content,
        )
    )


def _region_delta(item: EvidenceItem, region: Optional[str]) -> float:
    text = _evidence_text(item)
    if region and region.strip():
        terms = _region_terms(region)
        exact_hits = sum(1 for term in terms if term in text)
        general_hits = sum(1 for term in _GENERAL_REGION_TERMS if term in text)
        return min(0.16, exact_hits * 0.045 + general_hits * 0.012)

    general_hits = sum(1 for term in _GENERAL_REGION_TERMS if term in text)
    return min(0.10, general_hits * 0.018)


def _rerank_region(items: list[EvidenceItem], region: Optional[str]) -> list[EvidenceItem]:
    """Boost region/general evidence without filtering anything out."""
    adjusted: list[EvidenceItem] = []
    for item in items:
        delta = _region_delta(item, region)
        if delta:
            adjusted.append(item.model_copy(update={"score": max(0.0, min(1.0, item.score + delta))}))
        else:
            adjusted.append(item)

    adjusted.sort(key=lambda x: x.score, reverse=True)
    return adjusted


def search(
    request_id: str,
    query: str,
    top_k: int = 5,
    topic_no: Optional[str] = None,
    risk_control: bool = False,
    intents: Optional[list[str]] = None,
    region: Optional[str] = None,
) -> SearchResponse:
    started = time.perf_counter()
    effective_intents = intents if intents is not None else detect_intents(query)
    cache_key = _search_cache_key(
        query=query,
        top_k=top_k,
        topic_no=topic_no,
        intents=effective_intents,
        region=region,
    )
    cached = _cache_get(_search_cache, cache_key)
    if cached is not None:
        response = cached.model_copy(deep=True)
        _set_last_profile(
            model_load_ms=0,
            encode_ms=0,
            milvus_connect_ms=0,
            milvus_search_ms=0,
            postprocess_ms=0,
            total_ms=int((time.perf_counter() - started) * 1000),
            embedding_cache_hit=False,
            search_cache_hit=True,
            cache_hit=True,
            top_k=top_k,
            collection=settings.milvus_collection,
            hit_count=len(response.results),
        )
        return response

    query_vector = _embed(query)
    response = _search_with_vector(
        request_id=request_id,
        query=query,
        query_vector=query_vector,
        top_k=top_k,
        topic_no=topic_no,
        intents=effective_intents,
        region=region,
    )
    _set_last_profile(total_ms=int((time.perf_counter() - started) * 1000))
    _cache_set(_search_cache, cache_key, response.model_copy(deep=True))
    return response


def _search_with_vector(
    *,
    request_id: str,
    query: str,
    query_vector: list[float],
    top_k: int = 5,
    topic_no: Optional[str] = None,
    intents: Optional[list[str]] = None,
    region: Optional[str] = None,
) -> SearchResponse:

    # Use caller-supplied intents or detect from query
    effective_intents = intents if intents is not None else detect_intents(query)

    # When multi-intent is detected, fetch more candidates so rerank has
    # material from multiple topics to work with.
    needs_rerank_pool = bool(region and region.strip()) or (effective_intents and effective_intents != ["general"])
    fetch_k = top_k * 3 if needs_rerank_pool else top_k

    milvus_started = time.perf_counter()
    raw_hits = milvus_client.search(
        query_vector=query_vector,
        top_k=fetch_k,
        topic_no=topic_no,
    )
    raw_milvus_ms = int((time.perf_counter() - milvus_started) * 1000)
    milvus_connect_ms = milvus_client.last_connect_ms()
    postprocess_started = time.perf_counter()

    items = [
        EvidenceItem(
            knowledge_id=h["knowledge_id"],
            topic_no=h["topic_no"],
            topic_name=h["topic_name"],
            source_file=h["source_file"],
            source_title=h["source_title"],
            section_path=h["section_path"],
            content=h["content"],
            score=h["score"],
            risk_tags=[],  # populated by rule_service in v0.2
        )
        for h in raw_hits
    ]

    items = _rerank(items, effective_intents)
    items = _rerank_region(items, region)

    # Trim to requested top_k after rerank
    items = items[:top_k]
    postprocess_ms = int((time.perf_counter() - postprocess_started) * 1000)
    _set_last_profile(
        model_load_ms=last_embedding_load_ms(),
        encode_ms=_last_encode_ms,
        milvus_connect_ms=milvus_connect_ms,
        milvus_search_ms=max(0, raw_milvus_ms - milvus_connect_ms),
        postprocess_ms=postprocess_ms,
        embedding_cache_hit=_last_embedding_cache_hit,
        search_cache_hit=False,
        cache_hit=_last_embedding_cache_hit,
        top_k=top_k,
        collection=settings.milvus_collection,
        hit_count=len(items),
    )

    return SearchResponse(
        request_id=request_id,
        results=items,
        total=len(items),
    )


def search_with_timeout(
    request_id: str,
    query: str,
    top_k: int = 5,
    topic_no: Optional[str] = None,
    risk_control: bool = False,
    intents: Optional[list[str]] = None,
    region: Optional[str] = None,
    embedding_timeout_seconds: float | None = None,
    search_timeout_seconds: float | None = None,
) -> SearchResponse:
    del risk_control  # kept for API compatibility with search()
    started = time.perf_counter()
    effective_intents = intents if intents is not None else detect_intents(query)
    cache_key = _search_cache_key(
        query=query,
        top_k=top_k,
        topic_no=topic_no,
        intents=effective_intents,
        region=region,
    )
    cached = _cache_get(_search_cache, cache_key)
    if cached is not None:
        response = cached.model_copy(deep=True)
        _set_last_profile(
            model_load_ms=0,
            encode_ms=0,
            milvus_connect_ms=0,
            milvus_search_ms=0,
            postprocess_ms=0,
            total_ms=int((time.perf_counter() - started) * 1000),
            embedding_cache_hit=False,
            search_cache_hit=True,
            cache_hit=True,
            top_k=top_k,
            collection=settings.milvus_collection,
            hit_count=len(response.results),
        )
        return response

    query_vector = _run_with_timeout(
        lambda: _embed(query),
        timeout_seconds=embedding_timeout_seconds
        if embedding_timeout_seconds is not None
        else settings.rag_embedding_load_timeout_seconds,
        phase="embedding_load",
    )

    needs_rerank_pool = bool(region and region.strip()) or (
        effective_intents and effective_intents != ["general"]
    )
    fetch_k = top_k * 3 if needs_rerank_pool else top_k

    milvus_started = time.perf_counter()
    raw_hits = _run_with_timeout(
        lambda: milvus_client.search(
            query_vector=query_vector,
            top_k=fetch_k,
            topic_no=topic_no,
        ),
        timeout_seconds=search_timeout_seconds
        if search_timeout_seconds is not None
        else settings.rag_search_timeout_seconds,
        phase="rag_search",
    )
    raw_milvus_ms = int((time.perf_counter() - milvus_started) * 1000)
    milvus_connect_ms = milvus_client.last_connect_ms()
    postprocess_started = time.perf_counter()

    items = [
        EvidenceItem(
            knowledge_id=h["knowledge_id"],
            topic_no=h["topic_no"],
            topic_name=h["topic_name"],
            source_file=h["source_file"],
            source_title=h["source_title"],
            section_path=h["section_path"],
            content=h["content"],
            score=h["score"],
            risk_tags=[],
        )
        for h in raw_hits
    ]

    items = _rerank(items, effective_intents)
    items = _rerank_region(items, region)
    items = items[:top_k]
    postprocess_ms = int((time.perf_counter() - postprocess_started) * 1000)

    response = SearchResponse(
        request_id=request_id,
        results=items,
        total=len(items),
    )
    _set_last_profile(
        model_load_ms=last_embedding_load_ms(),
        encode_ms=_last_encode_ms,
        milvus_connect_ms=milvus_connect_ms,
        milvus_search_ms=max(0, raw_milvus_ms - milvus_connect_ms),
        postprocess_ms=postprocess_ms,
        total_ms=int((time.perf_counter() - started) * 1000),
        embedding_cache_hit=_last_embedding_cache_hit,
        search_cache_hit=False,
        cache_hit=_last_embedding_cache_hit,
        top_k=top_k,
        collection=settings.milvus_collection,
        hit_count=len(items),
    )
    _cache_set(_search_cache, cache_key, response.model_copy(deep=True))
    return response
