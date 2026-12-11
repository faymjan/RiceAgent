from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

from fastapi import HTTPException

from app.schemas.agent_context import (
    AgentContextAlgorithmResult,
    AgentContextAlgorithmResults,
    AgentContextAlgorithmTask,
    AgentContextFarm,
    AgentContextField,
    AgentContextImagery,
    AgentContextImageryAsset,
    AgentContextPackResponse,
    AgentContextScope,
    AgentContextSoil,
    AgentContextVariety,
    AgentGuardrails,
)
from app.services.auth_context_service import CurrentUserContext
from app.services.algorithm_scientific_validity_service import assess_result


AgentContextMode = Literal["general", "farm"]
AgentContextFocus = Literal["farm_overview", "field", "multi_field", "asset", "algorithm_task"]
AnswerMode = Literal["intelligent_qa", "cultivation_plan", "topdressing", "knowledge_search"]


@dataclass(frozen=True)
class ResolvedAnswerContext:
    context_mode: AgentContextMode
    context_focus: AgentContextFocus | None
    answer_mode: AnswerMode
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    asset_id: str | None = None
    algorithm_task_id: str | None = None
    prompt_context: str = ""
    answer_scope: str = "general"
    region: str | None = None
    season: str | None = None
    variety_id: str | None = None
    algorithm_context: dict[str, Any] | None = None
    soil_summary: dict[str, Any] | None = None


@dataclass(frozen=True)
class SafeAnswerContext:
    context_pack: AgentContextPackResponse
    prompt_context: str
    context_scope: str
    context_guardrails: dict[str, Any]
    context_unavailable_sections: list[str]
    algorithm_context: dict[str, Any] | None = None
    soil_summary: dict[str, Any] | None = None


def _first_text(*values: object) -> str | None:
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _get(obj: object, key: str) -> object | None:
    if isinstance(obj, dict):
        return obj.get(key)
    return getattr(obj, key, None)


def _current_org_id(org_id: str | None) -> str:
    from app.services import data_scope_service

    return org_id or data_scope_service.MVP_DEFAULT_ORG_ID


def _find_by_id(items: list[object], key: str, value: str | None) -> object | None:
    if not value:
        return None
    for item in items:
        if str(_get(item, key) or "") == value:
            return item
    return None


def _as_string_list(value: object) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if item not in (None, "")]
    if isinstance(value, str) and value:
        return [value]
    return []


def _as_bool(value: object, *, default: bool = False) -> bool:
    if value is None:
        return default
    return bool(value)


def _compact_mapping(value: object, *, limit: int = 8) -> dict[str, object] | None:
    if not isinstance(value, dict):
        return None

    result: dict[str, object] = {}
    for key, item in value.items():
        if len(result) >= limit:
            break
        if item in (None, ""):
            continue
        if isinstance(item, (str, int, float, bool)):
            result[str(key)] = item
        elif isinstance(item, list):
            result[str(key)] = f"{len(item)} items"
        elif isinstance(item, dict):
            result[str(key)] = f"{len(item)} fields"
    return result or None


_SENSITIVE_RESULT_KEYS = {
    "storage_uri",
    "storage_path",
    "boundary_path",
    "download_url",
    "raw_download_url",
    "internal_base_url",
    "local_path",
    "metadata_path",
}


def _public_result_summary(value: object) -> object | None:
    if not isinstance(value, dict):
        return value if value not in (None, "") else None
    public: dict[str, object] = {}
    for key, item in value.items():
        key_text = str(key)
        lower = key_text.lower()
        if lower in _SENSITIVE_RESULT_KEYS or lower.endswith("_path") or lower.endswith("_url"):
            continue
        if isinstance(item, str) and ("127.0.0.1" in item or "localhost" in item):
            continue
        public[key_text] = item
    return public or None


def _pending_result_summary_from_task(task: object) -> object | None:
    candidates: list[object] = []
    for payload in (_get(task, "raw_progress_json"), _get(task, "raw_request_json")):
        if isinstance(payload, dict):
            candidates.extend([
                payload.get("result_summary"),
                payload.get("result_summary_json"),
                payload.get("summary"),
            ])
            result_payload = payload.get("result")
            if isinstance(result_payload, dict):
                candidates.extend([
                    result_payload.get("result_summary"),
                    result_payload.get("result_summary_json"),
                    result_payload.get("summary"),
                ])
    for candidate in candidates:
        public = _public_result_summary(candidate)
        if public not in (None, "", {}):
            return public
    return None


def _unique_tasks(tasks: list[object]) -> list[object]:
    seen: set[str] = set()
    unique: list[object] = []
    for task in tasks:
        task_id = str(_get(task, "task_id") or "")
        if not task_id or task_id in seen:
            continue
        seen.add(task_id)
        unique.append(task)
    return unique


def _select_context_task(tasks: list[object]) -> object | None:
    if not tasks:
        return None
    for task in tasks:
        if _is_completed_task_status(_get(task, "status")) and bool(_get(task, "has_result")):
            return task
    for task in tasks:
        if _is_completed_task_status(_get(task, "status")):
            return task
    return tasks[0]


def _is_completed_task_status(value: object) -> bool:
    return str(value or "").strip().lower() in {
        "success",
        "succeeded",
        "done",
        "complete",
        "completed",
        "finished",
        "result_ingested",
    }


