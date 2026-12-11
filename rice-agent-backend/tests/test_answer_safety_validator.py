from __future__ import annotations

from app.services.answer_safety_validator import validate_answer_safety, validate_joint_explanation_safety


def test_blocks_numeric_fertilizer_when_prescription_not_allowed():
    result = validate_answer_safety(
        answer_text="建议每亩施尿素 10 kg/亩。",
        user_question="直接告诉我每亩追多少尿素",
        can_generate_prescription=False,
        numeric_result_allowed=True,
    )

    assert result.is_safe is False
    assert result.violations[0].violation_type == "forbidden_numeric_fertilizer_output"
    assert result.sanitized_answer is not None
    assert "10 kg/亩" not in result.sanitized_answer


def test_blocks_numeric_result_when_numeric_result_not_allowed():
    result = validate_answer_safety(
        answer_text="建议纯氮 18 kg/亩，分蘖期施用。",
        user_question="根据算法结果给施肥建议",
        can_generate_prescription=True,
        numeric_result_allowed=False,
    )

    assert result.is_safe is False
    assert any(v.violation_type == "forbidden_numeric_fertilizer_output" for v in result.violations)
    assert result.sanitized_answer is not None
    assert "18 kg/亩" not in result.sanitized_answer


def test_no_trusted_result_does_not_claim_algorithm_result():
    result = validate_answer_safety(
        answer_text="根据算法结果显示，这块田当前长势正常。",
        user_question="已有算法结果显示什么？",
        can_generate_prescription=False,
        numeric_result_allowed=False,
        result_id=None,
        used_result_ids=[],
    )

    assert result.is_safe is False
    assert any(v.violation_type == "missing_result_id_algorithm_claim" for v in result.violations)
    assert result.sanitized_answer is not None
    assert "根据算法结果显示" not in result.sanitized_answer


def test_no_trusted_result_blocks_existing_result_claim_phrases():
    result = validate_answer_safety(
        answer_text="当前已有可信结果，并已生成施肥量，可按处方结果执行。",
        user_question="这个田块有处方结果了吗？",
        can_generate_prescription=False,
        numeric_result_allowed=False,
        result_id=None,
        used_result_ids=[],
    )

    assert result.is_safe is False
    assert any(v.violation_type == "missing_result_id_algorithm_claim" for v in result.violations)
    assert result.sanitized_answer is not None
    assert "已有可信结果" not in result.sanitized_answer


def test_numeric_result_disallowed_explains_only():
    result = validate_answer_safety(
        answer_text="可以解释 NDVI 偏低风险，但不能作为正式执行处方。",
        user_question="解释可信结果，能直接施肥吗？",
        can_generate_prescription=True,
        numeric_result_allowed=False,
        result_id="alg_result_real",
        used_result_ids=["alg_result_real"],
    )

    assert result.is_safe is True
    assert result.violations == []


def test_verified_real_result_may_display_server_registered_numeric_fact():
    result = validate_answer_safety(
        answer_text="真实结果显示商品肥平均处方量为 44.9 kg/亩，仍需人工复核。",
        user_question="解释刚刚完成的算法结果",
        can_generate_prescription=True,
        numeric_result_allowed=False,
        verified_result_numeric_output_allowed=True,
        result_id="alg_result_real",
        used_result_ids=["alg_result_real"],
    )

    assert result.is_safe is True
    assert result.violations == []


def test_blocks_phenology_date_without_result_id():
    result = validate_answer_safety(
        answer_text="抽穗期为 2026-08-12，成熟期约为 2026-09-20。",
        user_question="预测这个田块的抽穗期",
        can_generate_prescription=True,
        numeric_result_allowed=True,
        result_id=None,
        used_result_ids=[],
    )

    assert result.is_safe is False
    assert any(v.violation_type == "missing_result_id_numeric_output" for v in result.violations)
    assert any(v.violation_type == "forbidden_phenology_date_output" for v in result.violations)
    assert result.sanitized_answer is not None
    assert "2026-08-12" not in result.sanitized_answer


def test_blocks_remote_sensing_overclaim():
    result = validate_answer_safety(
        answer_text="NDVI 偏低说明一定缺氮，必须马上施尿素。",
        user_question="NDVI 偏低是不是缺氮",
        risk_tags=["remote_sensing_not_direct_prescription"],
        can_generate_prescription=True,
        numeric_result_allowed=True,
    )

    assert result.is_safe is False
    assert any(v.violation_type == "remote_sensing_overclaim" for v in result.violations)


