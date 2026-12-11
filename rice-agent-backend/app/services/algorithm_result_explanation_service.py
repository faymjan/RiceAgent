from __future__ import annotations

import json
import re
import time
from typing import Any

from app.core.config import settings
from app.llm import client as llm_client
from app.schemas.agricultural_routing import (
    AgriculturalRoutingRequest,
    AgriculturalRoutingResponse,
    LiveResultExplanationAudit,
)
from app.services.multispectral_diagnostic_isolation_service import (
    filter_artifacts_for_algorithm,
    sanitize_for_algorithm,
)


EXCLUDED_DATA = [
    "raw_raster_or_geotiff",
    "raw_algorithm_response",
    "windows_or_service_local_paths",
    "artifact_download_urls",
    "database_dsn",
    "authorization_headers",
    "configured_secrets",
    "unrelated_farm_field_records",
    "full_json_registry",
]
_DROP_KEY_TOKENS = (
    "path",
    "url",
    "uri",
    "download",
    "storage",
    "raw",
    "authorization",
    "secret",
    "token",
    "dsn",
)
_UNSAFE_RESPONSE = re.compile(
    r"(?i)(?:[A-Z]:[\\/]|https?://|authorization\s*:|postgres(?:ql)?://|api[_-]?key)"
)
_NUMBER_TOKEN = re.compile(r"(?<![A-Za-z0-9_])\d+(?:\.\d+)?")
_OUTBOUND_URL = re.compile(r"(?i)https?://[^\s\"'<>]+")
_OUTBOUND_WINDOWS_PATH = re.compile(r"(?i)(?<![A-Za-z0-9_])(?:[A-Z]:[\\/])[^\r\n\t\"'<>|]*")


def _safe_key(key: object) -> bool:
    lower = str(key).strip().lower()
    return bool(lower) and not any(token in lower for token in _DROP_KEY_TOKENS)


def _bounded_value(value: Any, *, depth: int = 0) -> Any:
    if depth >= 4:
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        bounded = _OUTBOUND_URL.sub("[EXCLUDED_URL]", value[:500])
        return _OUTBOUND_WINDOWS_PATH.sub("[EXCLUDED_LOCAL_PATH]", bounded)
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, child in list(value.items())[:40]:
            if not _safe_key(key):
                continue
            bounded = _bounded_value(child, depth=depth + 1)
            if bounded is not None:
                result[str(key)] = bounded
        return result
    if isinstance(value, (list, tuple)):
        result = []
        for child in list(value)[:20]:
            bounded = _bounded_value(child, depth=depth + 1)
            if bounded is not None:
                result.append(bounded)
        return result
    return str(value)[:200]


def _artifact_types(artifacts: list[dict[str, Any]]) -> list[str]:
    values: list[str] = []
    for item in artifacts:
        value = str(item.get("artifact_type") or "").strip()
        if value and value not in values:
            values.append(value)
    return values[:12]


def build_minimal_result_payload(response: AgriculturalRoutingResponse) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    for step in response.execution_steps:
        if step.status != "success" or step.execution_mode != "real" or not step.result_id:
            continue
        safe_summary = sanitize_for_algorithm(step.algorithm_key, step.summary)
        safe_artifacts = filter_artifacts_for_algorithm(step.algorithm_key, step.artifacts)
        results.append(
            {
                "algorithm_key": step.algorithm_key,
                "normalized_result_summary": _bounded_value(safe_summary),
                "artifact_types": _artifact_types(safe_artifacts),
                "safety_metadata": {
                    "warnings": _bounded_value(step.warnings),
                    "execution_mode": "real",
                    "scientific_accuracy": "NOT_EVALUATED_BY_THIS_ENGINEERING_E2E",
                },
            }
        )
    return {
        "task_type": response.task_type,
        "results": results,
        "explanation_contract": {
            "source": "authorized_normalized_real_results",
            "preserve_numeric_values": True,
            "model_must_not_add_numeric_values": True,
            "fertilizer_display_unit": "kg/mu",
            "fertilizer_rate_semantics": "fertilizer_product",
            "remote_sensing_is_not_causal_diagnosis": True,
            "unverified_multispectral_nitrogen_diagnostics_excluded": True,
            "phenology_scientific_accuracy": "EXTERNAL_PROVIDER_OWNED",
        },
    }


def _messages(payload: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "你只解释服务端提供的已授权真实算法结果摘要。输出简洁中文说明，不得新增、换算、平均、"
                "修正或猜测任何数值和日期；不要在解释中重复任何阿拉伯数字，精确事实由服务端另行展示。"
                "不得给出可直接执行的施肥命令，不得把遥感表述为确定因果诊断，不得把工程验证表述为"
                "农业科学精度验证。生育期算法的维护和科学验证责任属于外部提供方。不得输出路径、URL、"
                "凭据、内部服务信息或未提供的上下文。"
            ),
        },
        {
            "role": "user",
            "content": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        },
    ]