def _algorithm_result_summary_from_task(
    task: object,
    *,
    org_id: str | None,
    current_user: CurrentUserContext | None = None,
) -> dict[str, Any] | None:
    from app.services import algorithm_results_service, data_scope_service

    task_id = _first_text(_get(task, "task_id"))
    if not task_id:
        return None
    if current_user:
        data_scope_service.ensure_algorithm_task_access_for_user(current_user, task)
    else:
        data_scope_service.ensure_algorithm_task_access(task, _current_org_id(org_id))

    algorithm_id = _first_text(_get(task, "algorithm_id"))
    status = _first_text(_get(task, "status"), "unknown") or "unknown"
    summary: dict[str, Any] = {
        "latest_task_id": task_id,
        "algorithm_id": algorithm_id,
        "status": status,
        "finished_at": _first_text(_get(task, "finished_at")),
        "has_result": False,
        "has_trusted_result": False,
        "result_id": None,
        "trusted_result_id": None,
        "result_summary": None,
        "result_detail_path": None,
        "result_detail_link": None,
        "metrics": None,
        "warnings": [],
        "risk_tags": [],
        "limitations": _as_string_list(_get(task, "limitations")),
        "blocked_actions": _as_string_list(_get(task, "blocked_actions")),
        "result_files_count": 0,
        "numeric_result_allowed": bool(_get(task, "numeric_result_allowed")),
        "review_required": _as_bool(_get(task, "review_required"), default=True),
        "message": _first_text(_get(task, "message")),
        "error_message": _first_text(_get(task, "error_message")),
    }

    pending_result_summary = _pending_result_summary_from_task(task)
    if status == "error":
        summary["numeric_result_allowed"] = False
        return summary
    if not _is_completed_task_status(status):
        summary["numeric_result_allowed"] = False
        summary["message"] = summary["message"] or "task not finished"
        return summary

    try:
        response = algorithm_results_service.get_task_result(
            task_id,
            org_id=_current_org_id(org_id),
            current_user=current_user,
        )
    except Exception:
        summary["message"] = "result unavailable"
        summary["numeric_result_allowed"] = False
        return summary

    result = _get(response, "result")
    summary["status"] = _first_text(_get(response, "status"), status) or status
    summary["message"] = _first_text(_get(response, "message"), summary.get("message"))
    summary["numeric_result_allowed"] = bool(_get(response, "numeric_result_allowed"))
    summary["review_required"] = _as_bool(_get(response, "review_required"), default=bool(summary.get("review_required", True)))
    result_files = _get(response, "result_files")
    summary["result_files_count"] = len(result_files) if isinstance(result_files, list) else 0

    if not result:
        if pending_result_summary is not None:
            summary["has_result"] = True
            summary["has_trusted_result"] = False
            summary["result_summary"] = pending_result_summary
            summary["numeric_result_allowed"] = False
            summary["review_required"] = True
            limitations = _as_string_list(summary.get("limitations"))
            if "结果尚未登记为可信业务结果" not in limitations:
                summary["limitations"] = [*limitations, "结果尚未登记为可信业务结果"]
            blocked_actions = _as_string_list(summary.get("blocked_actions"))
            for action in ("apply_fertilizer_directly", "create_fertilizer_record_directly"):
                if action not in blocked_actions:
                    blocked_actions.append(action)
            summary["blocked_actions"] = blocked_actions
            summary["message"] = "pending review result summary"
        return summary

    metrics = _compact_mapping(_get(result, "metrics_json"))
    result_limitations = (
        _as_string_list(_get(result, "limitations"))
        or _as_string_list(_get(result, "limitations_json"))
        or _as_string_list(_get(result, "warnings_json"))
    )
    result_blocked_actions = (
        _as_string_list(_get(result, "blocked_actions"))
        or _as_string_list(_get(result, "blocked_actions_json"))
        or _as_string_list(_get(result, "risk_tags_json"))
    )
    summary.update(
        {
            "has_result": True,
            "has_trusted_result": bool(_first_text(_get(result, "id"))),
            "result_id": _first_text(_get(result, "id")),
            "trusted_result_id": _first_text(_get(result, "id")),
            "status": _first_text(_get(result, "status"), summary["status"]) or summary["status"],
            "result_summary": _public_result_summary(_get(result, "result_summary_json")),
            "result_detail_path": f"algorithm-tasks:{task_id}",
            "result_detail_link": f"algorithm-tasks:{task_id}",
            "metrics": metrics,
            "warnings": _as_string_list(_get(result, "warnings_json")),
            "risk_tags": _as_string_list(_get(result, "risk_tags_json")),
            "limitations": result_limitations,
            "blocked_actions": result_blocked_actions,
            "numeric_result_allowed": bool(_get(result, "numeric_result_allowed")),
            "review_required": _as_bool(_get(result, "review_required"), default=bool(summary.get("review_required", True))),
        }
    )
    return summary


def _resolve_algorithm_context(
    *,
    focus: AgentContextFocus,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    asset_id: str | None,
    algorithm_task_id: str | None,
    org_id: str | None,
    current_user: CurrentUserContext | None = None,
) -> dict[str, Any] | None:
    from app.services import algorithm_registry_service

    tasks: list[object] = []

    if algorithm_task_id:
        task = algorithm_registry_service.get_task(
            algorithm_task_id,
            refresh=False,
            org_id=_current_org_id(org_id),
            current_user=current_user,
        )
        from app.services import data_scope_service

        data_scope_service.ensure_algorithm_task_in_context(
            task,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
        )
        tasks.append(task)

    def add_tasks(**filters: str | None) -> None:
        clean_filters = {key: value for key, value in filters.items() if value}
        if not clean_filters:
            return
        try:
            response = algorithm_registry_service.list_tasks(
                **clean_filters,
                org_id=_current_org_id(org_id),
                current_user=current_user,
                limit=20,
            )
        except HTTPException:
            return
        except Exception:
            return
        tasks.extend(list(response.items))

    if focus == "farm_overview":
        add_tasks(farm_id=farm_id)
    else:
        add_tasks(asset_id=asset_id)
        add_tasks(field_id=field_id, season_id=season_id)
        add_tasks(field_id=field_id)
        add_tasks(season_id=season_id)
        add_tasks(farm_id=farm_id)

    task = _select_context_task(_unique_tasks(tasks))
    if not task:
        return None

    result_summary = _algorithm_result_summary_from_task(
        task,
        org_id=org_id,
        current_user=current_user,
    )
    if not result_summary:
        return None
    return {"algorithm_result_summary": result_summary}


def _format_algorithm_context_prompt(algorithm_context: dict[str, Any] | None) -> str:
    if not algorithm_context:
        return ""
    summary = algorithm_context.get("algorithm_result_summary")
    if not isinstance(summary, dict):
        return ""

    lines = [
        "\n\n【本地算法结果摘要】",
        "- 以下信息只来自本地 Algorithm Task / Result Registry；它是算法辅助诊断摘要，不是最终农事处方。",
        f"- 最近任务：{summary.get('latest_task_id') or '未登记'}；算法：{summary.get('algorithm_id') or '未登记'}；状态：{summary.get('status') or '未知'}。",
    ]
    if summary.get("finished_at"):
        lines.append(f"- 完成时间：{summary['finished_at']}。")
    if summary.get("has_result"):
        if summary.get("result_summary") is not None:
            lines.append(
                "- result_summary："
                + json.dumps(summary["result_summary"], ensure_ascii=False, default=str)
            )
        if summary.get("metrics"):
            lines.append(
                "- metrics/stats："
                + json.dumps(summary["metrics"], ensure_ascii=False, default=str)
            )
        lines.append(f"- 结果文件数量：{summary.get('result_files_count', 0)}。")
    elif summary.get("status") == "error":
        lines.append(f"- 算法任务失败：{summary.get('error_message') or summary.get('message') or '未登记错误信息'}。")
    else:
        lines.append(f"- 暂无结构化算法结果：{summary.get('message') or 'result=null'}。")

    warnings = _as_string_list(summary.get("warnings"))
    risk_tags = _as_string_list(summary.get("risk_tags"))
    if warnings:
        lines.append("- 算法 warnings：" + "；".join(warnings[:6]) + "。")
    if risk_tags:
        lines.append("- 算法 risk_tags：" + "、".join(risk_tags[:6]) + "。")
    limitations = _as_string_list(summary.get("limitations"))
    blocked_actions = _as_string_list(summary.get("blocked_actions"))
    if limitations:
        lines.append("- limitations：" + "；".join(limitations[:6]) + "。")
    if blocked_actions:
        lines.append("- blocked_actions：" + "、".join(blocked_actions[:6]) + "。")
    if summary.get("numeric_result_allowed") is False:
        lines.append(
            "- numeric_result_allowed=false：结果可用于辅助判断，但不能直接作为可执行施肥量；"
            "禁止输出新增 kg/亩、kg/ha 等处方量，必须结合田间调查、SPAD、土壤检测、历史施肥记录和当地农技规程复核。"
        )
    else:
        lines.append("- 即使 numeric_result_allowed=true，也应说明需结合田间调查和当地农技规程复核。")
    return "\n".join(lines)


def _resolve_soil_summary(
    farm_id: str | None,
    field_id: str | None = None,
    org_id: str | None = None,
    current_user: CurrentUserContext | None = None,
) -> dict[str, Any] | None:
    if not farm_id:
        return None
    try:
        from app.db.session import get_session_factory
        from app.services import data_scope_service, soil_service

        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            current_org_id = _current_org_id(org_id)
            if field_id:
                if current_user:
                    field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
                else:
                    field = data_scope_service.ensure_field_access(db, field_id, current_org_id)
                data_scope_service.ensure_farm_access(db, farm_id, current_org_id)
                data_scope_service.ensure_field_in_farm(field, farm_id)
            elif current_user:
                data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
            else:
                data_scope_service.ensure_farm_access(db, farm_id, current_org_id)
            summary = soil_service.get_soil_summary(db, farm_id, field_id=field_id, org_id=current_org_id)
    except HTTPException:
        raise
    except Exception:
        return None
    if summary.sample_count <= 0:
        return None
    return summary.model_dump()