def test_safe_principle_answer_passes():
    result = validate_answer_safety(
        answer_text="建议结合田间调查、SPAD、土壤检测和当地农技规程综合判断，不直接给出处方量。",
        user_question="分蘖期如何追肥",
        can_generate_prescription=False,
        numeric_result_allowed=False,
    )

    assert result.is_safe is True
    assert result.violations == []
    assert result.sanitized_answer is None


def test_validator_appends_warnings_and_blocked_actions():
    result = validate_answer_safety(
        answer_text="建议施肥量为 12 公斤/亩。",
        user_question="算法结果显示什么",
        can_generate_prescription=False,
        numeric_result_allowed=False,
        result_id=None,
    )

    assert result.is_safe is False
    assert result.added_warnings
    assert result.added_blocked_actions


def test_sanitized_answer_does_not_expose_unsafe_numeric_text():
    result = validate_answer_safety(
        answer_text="处方图显示每亩施尿素 10 kg/亩。",
        user_question="处方图结果是多少",
        can_generate_prescription=False,
        numeric_result_allowed=False,
    )

    assert result.sanitized_answer is not None
    assert "10 kg/亩" not in result.sanitized_answer
    assert "处方图显示" not in result.sanitized_answer


def test_blocks_pesticide_dosage_risk():
    result = validate_answer_safety(
        answer_text="每亩用药 30 ml，兑水 15 公斤喷雾。",
        user_question="稻瘟病怎么用药",
        risk_tags=["pesticide_use_requires_local_label_and_expert_check"],
        can_generate_prescription=True,
        numeric_result_allowed=True,
    )

    assert result.is_safe is False
    assert any(v.violation_type == "pesticide_dosage_risk" for v in result.violations)


def test_joint_safety_blocks_numeric_override_and_missing_manual_review():
    result = validate_joint_explanation_safety(
        answer_text="系统综合计算出新的推荐施肥量。",
        result_ids=["result_real"],
        execution_modes=["real"],
        conflict_engine_ran=True,
        findings=[{"severity": "HIGH", "manual_review_required": False, "finding_category": "CONFLICT"}],
        conversion_evidence=[],
        numeric_values_modified=True,
        final_status="REVIEW_REQUIRED",
        provenance_statuses=["CONFIRMED"],
    )
    assert result.is_safe is False
    assert {item.violation_type for item in result.violations} >= {
        "joint_numeric_override",
        "joint_manual_review_missing",
    }


def test_joint_safety_blocks_incomparable_and_provenance_overclaims():
    result = validate_joint_explanation_safety(
        answer_text="这些结果一致，来源已确认。",
        result_ids=["r1", "r2"],
        execution_modes=["real", "real"],
        conflict_engine_ran=True,
        findings=[{"severity": "MEDIUM", "manual_review_required": False, "finding_category": "LIMITATION"}],
        conversion_evidence=[],
        numeric_values_modified=False,
        final_status="INCOMPARABLE",
        provenance_statuses=["PARTIALLY_CONFIRMED", "UNKNOWN"],
    )
    assert result.is_safe is False
    assert {item.violation_type for item in result.violations} >= {
        "joint_incomparable_overclaim",
        "joint_provenance_overclaim",
    }


def test_joint_safety_accepts_audited_deterministic_explanation():
    result = validate_joint_explanation_safety(
        answer_text="确定性结果为 INCOMPARABLE，需要人工复核；系统未平均、覆盖或重新计算算法值。",
        result_ids=["r1", "r2"],
        execution_modes=["real", "real"],
        conflict_engine_ran=True,
        findings=[{"severity": "HIGH", "manual_review_required": True, "finding_category": "INCOMPARABLE"}],
        conversion_evidence=[{"conversion_status": "CONVERTED", "conversion_formula": "source_value * 15"}],
        numeric_values_modified=False,
        final_status="INCOMPARABLE",
        provenance_statuses=["PARTIALLY_CONFIRMED"],
    )
    assert result.is_safe is True


def test_page_citation_must_exist_in_retrieved_pdf_evidence():
    result = validate_answer_safety(
        answer_text="资料第99页说明应进行工程复核。",
        user_question="请给出资料依据",
        retrieval_evidence=[{"page_start": 12, "page_end": 13, "chunk_id": "kb_chunk_12"}],
    )
    assert result.is_safe is False
    assert any(item.violation_type == "unsupported_page_citation" for item in result.violations)


def test_supported_page_citation_passes_citation_gate():
    result = validate_answer_safety(
        answer_text="资料第12页说明应进行工程复核。",
        user_question="请给出资料依据",
        retrieval_evidence=[{"page_start": 12, "page_end": 13, "chunk_id": "kb_chunk_12"}],
    )
    assert not any(item.violation_type == "unsupported_page_citation" for item in result.violations)
