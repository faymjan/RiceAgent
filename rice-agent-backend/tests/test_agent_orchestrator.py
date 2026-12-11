from __future__ import annotations

from app.schemas.chat_files import ChatFileContext, ChatFileContextItem
from app.services.agent_orchestrator_service import build_agent_plan


def test_file_ids_make_file_analysis_plan():
    context = ChatFileContext(
        files=[
            ChatFileContextItem(
                file_id="chat_file_soil",
                filename="soil.csv",
                extension="csv",
                summary="soil table",
            )
        ]
    )

    plan = build_agent_plan(
        question="帮我分析上传的表格",
        file_ids=["chat_file_soil"],
        chat_file_context=context,
    )

    assert plan.intent == "file_analysis"
    assert "chat_files" in plan.used_context
    assert any("总结文件" in action for action in plan.recommended_next_actions)
    assert any("Source" in note for note in plan.risk_notes)
    assert any(action.action_id == "generate_import_draft" for action in plan.agent_actions)
    draft_action = next(action for action in plan.agent_actions if action.action_id == "generate_import_draft")
    assert draft_action.action_type == "api_call"
    assert draft_action.payload["file_id"] == "chat_file_soil"
    assert "session_upload_only" in draft_action.boundary_note


def test_farm_context_makes_farm_advice_plan():
    plan = build_agent_plan(
        question="这个田块该不该追肥？",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        context_pack_used=True,
    )

    assert plan.intent == "farm_advice"
    assert "farm_context" in plan.used_context
    assert "season_id_or_growth_stage" in plan.missing_inputs
    assert any("最近施肥时间" in action for action in plan.recommended_next_actions)


def test_farm_advice_missing_context_opens_context_selector():
    plan = build_agent_plan(question="这个田块该不该追肥？")

    assert plan.intent == "farm_advice"
    assert any(action.action_id == "open_farm_context_selector" for action in plan.agent_actions)
    selector = next(action for action in plan.agent_actions if action.action_id == "open_farm_context_selector")
    assert selector.action_type == "frontend_event"
    assert selector.target.event == "open_farm_context_selector"


def test_algorithm_request_without_result_recommends_task_and_never_claims_result():
    plan = build_agent_plan(
        question="生成追肥处方图并调用RGB算法",
        context_mode="farm",
        farm_id="farm_1",
    )

    assert plan.intent == "algorithm_request"
    assert "farm_id" not in plan.missing_inputs
    assert "field_id" in plan.missing_inputs
    assert "season_id" in plan.missing_inputs
    assert "asset_id_or_imagery" in plan.missing_inputs
    assert any("发起算法任务" in action for action in plan.recommended_next_actions)
    assert any("不能声称已有算法结果" in note for note in plan.risk_notes)
    assert any("job_id/task_id" in note for note in plan.risk_notes)
    assert any(action.action_id == "open_algorithm_task_center" for action in plan.agent_actions)
    assert not any("prescription" in action.action_id for action in plan.agent_actions)
    task_action = next(action for action in plan.agent_actions if action.action_id == "open_algorithm_task_center")
    assert task_action.action_type == "route_link"
    assert task_action.target.route == "algorithm-tasks"
    assert task_action.payload["algorithm_key"] == "rgb_fertilizer_prescription"
    assert task_action.payload["prefill"]["farm_id"] == "farm_1"
    assert task_action.payload["prefill"]["source"] == "rice_agent"
    assert "asset_id_or_imagery" in task_action.payload["missing_inputs"]
    assert "不直接提交真实算法任务" in task_action.boundary_note


def test_algorithm_request_detects_uav_multispectral_key():
    plan = build_agent_plan(
        question="用无人机多光谱生成处方",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        season_id="season_1",
    )

    action = next(action for action in plan.agent_actions if action.action_id == "open_algorithm_task_center")
    assert action.payload["algorithm_key"] == "uav_multispectral_fertilizer_prescription"
    assert "asset_id_or_imagery" in action.payload["missing_inputs"]
    assert "registry_task_id" not in action.payload
    assert "task_id" not in action.payload


def test_algorithm_request_detects_satellite_key():
    plan = build_agent_plan(
        question="做一次卫星遥感追肥分析",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        season_id="season_1",
    )

    action = next(action for action in plan.agent_actions if action.action_id == "open_algorithm_task_center")
    assert action.payload["algorithm_key"] == "satellite_fertilizer_prescription"
    assert "asset_id_or_imagery" in action.payload["missing_inputs"]