def _format_soil_context_prompt(soil_summary: dict[str, Any] | None) -> str:
    if not soil_summary:
        return ""
    metrics = soil_summary.get("metrics_summary")
    if not isinstance(metrics, dict):
        metrics = {}

    def mean_label(key: str) -> str:
        item = metrics.get(key)
        if not isinstance(item, dict) or item.get("mean") is None:
            return "暂无"
        unit = item.get("unit") or ""
        return f"{item['mean']}{unit}"

    scope = "田块级" if soil_summary.get("field_id") else "农场级"
    return (
        f"\n\n【本地土壤检测摘要（{scope}）】\n"
        "- 以下信息来自 rice_agent_platform 平台业务库的真实土壤采样点摘要，仅用于辅助判断，不是施肥处方。\n"
        f"- 采样点数量：{soil_summary.get('sample_count', 0)}；"
        f"已匹配田块：{soil_summary.get('matched_count', 0)}；"
        f"未匹配：{soil_summary.get('unmatched_count', 0)}；"
        f"需复核：{soil_summary.get('ambiguous_count', 0)}。\n"
        f"- pH 平均值：{mean_label('ph')}；有机质平均值：{mean_label('organic_matter_g_kg')}；"
        f"碱解氮平均值：{mean_label('alkali_hydrolyzable_n_mg_kg')}；"
        f"有效磷平均值：{mean_label('available_p_mg_kg')}；速效钾平均值：{mean_label('available_k_mg_kg')}。\n"
        "- 土壤摘要需结合田间调查、SPAD/叶色、历史施肥记录和当地农技规程复核；"
        "不得据此直接输出新增 kg/亩、kg/ha 等可执行施肥量。"
    )


def _get_platform_farm(
    farm_id: str | None,
    org_id: str | None,
    *,
    current_user: CurrentUserContext | None = None,
    require_assignment: bool = True,
) -> dict[str, Any]:
    from app.db.session import get_session_factory
    from app.services import data_scope_service

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        if current_user and require_assignment:
            farm = data_scope_service.ensure_farm_access_for_user(db, current_user, farm_id)
        else:
            farm = data_scope_service.ensure_farm_access(db, farm_id, _current_org_id(org_id))
        return {
            "farm_id": farm.id,
            "farm_name": farm.name,
            "province": farm.province,
            "city": farm.city,
            "district": farm.district,
            "address": farm.address,
            "centroid_lon": farm.centroid_lon,
            "centroid_lat": farm.centroid_lat,
        }


def _get_platform_field(
    field_id: str | None,
    org_id: str | None,
    *,
    current_user: CurrentUserContext | None = None,
) -> object | None:
    if not field_id:
        return None
    from app.db.session import get_session_factory
    from app.services import data_scope_service, field_service

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        if current_user:
            field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id)
        else:
            field = data_scope_service.ensure_field_access(db, field_id, _current_org_id(org_id))
        return field_service.field_to_list_item(field)


def _get_platform_season(
    season_id: str | None,
    *,
    org_id: str | None,
    farm_id: str,
    field_id: str | None = None,
    current_user: CurrentUserContext | None = None,
) -> dict[str, Any] | None:
    if not season_id:
        return None
    from app.db.session import get_session_factory
    from app.services import data_scope_service

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        if current_user:
            season = data_scope_service.ensure_season_access_for_user(
                db,
                current_user,
                season_id,
                farm_id=farm_id,
                field_id=field_id,
            )
        else:
            season = data_scope_service.ensure_season_access(db, season_id, _current_org_id(org_id))
            data_scope_service.ensure_season_in_scope(season, farm_id=farm_id, field_id=field_id)
        return {
            "season_id": season.id,
            "farm_id": season.farm_id,
            "field_id": season.field_id,
            "year": season.year,
            "crop": season.crop,
            "season_name": season.season_name,
            "variety_name": season.variety_name,
            "cultivation_method": season.cultivation_method,
            "sowing_date": season.sowing_date.isoformat() if season.sowing_date else None,
            "transplanting_date": season.transplanting_date.isoformat() if season.transplanting_date else None,
            "status": season.status,
        }


def _assignment_state(current_user: CurrentUserContext) -> str:
    state = _first_text(_get(current_user, "assignment_state"))
    if state:
        return state
    scope_summary = _get(current_user, "scope_summary")
    if _get(scope_summary, "farm_scope") == "all_in_org":
        return "org_wide"
    if _get(current_user, "role") == "platform_admin":
        return "platform_current_org"
    return "assigned" if _get(scope_summary, "chat_context_scope") == "assigned_context" else "none"


def _scope_level(
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
) -> str:
    if season_id:
        return "season"
    if field_id:
        return "field"
    if farm_id:
        return "farm"
    return "general"


def _region_from_farm(farm: object | None) -> str | None:
    if not farm:
        return None
    parts = [
        _first_text(_get(farm, "province")),
        _first_text(_get(farm, "city")),
        _first_text(_get(farm, "district")),
    ]
    text = "".join(part for part in parts if part)
    return text or _first_text(_get(farm, "address"))


def _safe_metric_mean(summary: dict[str, Any], key: str) -> float | None:
    metrics = summary.get("metrics_summary")
    item = metrics.get(key) if isinstance(metrics, dict) else None
    value = item.get("mean") if isinstance(item, dict) else _get(item, "mean")
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _safe_result_file_summary(file_record: object) -> dict[str, Any]:
    return {
        "file_id": _first_text(_get(file_record, "file_id"), _get(file_record, "id")),
        "file_type": _first_text(_get(file_record, "file_type")),
        "file_name": _first_text(_get(file_record, "file_name")),
        "size_bytes": _get(file_record, "size_bytes") or _get(file_record, "file_size"),
        "checksum": _first_text(_get(file_record, "checksum")),
        "availability": _first_text(_get(file_record, "availability"), _get(file_record, "status"), "unknown"),
        "proxy_download_url": _first_text(_get(file_record, "proxy_download_url")),
    }


def _validate_context_scope(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
) -> tuple[object | None, object | None, object | None, list[str]]:
    from app.db.session import get_session_factory
    from app.services import data_scope_service

    warnings: list[str] = []
    if not any([farm_id, field_id, season_id]):
        return None, None, None, warnings

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        field = data_scope_service.ensure_field_access_for_user(db, current_user, field_id) if field_id else None
        resolved_farm_id = farm_id or _first_text(_get(field, "farm_id"))
        if field and resolved_farm_id:
            farm = data_scope_service.ensure_farm_access(db, resolved_farm_id, current_user.org_id)
        else:
            farm = (
                data_scope_service.ensure_farm_access_for_user(db, current_user, resolved_farm_id)
                if resolved_farm_id
                else None
            )
        if field and farm:
            data_scope_service.ensure_field_in_farm(field, str(_get(farm, "id")))
        season = None
        if season_id:
            season = data_scope_service.ensure_season_access_for_user(
                db,
                current_user,
                season_id,
                farm_id=_first_text(_get(farm, "id")),
                field_id=field_id,
            )
            if farm is None:
                farm = data_scope_service.ensure_farm_access_for_user(
                    db,
                    current_user,
                    str(_get(season, "farm_id")),
                )
            if field is None and _get(season, "field_id"):
                field = data_scope_service.ensure_field_access_for_user(
                    db,
                    current_user,
                    str(_get(season, "field_id")),
                )
            warnings.append("season_scope_uses_current_available_farm_field_validation")
        return farm, field, season, warnings