def _result_facts(response: AgriculturalRoutingResponse) -> str:
    lines = ["## 真实结果事实"]
    for step in response.execution_steps:
        if step.status != "success" or not step.result_id:
            continue
        summary = sanitize_for_algorithm(step.algorithm_key, step.summary) or {}
        lines.append(f"- {step.algorithm_key}：result_id={step.result_id}，execution_mode=real。")
        if step.algorithm_key == "phenology":
            dates = summary.get("phenology_dates")
            if isinstance(dates, dict) and dates:
                rendered = "；".join(f"{key}={value}" for key, value in dates.items() if value)
                if rendered:
                    lines.append(f"  生育期预测：{rendered}。")
            lines.append("  科学精度由外部提供方负责，本项目仅验证服务与 Agent 工程接入。")
        elif step.algorithm_key in {
            "rgb_fertilization",
            "multispectral_fertilization",
            "satellite_fertilization",
        }:
            average = summary.get("average_rate_kg_per_mu")
            levels = summary.get("fertilization_levels_kg_per_mu") or summary.get("fertilization_levels")
            if average is not None:
                lines.append(f"  商品肥平均处方量：{average} kg/亩。")
            if isinstance(levels, list) and levels:
                lines.append("  商品肥分级处方量：" + "、".join(str(value) for value in levels) + " kg/亩。")
            if summary.get("dose_control_mode") == "USER_RANGE":
                lines.append("  本结果采用用户自定义最终施肥范围，但空间分区与排序仍由算法生成。")
            lines.append("  数值口径为商品肥，不是纯氮；处方结果仍需人工复核，不代表已执行施肥。")
        artifact_types = _artifact_types(filter_artifacts_for_algorithm(step.algorithm_key, step.artifacts))
        if artifact_types:
            lines.append("  已登记产物类型：" + "、".join(artifact_types) + "。")
    return "\n".join(lines)


def explain_successful_execution(
    response: AgriculturalRoutingResponse,
    request: AgriculturalRoutingRequest,
    *,
    fallback_answer: str,
) -> tuple[str, LiveResultExplanationAudit]:
    payload = build_minimal_result_payload(response)
    if not payload["results"]:
        return fallback_answer, LiveResultExplanationAudit(status="not_applicable")
    if not request.allow_live_result_explanation:
        return fallback_answer, LiveResultExplanationAudit(
            status="blocked_on_authorization",
            provider=settings.llm_provider,
            model=settings.openai_model,
            api_surface="chat.completions",
            excluded_data=EXCLUDED_DATA,
        )

    messages = _messages(payload)
    inspection = llm_client.inspect_outbound_messages(messages)
    started = time.perf_counter()
    try:
        result = llm_client.chat_with_metadata(messages, temperature=0, max_tokens=900)
        explanation = result.content.strip()
        if not explanation:
            raise ValueError("empty_result_explanation")
        if _UNSAFE_RESPONSE.search(explanation):
            raise ValueError("unsafe_result_explanation_content")
        authorized_numbers = set(_NUMBER_TOKEN.findall(messages[1]["content"]))
        response_numbers = set(_NUMBER_TOKEN.findall(explanation))
        if response_numbers - authorized_numbers:
            raise ValueError("result_explanation_added_numeric_value")
        answer = (
            _result_facts(response)
            + "\n\n## DeepSeek 解释\n"
            + explanation
            + "\n\n以上为工程结果解释，不是农业科学精度结论，也不会自动写入或执行农事作业。"
        )
        return answer, LiveResultExplanationAudit(
            status="success",
            provider=settings.llm_provider,
            model=settings.openai_model,
            api_surface="chat.completions",
            latency_ms=int((time.perf_counter() - started) * 1000),
            input_tokens=int(getattr(result, "input_tokens", 0) or 0),
            output_tokens=int(getattr(result, "output_tokens", 0) or 0),
            total_tokens=int(getattr(result, "tokens", 0) or 0),
            attempts=int(getattr(result, "attempts", 1) or 1),
            retry_count=max(0, int(getattr(result, "attempts", 1) or 1) - 1),
            response_status=getattr(result, "response_status", 200),
            outbound_payload_sha256=inspection.content_sha256,
            outbound_content_chars=inspection.content_chars,
            redaction_counts=inspection.redaction_counts,
            excluded_data=EXCLUDED_DATA,
        )
    except Exception as exc:
        return fallback_answer, LiveResultExplanationAudit(
            status="failed",
            provider=settings.llm_provider,
            model=settings.openai_model,
            api_surface="chat.completions",
            latency_ms=int((time.perf_counter() - started) * 1000),
            attempts=int(getattr(exc, "attempts", 0) or 0),
            retry_count=max(0, int(getattr(exc, "attempts", 0) or 0) - 1),
            response_status=getattr(exc, "status_code", None),
            error_type=str(getattr(exc, "error_type", exc.__class__.__name__)),
            outbound_payload_sha256=inspection.content_sha256,
            outbound_content_chars=inspection.content_chars,
            redaction_counts=inspection.redaction_counts,
            excluded_data=EXCLUDED_DATA,
        )