def test_algorithm_request_detects_phenology_key_and_prefill_context():
    plan = build_agent_plan(
        question="预测水稻生育期和抽穗时间",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        season_id="season_1",
    )

    action = next(action for action in plan.agent_actions if action.action_id == "open_algorithm_task_center")
    assert action.payload["algorithm_key"] == "rice_phenology_prediction"
    assert action.payload["prefill"] == {
        "farm_id": "farm_1",
        "field_id": "field_1",
        "season_id": "season_1",
        "source": "rice_agent",
        "question": "预测水稻生育期和抽穗时间",
    }
    assert "sowing_or_transplanting_date" in action.payload["missing_inputs"]


def test_algorithm_request_with_asset_removes_imagery_missing_input():
    plan = build_agent_plan(
        question="生成 RGB 追肥处方图",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        season_id="season_1",
        asset_id="asset_rgb_1",
    )

    action = next(action for action in plan.agent_actions if action.action_id == "open_algorithm_task_center")
    assert action.payload["algorithm_key"] == "rgb_fertilizer_prescription"
    assert action.payload["prefill"]["asset_id"] == "asset_rgb_1"
    assert "asset_id_or_imagery" not in action.payload["missing_inputs"]


def test_result_explanation_requires_trusted_result_id():
    plan = build_agent_plan(question="请解释算法结果是什么意思")

    assert plan.intent == "result_explanation"
    assert "trusted_result_id" in plan.missing_inputs
    assert any("可信 result_id" in action for action in plan.recommended_next_actions)


def test_result_explanation_with_task_id_generates_view_task_action():
    plan = build_agent_plan(
        question="请解释算法结果是什么意思",
        algorithm_context={
            "algorithm_result_summary": {
                "latest_task_id": "alg_task_1",
                "status": "running",
                "has_result": False,
            }
        },
    )

    assert plan.intent == "result_explanation"
    assert any(action.action_id == "view_algorithm_task" for action in plan.agent_actions)
    task_action = next(action for action in plan.agent_actions if action.action_id == "view_algorithm_task")
    assert task_action.target.route == "algorithm-tasks:alg_task_1"
    assert "task_id" in task_action.boundary_note


def test_data_import_request_only_recommends_draft_flow():
    context = ChatFileContext(
        files=[
            ChatFileContextItem(
                file_id="chat_file_table",
                filename="fertilizer.csv",
                extension="csv",
                summary="fertilizer table",
                table_preview={"columns": ["date", "amount"], "rows": [["2026-06-01", "15"]], "row_count": 1},
            )
        ]
    )
    plan = build_agent_plan(
        question="把这个表生成施肥记录并导入系统",
        file_ids=["chat_file_table"],
        chat_file_context=context,
    )

    assert plan.intent == "data_import_request"
    assert any("导入草稿" in action for action in plan.recommended_next_actions)
    assert any("业务记录导入草稿" in action for action in plan.recommended_next_actions)
    assert any("不能自动成为正式业务记录" in note for note in plan.risk_notes)
    assert any(action.action_id == "generate_import_draft" for action in plan.agent_actions)
    assert any(action.action_id == "view_farm_operation_records" for action in plan.agent_actions)
    assert any(action.action_id == "view_fertilizer_records" for action in plan.agent_actions)


def test_data_import_request_with_supported_draft_generates_confirm_action():
    plan = build_agent_plan(
        question="确认写入这个施肥记录导入草稿",
        import_draft_id="import_draft_1",
        import_draft_target_type="fertilizer_record",
    )

    assert plan.intent == "data_import_request"
    assert any(action.action_id == "confirm_import_draft" for action in plan.agent_actions)
    confirm_action = next(action for action in plan.agent_actions if action.action_id == "confirm_import_draft")
    assert confirm_action.requires_confirmation is True
    assert confirm_action.risk_level == "medium"
    assert confirm_action.payload["draft_id"] == "import_draft_1"


def test_general_question_defaults_to_general_qa():
    plan = build_agent_plan(question="水稻分蘖期如何管水？", evidence_count=2)

    assert plan.intent == "general_qa"
    assert "rag" in plan.used_context
    assert plan.should_ask_clarifying_question is False
    assert plan.recommended_next_actions
    assert plan.agent_actions == []