def _build_farm_pack(farm: object | None) -> AgentContextFarm | None:
    if not farm:
        return None
    return AgentContextFarm(
        farm_id=_first_text(_get(farm, "id")),
        farm_name=_first_text(_get(farm, "name")),
        region=_region_from_farm(farm),
        area_mu=None,
    )


def _build_field_pack(field: object | None, soil_summary: dict[str, Any] | None) -> AgentContextField | None:
    if not field:
        return None
    return AgentContextField(
        field_id=_first_text(_get(field, "id")),
        field_name=_first_text(_get(field, "name")),
        area_mu=_get(field, "area_mu"),
        crop="rice",
        soil_summary=soil_summary or {},
    )


def _build_soil_pack(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None,
    field_id: str | None,
    include_soil: bool,
) -> AgentContextSoil | None:
    if not include_soil:
        return None
    warnings: list[str] = []
    if not farm_id:
        return AgentContextSoil(
            available=False,
            key_indicators={
                "ph": None,
                "organic_matter": None,
                "available_n": None,
                "available_p": None,
                "available_k": None,
            },
            warnings=["farm_id_required_for_soil_context"],
        )

    from app.db.models import SoilSamplePoint
    from app.db.session import get_session_factory
    from app.services import soil_service
    from sqlalchemy import select

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        summary = soil_service.get_soil_summary(db, farm_id, field_id=field_id, org_id=current_user.org_id)
        query = select(SoilSamplePoint.sampled_at).where(
            SoilSamplePoint.org_id == current_user.org_id,
            SoilSamplePoint.farm_id == farm_id,
        )
        if field_id:
            query = query.where(SoilSamplePoint.field_id == field_id)
        sampled_at_values = [value for value in db.scalars(query) if value is not None]

    summary_data = summary.model_dump()
    sample_count = int(summary_data.get("sample_count") or 0)
    if sample_count == 0:
        warnings.append("soil_samples_missing")
    elif sample_count == 1:
        warnings.append("soil_trend_requires_at_least_two_samples")
    latest_sampled_at = max(sampled_at_values).isoformat() if sampled_at_values else None
    return AgentContextSoil(
        available=sample_count > 0,
        latest_sampled_at=latest_sampled_at,
        sample_count=sample_count,
        key_indicators={
            "ph": _safe_metric_mean(summary_data, "ph"),
            "organic_matter": _safe_metric_mean(summary_data, "organic_matter_g_kg"),
            "available_n": _safe_metric_mean(summary_data, "alkali_hydrolyzable_n_mg_kg"),
            "available_p": _safe_metric_mean(summary_data, "available_p_mg_kg"),
            "available_k": _safe_metric_mean(summary_data, "available_k_mg_kg"),
        },
        trend_ready=sample_count >= 2,
        warnings=warnings,
    )


def _build_imagery_pack(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    include_imagery: bool,
) -> AgentContextImagery | None:
    if not include_imagery:
        return None
    if not any([farm_id, field_id, season_id]):
        return AgentContextImagery(
            available=False,
            warnings=["farm_or_field_required_for_imagery_context"],
        )

    from app.db.session import get_session_factory
    from app.services import imagery_service

    with get_session_factory()() as db:
        assets = imagery_service.list_assets_for_user(
            current_user,
            db,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            sort="capture_date_desc",
        )
    warnings: list[str] = []
    public_assets: list[AgentContextImageryAsset] = []
    for asset in assets[:8]:
        capture_date = _first_text(_get(asset, "capture_date"))
        if not capture_date:
            warnings.append(f"missing_capture_date:{_first_text(_get(asset, 'asset_id'))}")
        public_assets.append(
            AgentContextImageryAsset(
                asset_id=str(_get(asset, "asset_id")),
                capture_date=capture_date,
                sensor_type=_first_text(_get(asset, "sensor_type")),
                farm_id=_first_text(_get(asset, "farm_id")),
                field_id=_first_text(_get(asset, "field_id")),
                season_id=_first_text(_get(asset, "season_id")),
                has_algorithm_task=bool(_get(asset, "has_algorithm_task")),
                has_result=bool(_get(asset, "has_result")),
                result_id=_first_text(_get(asset, "result_id")) if _get(asset, "has_result") else None,
            )
        )
    capture_dates = [asset.capture_date for asset in public_assets if asset.capture_date]
    return AgentContextImagery(
        available=bool(public_assets),
        latest_capture_date=max(capture_dates) if capture_dates else None,
        asset_count=len(assets),
        latest_assets=public_assets,
        warnings=warnings,
    )


def _build_algorithm_pack(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    include_algorithm_results: bool,
) -> AgentContextAlgorithmResults | None:
    if not include_algorithm_results:
        return None
    if not any([farm_id, field_id, season_id]):
        return AgentContextAlgorithmResults(
            available=False,
            numeric_result_allowed=False,
            warnings=["farm_or_field_required_for_algorithm_context"],
        )

    from app.services import algorithm_registry_service, algorithm_results_service

    response = algorithm_registry_service.list_tasks(
        org_id=current_user.org_id,
        current_user=current_user,
        farm_id=None if field_id else farm_id,
        field_id=field_id,
        season_id=season_id,
        limit=8,
    )
    tasks: list[AgentContextAlgorithmTask] = []
    results: list[AgentContextAlgorithmResult] = []
    warnings: list[str] = []
    numeric_result_allowed = False

    for task in response.items:
        status = _first_text(_get(task, "status"), "unknown") or "unknown"
        task_warnings: list[str] = []
        result_id: str | None = None
        has_result = False

        if not _is_completed_task_status(status):
            task_warnings.append("task_not_finished_no_result")
        elif not bool(_get(task, "has_result")):
            task_warnings.append("finished_but_result_registry_missing")

        result_response = None
        if _is_completed_task_status(status) and bool(_get(task, "has_result")):
            try:
                result_response = algorithm_results_service.get_task_result(
                    str(_get(task, "task_id")),
                    org_id=current_user.org_id,
                    current_user=current_user,
                )
            except HTTPException:
                raise
            except Exception:
                task_warnings.append("result_registry_unavailable")

        result = _get(result_response, "result") if result_response else None
        result_reusable = False
        if result:
            result_id = _first_text(_get(result, "id"))
            has_result = bool(result_id)
            assessment = assess_result(
                result.model_dump() if hasattr(result, "model_dump") else dict(result)
            )
            result_reusable = assessment.reusable
            if not result_reusable:
                task_warnings.append(assessment.scientific_validity.lower())
            files = [
                _safe_result_file_summary(file_record)
                for file_record in (_get(result_response, "result_files") or [])
            ]
            result_numeric_allowed = bool(_get(result, "numeric_result_allowed")) and result_reusable
            numeric_result_allowed = numeric_result_allowed or result_numeric_allowed
            if result_reusable:
                results.append(
                    AgentContextAlgorithmResult(
                        result_id=str(result_id),
                        task_id=str(_get(result, "task_id")),
                        algorithm_id=_first_text(_get(result, "algorithm_id")),
                        status=_first_text(_get(result, "status"), "finished") or "finished",
                        result_summary=_get(result, "result_summary_json"),
                        metrics=_compact_mapping(_get(result, "metrics_json"), limit=10),
                        warnings=_as_string_list(_get(result, "warnings_json")),
                        risk_tags=_as_string_list(_get(result, "risk_tags_json")),
                        numeric_result_allowed=result_numeric_allowed,
                        review_required=_as_bool(_get(result, "review_required"), default=True),
                        result_files=files,
                    )
                )

        tasks.append(
            AgentContextAlgorithmTask(
                task_id=str(_get(task, "task_id")),
                algorithm_id=_first_text(_get(task, "algorithm_id")),
                status=status,
                farm_id=_first_text(_get(task, "farm_id")),
                field_id=_first_text(_get(task, "field_id")),
                season_id=_first_text(_get(task, "season_id")),
                asset_id=_first_text(_get(task, "asset_id")),
                result_id=result_id if has_result and result_reusable else None,
                has_result=has_result,
                numeric_result_allowed=(
                    bool(_get(task, "numeric_result_allowed"))
                    if has_result and result_reusable
                    else False
                ),
                review_required=_as_bool(_get(task, "review_required"), default=True),
                warnings=task_warnings,
            )
        )

    if not tasks:
        warnings.append("algorithm_tasks_missing")
    if tasks and not results:
        warnings.append("verified_algorithm_result_missing")
    if results and not numeric_result_allowed:
        warnings.append("numeric_result_not_allowed")
    return AgentContextAlgorithmResults(
        available=bool(tasks or results),
        latest_tasks=tasks,
        latest_results=results,
        numeric_result_allowed=numeric_result_allowed,
        warnings=warnings,
    )


def _build_guardrails(
    *,
    algorithm_results: AgentContextAlgorithmResults | None,
    scope_warnings: list[str],
) -> AgentGuardrails:
    has_numeric_result = bool(
        algorithm_results
        and any(result.result_id and result.numeric_result_allowed for result in algorithm_results.latest_results)
    )
    blocked_actions = [
        "no_raw_algorithm_file_url_exposure",
        "no_verified_claim_from_candidate_or_pending_data",
    ]
    warnings = list(scope_warnings)
    if not has_numeric_result:
        blocked_actions.insert(0, "no_numeric_fertilizer_prescription_without_result_id")
        warnings.append("verified_numeric_result_required_for_prescription")
    return AgentGuardrails(
        can_generate_prescription=has_numeric_result,
        requires_result_id_for_numeric_result=True,
        blocked_actions=blocked_actions,
        warnings=warnings,
    )


def build_context_pack(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    variety_id: str | None = None,
    include_soil: bool = True,
    include_imagery: bool = True,
    include_algorithm_results: bool = True,
) -> AgentContextPackResponse:
    farm, field, season, scope_warnings = _validate_context_scope(
        current_user=current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
    )
    resolved_farm_id = _first_text(_get(farm, "id"), farm_id)
    resolved_field_id = _first_text(_get(field, "id"), field_id)
    resolved_season_id = _first_text(_get(season, "id"), season_id)
    unavailable_sections: list[str] = []

    soil = _build_soil_pack(
        current_user=current_user,
        farm_id=resolved_farm_id,
        field_id=resolved_field_id,
        include_soil=include_soil,
    )
    if include_soil and soil and not soil.available:
        unavailable_sections.append("soil")
    imagery = _build_imagery_pack(
        current_user=current_user,
        farm_id=resolved_farm_id,
        field_id=resolved_field_id,
        season_id=resolved_season_id,
        include_imagery=include_imagery,
    )
    if include_imagery and imagery and not imagery.available:
        unavailable_sections.append("imagery")
    algorithm_results = _build_algorithm_pack(
        current_user=current_user,
        farm_id=resolved_farm_id,
        field_id=resolved_field_id,
        season_id=resolved_season_id,
        include_algorithm_results=include_algorithm_results,
    )
    if include_algorithm_results and algorithm_results and not algorithm_results.latest_results:
        unavailable_sections.append("algorithm_results")

    variety = None
    if variety_id:
        from app.services import rice_variety_service

        variety = AgentContextVariety.model_validate(
            rice_variety_service.build_variety_agent_context(
                variety_id=variety_id,
                org_id=current_user.org_id,
            )
        )

    guardrails = _build_guardrails(
        algorithm_results=algorithm_results,
        scope_warnings=scope_warnings,
    )
    if variety and variety.review_status != "APPROVED":
        guardrails.blocked_actions.append("no_unapproved_variety_parameter_as_algorithm_default")
        guardrails.warnings.extend(
            warning for warning in variety.warnings if warning not in guardrails.warnings
        )

    soil_summary = soil.model_dump() if soil else {}
    return AgentContextPackResponse(
        scope=AgentContextScope(
            org_id=current_user.org_id,
            farm_id=resolved_farm_id,
            field_id=resolved_field_id,
            season_id=resolved_season_id,
            scope_level=_scope_level(resolved_farm_id, resolved_field_id, resolved_season_id),
            assignment_state=_assignment_state(current_user),
            warnings=scope_warnings,
        ),
        farm=_build_farm_pack(farm),
        field=_build_field_pack(field, soil_summary if soil else None),
        soil=soil,
        imagery=imagery,
        algorithm_results=algorithm_results,
        variety=variety,
        agent_guardrails=guardrails,
        unavailable_sections=sorted(set(unavailable_sections)),
    )


def _format_pack_value(value: object, fallback: str = "暂无") -> str:
    if value is None or value == "":
        return fallback
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _context_pack_algorithm_context(pack: AgentContextPackResponse) -> dict[str, Any] | None:
    algorithm_results = pack.algorithm_results
    if not algorithm_results:
        return None
    selected_task = algorithm_results.latest_tasks[0] if algorithm_results.latest_tasks else None
    selected_result = algorithm_results.latest_results[0] if algorithm_results.latest_results else None
    if not selected_task and not selected_result:
        return None

    summary = {
        "latest_task_id": selected_task.task_id if selected_task else (selected_result.task_id if selected_result else None),
        "algorithm_id": (
            selected_task.algorithm_id
            if selected_task and selected_task.algorithm_id
            else (selected_result.algorithm_id if selected_result else None)
        ),
        "status": selected_task.status if selected_task else (selected_result.status if selected_result else "unknown"),
        "finished_at": None,
        "has_result": bool(selected_result and selected_result.result_id),
        "has_trusted_result": bool(selected_result and selected_result.result_id),
        "result_id": selected_result.result_id if selected_result else None,
        "trusted_result_id": selected_result.result_id if selected_result else None,
        "result_summary": selected_result.result_summary if selected_result else None,
        "result_detail_path": f"algorithm-tasks:{selected_result.task_id}" if selected_result else None,
        "result_detail_link": f"algorithm-tasks:{selected_result.task_id}" if selected_result else None,
        "metrics": selected_result.metrics if selected_result else None,
        "warnings": list((selected_result.warnings if selected_result else []) or algorithm_results.warnings),
        "risk_tags": list(selected_result.risk_tags if selected_result else []),
        "result_files_count": len(selected_result.result_files) if selected_result else 0,
        "numeric_result_allowed": bool(selected_result.numeric_result_allowed) if selected_result else False,
        "review_required": bool(selected_result.review_required) if selected_result else bool(selected_task.review_required) if selected_task else True,
        "message": None if selected_result else "result_id missing or task not finished",
        "error_message": None,
    }
    return {"algorithm_result_summary": summary}