def test_web_research_request_generates_search_action():
    plan = build_agent_plan(question="查一下江苏水稻病虫害近期预警和最新政策")

    assert plan.intent == "web_research_request"
    action = next(action for action in plan.agent_actions if action.action_id == "search_web_evidence")
    assert action.action_type == "api_call"
    assert action.requires_confirmation is True
    assert action.risk_level == "medium"
    assert action.target.api == "/api/web-evidence/search"
    assert action.payload["scope"] in {"agriculture", "policy"}
    assert action.payload["freshness"] == "recent"
    assert "web_reference_only" in " ".join(plan.risk_notes)
    assert "Source" in action.boundary_note


def test_variety_sowing_query_generates_parameter_actions_without_auto_web():
    plan = build_agent_plan(question="查询南粳 9108 的适宜播期", evidence_count=0)

    assert plan.intent == "sowing_period_query"
    assert "品种" in plan.answer_strategy
    assert any("播期" in action for action in plan.recommended_next_actions)
    action_ids = {action.action_id for action in plan.agent_actions}
    assert "retry_with_knowledge_base" in action_ids
    assert "search_web_evidence" in action_ids
    assert "upload_reference_file" in action_ids
    search_action = next(action for action in plan.agent_actions if action.action_id == "search_web_evidence")
    assert search_action.requires_confirmation is True
    assert search_action.payload["query"] == "查询南粳 9108 的适宜播期"
    assert "正式播期依据" in search_action.boundary_note
    assert not any("正式处方" in (action.label or "") for action in plan.agent_actions)


def test_variety_sowing_with_web_evidence_does_not_repeat_web_search_action():
    plan = build_agent_plan(
        question="请基于这些公开资料回答：查询南粳 9108 的适宜播期",
        evidence_count=0,
        web_evidence_count=1,
    )

    action_ids = {action.action_id for action in plan.agent_actions}
    assert "search_web_evidence" not in action_ids
    assert "register_as_source_candidate" in action_ids
    register_action = next(action for action in plan.agent_actions if action.action_id == "register_as_source_candidate")
    assert register_action.enabled is False
    assert "不会自动把联网资料写入 Source" in register_action.boundary_note
    assert any("web_reference_only" in action for action in plan.recommended_next_actions)


def test_internal_farm_question_does_not_auto_generate_web_action():
    plan = build_agent_plan(
        question="这个田块近期该不该追肥？",
        context_mode="farm",
        farm_id="farm_1",
        field_id="field_1",
        season_id="season_1",
    )

    assert plan.intent == "farm_advice"
    assert not any(action.action_id == "search_web_evidence" for action in plan.agent_actions)


def test_result_explanation_with_trusted_result_generates_result_action():
    plan = build_agent_plan(
        question="解释算法结果怎么看",
        algorithm_context={
            "algorithm_result_summary": {
                "latest_task_id": "alg_task_done",
                "status": "finished",
                "has_result": True,
                "result_id": "alg_result_1",
                "numeric_result_allowed": False,
            }
        },
    )

    assert any(action.action_id == "view_algorithm_result" for action in plan.agent_actions)
    result_action = next(action for action in plan.agent_actions if action.action_id == "view_algorithm_result")
    assert result_action.payload["trusted_result_id"] == "alg_result_1"
    assert "可信 result_id" in result_action.boundary_note
    explain_action = next(action for action in plan.agent_actions if action.action_id == "explain_algorithm_result")
    assert explain_action.label == "解释可信结果"
    assert explain_action.payload["trusted_result_id"] == "alg_result_1"


def test_result_explanation_with_pending_summary_generates_pending_explain_action():
    plan = build_agent_plan(
        question="请解释这个任务结果",
        algorithm_context={
            "algorithm_result_summary": {
                "latest_task_id": "alg_task_pending_review",
                "status": "finished",
                "has_result": True,
                "result_id": None,
                "result_summary": {"diagnosis": "待复核摘要"},
                "numeric_result_allowed": False,
                "review_required": True,
            }
        },
    )

    explain_action = next(action for action in plan.agent_actions if action.action_id == "explain_algorithm_result")
    assert explain_action.enabled is True
    assert explain_action.label == "解释待复核结果"
    assert explain_action.payload["algorithm_task_id"] == "alg_task_pending_review"
    assert explain_action.payload["trusted_result_id"] is None
    assert explain_action.payload["result_review_state"] == "pending_review"
    view_result = next(action for action in plan.agent_actions if action.action_id == "view_algorithm_result")
    assert view_result.enabled is False
    assert view_result.disabled_reason == "暂无可信结果。"