def _context_pack_soil_summary(pack: AgentContextPackResponse) -> dict[str, Any] | None:
    soil = pack.soil
    if not soil:
        return None
    metrics_summary = {
        "ph": {"mean": soil.key_indicators.get("ph")},
        "organic_matter_g_kg": {"mean": soil.key_indicators.get("organic_matter")},
        "alkali_hydrolyzable_n_mg_kg": {"mean": soil.key_indicators.get("available_n")},
        "available_p_mg_kg": {"mean": soil.key_indicators.get("available_p")},
        "available_k_mg_kg": {"mean": soil.key_indicators.get("available_k")},
    }
    return {
        "farm_id": pack.scope.farm_id or "",
        "field_id": pack.scope.field_id,
        "sample_count": soil.sample_count,
        "matched_count": soil.sample_count,
        "unmatched_count": 0,
        "ambiguous_count": 0,
        "metrics_summary": metrics_summary,
    }


def _format_safe_pack_prompt(pack: AgentContextPackResponse) -> str:
    lines = [
        "\n\n【Agent Safe Context Pack】",
        "- 以下上下文由 backend agent_context_service 生成，已按 data_scope 校验并做白名单摘要；不得当作数据库原始行或算法原始输出。",
        f"- scope_level={_format_pack_value(pack.scope.scope_level, 'general')}；farm_id={_format_pack_value(pack.scope.farm_id)}；field_id={_format_pack_value(pack.scope.field_id)}；season_id={_format_pack_value(pack.scope.season_id)}。",
    ]
    if pack.farm:
        lines.append(
            "- 农场摘要："
            f"farm_name={_format_pack_value(pack.farm.farm_name)}；"
            f"region={_format_pack_value(pack.farm.region)}；"
            f"area_mu={_format_pack_value(pack.farm.area_mu)}。"
        )
    if pack.field:
        lines.append(
            "- 田块摘要："
            f"field_name={_format_pack_value(pack.field.field_name)}；"
            f"crop={_format_pack_value(pack.field.crop)}；"
            f"area_mu={_format_pack_value(pack.field.area_mu)}。"
        )
    if pack.soil:
        indicators = pack.soil.key_indicators
        lines.append(
            "- 土壤摘要："
            f"available={_format_pack_value(pack.soil.available)}；"
            f"sample_count={pack.soil.sample_count}；"
            f"latest_sampled_at={_format_pack_value(pack.soil.latest_sampled_at)}；"
            f"pH={_format_pack_value(indicators.get('ph'))}；"
            f"有机质={_format_pack_value(indicators.get('organic_matter'))}；"
            f"碱解氮={_format_pack_value(indicators.get('available_n'))}；"
            f"有效磷={_format_pack_value(indicators.get('available_p'))}；"
            f"速效钾={_format_pack_value(indicators.get('available_k'))}；"
            f"trend_ready={_format_pack_value(pack.soil.trend_ready)}。"
        )
        if not pack.soil.trend_ready:
            lines.append("- 土壤样本不足两期时，只能说明数据不足，不得编造趋势改善或恶化判断。")
    if pack.imagery:
        lines.append(
            "- 影像摘要："
            f"available={_format_pack_value(pack.imagery.available)}；"
            f"asset_count={pack.imagery.asset_count}；"
            f"latest_capture_date={_format_pack_value(pack.imagery.latest_capture_date)}。"
        )
        for asset in pack.imagery.latest_assets[:5]:
            lines.append(
                "- 影像资产："
                f"asset_id={asset.asset_id}；capture_date={_format_pack_value(asset.capture_date)}；"
                f"sensor_type={_format_pack_value(asset.sensor_type)}；"
                f"has_result={_format_pack_value(asset.has_result)}；result_id={_format_pack_value(asset.result_id)}。"
            )
    if pack.algorithm_results:
        lines.append(
            "- 算法摘要："
            f"available={_format_pack_value(pack.algorithm_results.available)}；"
            f"numeric_result_allowed={_format_pack_value(pack.algorithm_results.numeric_result_allowed)}。"
        )
        for task in pack.algorithm_results.latest_tasks[:5]:
            lines.append(
                "- 算法任务："
                f"task_id={task.task_id}；algorithm_id={_format_pack_value(task.algorithm_id)}；"
                f"status={_format_pack_value(task.status)}；has_result={_format_pack_value(task.has_result)}；"
                f"result_id={_format_pack_value(task.result_id)}；"
                f"numeric_result_allowed={_format_pack_value(task.numeric_result_allowed)}。"
            )
        for result in pack.algorithm_results.latest_results[:3]:
            lines.append(
                "- 算法结果："
                f"result_id={result.result_id}；task_id={result.task_id}；"
                f"algorithm_id={_format_pack_value(result.algorithm_id)}；"
                f"status={_format_pack_value(result.status)}；"
                f"numeric_result_allowed={_format_pack_value(result.numeric_result_allowed)}；"
                f"result_files_count={len(result.result_files)}。"
            )
    if pack.variety:
        lines.append(
            "- 品种候选上下文："
            f"variety_id={pack.variety.variety_id}；canonical_name={pack.variety.canonical_name}；"
            f"review_status={pack.variety.review_status}；source_batch_id={_format_pack_value(pack.variety.source_batch_id)}。"
        )
        if pack.variety.review_status != "APPROVED":
            lines.append(
                "- 品种特征和栽培参数均为未审核候选，仅供人工核对；不得覆盖用户显式输入，"
                "不得转成精确施肥、密度或播期建议，也不得作为算法默认值。"
            )
    guardrails = pack.agent_guardrails
    lines.extend([
        "- Guardrails："
        f"can_generate_prescription={_format_pack_value(guardrails.can_generate_prescription)}；"
        f"requires_result_id_for_numeric_result={_format_pack_value(guardrails.requires_result_id_for_numeric_result)}。",
        "- blocked_actions：" + ("、".join(guardrails.blocked_actions) if guardrails.blocked_actions else "无") + "。",
        "- warnings：" + ("、".join(guardrails.warnings) if guardrails.warnings else "无") + "。",
        "- 没有真实 result_id 时，不得声称已有正式算法结果、处方图或可执行数值处方。",
        "- numeric_result_allowed=false 或 can_generate_prescription=false 时，不得输出施肥量 kg/亩、kg/ha、处方图结论或“可直接按此执行”的表达。",
        "- failed/running/pending/missing-result 任务只能解释为任务状态，不能解释为算法结果。",
        "- candidate 或 review_status=pending 数据不得说成 verified；数据不足时必须说明缺口。",
        "- 不得在回答中展示内部存储路径、边界文件路径、原始或代理下载地址、内部端口或算法服务直连地址。",
    ])
    if pack.unavailable_sections:
        lines.append("- 暂不可用的数据部分：" + "、".join(pack.unavailable_sections) + "。")
    return "\n".join(lines)


def build_safe_context_for_answer(
    *,
    current_user: CurrentUserContext,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
) -> SafeAnswerContext:
    pack = build_context_pack(
        current_user=current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        include_soil=True,
        include_imagery=True,
        include_algorithm_results=True,
    )
    return SafeAnswerContext(
        context_pack=pack,
        prompt_context=_format_safe_pack_prompt(pack),
        context_scope=pack.scope.scope_level,
        context_guardrails={
            "can_generate_prescription": pack.agent_guardrails.can_generate_prescription,
            "requires_result_id_for_numeric_result": pack.agent_guardrails.requires_result_id_for_numeric_result,
            "blocked_actions": list(pack.agent_guardrails.blocked_actions),
            "warnings": list(pack.agent_guardrails.warnings),
        },
        context_unavailable_sections=list(pack.unavailable_sections),
        algorithm_context=_context_pack_algorithm_context(pack),
        soil_summary=_context_pack_soil_summary(pack),
    )


def _answer_mode(value: str | None) -> AnswerMode:
    if value in {"cultivation_plan", "topdressing", "knowledge_search"}:
        return value  # type: ignore[return-value]
    return "intelligent_qa"


def _resolve_mode(
    *,
    context_mode: str | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    asset_id: str | None,
    algorithm_task_id: str | None,
) -> AgentContextMode:
    if context_mode in {"general", "farm"}:
        return context_mode  # type: ignore[return-value]

    # Backward compatibility:
    # older callers did not send context_mode. If they send business context IDs,
    # interpret the request as farm mode; otherwise keep the historical generic
    # rule-aware answer behavior.
    if any([farm_id, field_id, season_id, asset_id, algorithm_task_id]):
        return "farm"
    return "general"


def _resolve_focus(
    *,
    mode: AgentContextMode,
    context_focus: str | None,
    field_id: str | None,
    season_id: str | None,
) -> AgentContextFocus | None:
    if mode == "general":
        return None
    if context_focus:
        return context_focus  # type: ignore[return-value]
    return "field" if field_id or season_id else "farm_overview"


def _infer_scope_from_algorithm_task(
    *,
    algorithm_task_id: str | None,
    org_id: str | None,
    current_user: CurrentUserContext | None,
    farm_id: str | None,
    field_id: str | None,
    season_id: str | None,
    asset_id: str | None,
) -> tuple[str | None, str | None, str | None, str | None]:
    if not algorithm_task_id:
        return farm_id, field_id, season_id, asset_id
    from app.services import algorithm_registry_service

    task = algorithm_registry_service.get_task(
        algorithm_task_id,
        refresh=False,
        org_id=_current_org_id(org_id),
        current_user=current_user,
    )
    return (
        farm_id or _first_text(_get(task, "farm_id")),
        field_id or _first_text(_get(task, "field_id")),
        season_id or _first_text(_get(task, "season_id")),
        asset_id or _first_text(_get(task, "asset_id")),
    )


class GeneralContextResolver:
    def resolve(
        self,
        *,
        answer_mode: AnswerMode,
        region: str | None,
        season: str | None,
        variety_id: str | None,
    ) -> ResolvedAnswerContext:
        prompt_context = (
            "\n\n【上下文模式】\n"
            "- context_mode=general。\n"
            "- 本次为通用农业知识回答，不使用用户私有农场、田块、生育季、影像资产、算法任务或农事记录数据。\n"
            "- 回答只基于通用水稻知识库、规则库、品种参数、栽培规程和通用农业规则。"
        )
        return ResolvedAnswerContext(
            context_mode="general",
            context_focus=None,
            answer_mode=answer_mode,
            prompt_context=prompt_context,
            answer_scope="general",
            region=region,
            season=season,
            variety_id=variety_id,
        )


class FarmContextResolver:
    def resolve(
        self,
        *,
        focus: AgentContextFocus,
        answer_mode: AnswerMode,
        org_id: str | None,
        current_user: CurrentUserContext | None,
        farm_id: str | None,
        field_id: str | None,
        season_id: str | None,
        asset_id: str | None,
        algorithm_task_id: str | None,
        region: str | None,
        season: str | None,
        variety_id: str | None,
    ) -> ResolvedAnswerContext:
        if focus == "field":
            return self._resolve_field(
                answer_mode=answer_mode,
                org_id=org_id,
                current_user=current_user,
                farm_id=farm_id,
                field_id=field_id,
                season_id=season_id,
                asset_id=asset_id,
                algorithm_task_id=algorithm_task_id,
                region=region,
                season=season,
                variety_id=variety_id,
            )
        return self._resolve_farm_overview(
            answer_mode=answer_mode,
            org_id=org_id,
            current_user=current_user,
            farm_id=farm_id,
            focus=focus,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
            algorithm_task_id=algorithm_task_id,
            region=region,
            season=season,
            variety_id=variety_id,
        )

    def _user_kwargs(self, current_user: CurrentUserContext | None) -> dict[str, CurrentUserContext]:
        return {"current_user": current_user} if current_user else {}

    def _resolve_farm_overview(
        self,
        *,
        answer_mode: AnswerMode,
        org_id: str | None,
        current_user: CurrentUserContext | None,
        farm_id: str | None,
        focus: AgentContextFocus,
        field_id: str | None,
        season_id: str | None,
        asset_id: str | None,
        algorithm_task_id: str | None,
        region: str | None,
        season: str | None,
        variety_id: str | None,
    ) -> ResolvedAnswerContext:
        from app.services import algorithm_registry_service, imagery_service

        platform_farm = _get_platform_farm(farm_id, org_id, **self._user_kwargs(current_user))
        if field_id:
            scoped_field = _get_platform_field(field_id, org_id, **self._user_kwargs(current_user))
            if _get(scoped_field, "farm_id") != farm_id:
                raise HTTPException(status_code=403, detail="field is outside requested farm scope")
        if season_id and farm_id:
            _get_platform_season(
                season_id,
                org_id=org_id,
                farm_id=farm_id,
                field_id=field_id,
                **self._user_kwargs(current_user),
            )
        fields = []
        seasons = []
        assets = []
        if farm_id and current_user:
            from app.db.session import get_session_factory

            with get_session_factory()() as db:
                try:
                    fields = imagery_service.list_fields_for_user(
                        current_user,
                        db,
                        farm_id=farm_id,
                    )
                    seasons = imagery_service.list_seasons_for_user(
                        current_user,
                        db,
                        farm_id=farm_id,
                    )
                    assets = imagery_service.list_assets_for_user(
                        current_user,
                        db,
                        farm_id=farm_id,
                    )
                except HTTPException as exc:
                    # The imagery JSON registry is an optional enrichment
                    # source.  The DB-backed Farm/Field/Season tuple above
                    # has already passed authorization and scope validation;
                    # an absent registry mirror must not turn a management
                    # consultation into a synthetic resource-not-found error.
                    if exc.status_code != 404:
                        raise
        task_count = 0
        if farm_id:
            task_count = algorithm_registry_service.list_tasks(
                farm_id=farm_id,
                org_id=_current_org_id(org_id),
                current_user=current_user,
                limit=200,
            ).total

        varieties = sorted({
            str(_get(item, "variety_name"))
            for item in seasons
            if _get(item, "variety_name")
        })
        latest_season = None
        if seasons:
            latest_season = sorted(
                seasons,
                key=lambda item: str(_get(item, "year") or "") + str(_get(item, "created_at") or ""),
                reverse=True,
            )[0]

        farm_name = _first_text(_get(platform_farm, "farm_name"), farm_id, "未指定农场")
        region_name = _first_text(
            region,
            _get(platform_farm, "province"),
            _get(platform_farm, "city"),
            _get(platform_farm, "district"),
            "未登记",
        )
        season_label = _first_text(_get(latest_season, "season_name"), season, "未登记")
        variety_label = "、".join(varieties[:4]) if varieties else _first_text(variety_id, "未登记")
        algorithm_context = _resolve_algorithm_context(
            focus=focus,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
            algorithm_task_id=algorithm_task_id,
            org_id=org_id,
            current_user=current_user,
        )
        soil_summary = _resolve_soil_summary(farm_id, org_id=org_id, current_user=current_user)
        prompt_context = (
            "\n\n【农场级上下文】\n"
            "- context_mode=farm，context_focus=farm_overview。\n"
            f"- 当前农场：{farm_name}（farm_id={farm_id or '未提供'}）。\n"
            f"- 地区：{region_name}。\n"
            f"- 田块数量：{len(fields)}。\n"
            f"- 当前/最近生育季：{season_label}。\n"
            f"- 主要品种：{variety_label}。\n"
            f"- 已登记影像资产数量：{len(assets)}。\n"
            f"- 已登记算法任务数量：{task_count}。\n"
            "- 若农场摘要信息不足，应明确说明“部分农场摘要信息待完善”。\n"
            "- 回答应标记为农场级建议，不把农场级判断直接下钻为具体田块处方。"
        ) + _format_soil_context_prompt(soil_summary) + _format_algorithm_context_prompt(algorithm_context)
        return ResolvedAnswerContext(
            context_mode="farm",
            context_focus=focus,
            answer_mode=answer_mode,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
            algorithm_task_id=algorithm_task_id,
            prompt_context=prompt_context,
            answer_scope="farm_overview",
            region=region_name if region_name != "未登记" else region,
            season=season,
            variety_id=variety_id,
            algorithm_context=algorithm_context,
            soil_summary=soil_summary,
        )

    def _resolve_field(
        self,
        *,
        answer_mode: AnswerMode,
        org_id: str | None,
        current_user: CurrentUserContext | None,
        farm_id: str | None,
        field_id: str | None,
        season_id: str | None,
        asset_id: str | None,
        algorithm_task_id: str | None,
        region: str | None,
        season: str | None,
        variety_id: str | None,
    ) -> ResolvedAnswerContext:
        from app.services import imagery_service

        platform_field = _get_platform_field(field_id, org_id, **self._user_kwargs(current_user))
        if farm_id and _get(platform_field, "farm_id") != farm_id:
            raise HTTPException(status_code=403, detail="field is outside requested farm scope")
        resolved_farm_id = _first_text(farm_id, _get(platform_field, "farm_id"))
        if current_user:
            platform_farm = _get_platform_farm(
                resolved_farm_id,
                org_id,
                current_user=current_user,
                require_assignment=False,
            )
        else:
            platform_farm = _get_platform_farm(resolved_farm_id, org_id)
        all_fields = []
        seasons = []
        if resolved_farm_id and current_user:
            from app.db.session import get_session_factory

            with get_session_factory()() as db:
                try:
                    all_fields = imagery_service.list_fields_for_user(
                        current_user,
                        db,
                        farm_id=resolved_farm_id,
                    )
                    seasons = imagery_service.list_seasons_for_user(
                        current_user,
                        db,
                        farm_id=resolved_farm_id,
                        field_id=field_id,
                    )
                except HTTPException as exc:
                    # Registry records enrich DB-backed context; an absent
                    # mirror is optional and must not override the already
                    # authorized Farm/Field/Season tuple.
                    if exc.status_code != 404:
                        raise
        field = _find_by_id(list(all_fields), "field_id", field_id)
        platform_season = _get_platform_season(
            season_id,
            org_id=org_id,
            farm_id=str(resolved_farm_id),
            field_id=field_id,
            **self._user_kwargs(current_user),
        ) if season_id and resolved_farm_id else None
        selected_season = platform_season or _find_by_id(list(seasons), "season_id", season_id) or (seasons[0] if seasons else None)

        farm_name = _first_text(_get(platform_farm, "farm_name"), resolved_farm_id, "未指定农场")
        field_name = _first_text(_get(field, "field_name"), _get(platform_field, "name"), field_id, "未指定田块")
        region_name = _first_text(
            region,
            _get(platform_farm, "province"),
            _get(platform_farm, "city"),
            _get(platform_farm, "district"),
            "未登记",
        )
        variety_label = _first_text(_get(selected_season, "variety_name"), variety_id, "未登记")
        season_label = _first_text(_get(selected_season, "season_name"), season, season_id, "未登记")
        target_yield = _first_text(_get(selected_season, "target_yield_kg_per_mu"), "未登记")
        algorithm_context = _resolve_algorithm_context(
            focus="field",
            farm_id=resolved_farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
            algorithm_task_id=algorithm_task_id,
            org_id=org_id,
            current_user=current_user,
        )
        soil_summary = _resolve_soil_summary(
            resolved_farm_id,
            field_id=field_id,
            org_id=org_id,
            current_user=current_user,
        )
        prompt_context = (
            "\n\n【田块级上下文】\n"
            "- context_mode=farm，context_focus=field。田块是农场模式下的焦点对象，不是独立主模式。\n"
            f"- 当前农场：{farm_name}（farm_id={resolved_farm_id or '未提供'}）。\n"
            f"- 当前田块：{field_name}（field_id={field_id or '未提供'}）。\n"
            f"- 地区：{region_name}。\n"
            f"- 生育季：{season_label}（season_id={season_id or '未提供'}）。\n"
            f"- 品种：{variety_label}。\n"
            f"- 田块面积：{_first_text(_get(field, 'area_mu'), _get(platform_field, 'area_mu'), '未登记')} 亩。\n"
            f"- 边界状态：{'已导入' if _get(platform_field, 'has_boundary') else '未登记'}。\n"
            f"- 土壤/灌溉：{_first_text(_get(field, 'soil_type'), '未登记')} / {_first_text(_get(field, 'irrigation_type'), '未登记')}。\n"
            f"- 目标产量：{target_yield} kg/亩。\n"
            "- 若田块画像信息不足，应说明缺失项，不得编造施肥量或算法结果。"
        ) + _format_soil_context_prompt(soil_summary) + _format_algorithm_context_prompt(algorithm_context)
        return ResolvedAnswerContext(
            context_mode="farm",
            context_focus="field",
            answer_mode=answer_mode,
            farm_id=resolved_farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
            algorithm_task_id=algorithm_task_id,
            prompt_context=prompt_context,
            answer_scope="field",
            region=region_name if region_name != "未登记" else region,
            season=season,
            variety_id=variety_id,
            algorithm_context=algorithm_context,
            soil_summary=soil_summary,
        )


def resolve_answer_context(
    *,
    context_mode: str | None,
    context_focus: str | None,
    answer_mode: str | None,
    legacy_mode: str | None = None,
    org_id: str | None = None,
    current_user: CurrentUserContext | None = None,
    farm_id: str | None = None,
    field_id: str | None = None,
    season_id: str | None = None,
    asset_id: str | None = None,
    algorithm_task_id: str | None = None,
    region: str | None = None,
    season: str | None = None,
    variety_id: str | None = None,
) -> ResolvedAnswerContext:
    resolved_mode = _resolve_mode(
        context_mode=context_mode,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_id=asset_id,
        algorithm_task_id=algorithm_task_id,
    )
    if resolved_mode == "farm":
        farm_id, field_id, season_id, asset_id = _infer_scope_from_algorithm_task(
            algorithm_task_id=algorithm_task_id,
            org_id=org_id,
            current_user=current_user,
            farm_id=farm_id,
            field_id=field_id,
            season_id=season_id,
            asset_id=asset_id,
        )
    resolved_focus = _resolve_focus(
        mode=resolved_mode,
        context_focus=context_focus,
        field_id=field_id,
        season_id=season_id,
    )
    resolved_answer_mode = _answer_mode(answer_mode or legacy_mode)
    if resolved_mode == "general":
        return GeneralContextResolver().resolve(
            answer_mode=resolved_answer_mode,
            region=region,
            season=season,
            variety_id=variety_id,
        )
    return FarmContextResolver().resolve(
        focus=resolved_focus or "farm_overview",
        answer_mode=resolved_answer_mode,
        org_id=org_id,
        current_user=current_user,
        farm_id=farm_id,
        field_id=field_id,
        season_id=season_id,
        asset_id=asset_id,
        algorithm_task_id=algorithm_task_id,
        region=region,
        season=season,
        variety_id=variety_id,
    )
