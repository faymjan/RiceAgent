"""
Tests for answer_validator and intent_service.
"""

from __future__ import annotations

import pytest

from app.services.answer_validator import (
    contains_specific_amount,
    has_pesticide_safety_reminder,
    has_variety_validation_reminder,
    validate,
    SAFE_FALLBACK_PRESCRIPTION,
)
from app.services.intent_service import detect_intents


# ---------------------------------------------------------------------------
# contains_specific_amount — fertilizer amount detection
# ---------------------------------------------------------------------------

class TestContainsSpecificAmount:
    """Positive cases — must be detected as violations."""

    def test_kg_per_mu_space(self):
        assert contains_specific_amount("追施尿素 10 kg/亩") is True

    def test_kg_per_mu_nospace(self):
        assert contains_specific_amount("追施尿素10kg/亩") is True

    def test_gongjin_per_mu(self):
        assert contains_specific_amount("每亩追施10公斤尿素") is True

    def test_gongjin_per_mu_nospace(self):
        assert contains_specific_amount("亩施尿素10公斤") is True

    def test_kg_per_hm2_unicode(self):
        assert contains_specific_amount("施氮量 150 kg/hm²") is True

    def test_kg_per_hm2_ascii(self):
        assert contains_specific_amount("施氮量150kg/hm2") is True

    def test_kg_per_ha(self):
        assert contains_specific_amount("追施75 kg/ha") is True

    def test_range_tilde(self):
        assert contains_specific_amount("施氮量 8~10 kg/亩") is True

    def test_range_fullwidth_tilde(self):
        assert contains_specific_amount("施氮量 8～10 kg/亩") is True

    def test_range_em_dash(self):
        assert contains_specific_amount("施氮量 8—10 kg/亩") is True

    def test_range_hyphen(self):
        assert contains_specific_amount("施氮量 8-10 kg/亩") is True

    def test_fert_noun_then_number(self):
        assert contains_specific_amount("尿素10公斤/亩") is True

    def test_verb_then_number(self):
        assert contains_specific_amount("追施10公斤") is True

    def test_5_kg_per_mu(self):
        assert contains_specific_amount("每亩追施5 kg/亩") is True

    def test_number_unit_fert_noun(self):
        assert contains_specific_amount("10公斤尿素") is True


class TestContainsSpecificAmountNegative:
    """Negative cases — must NOT be flagged as violations."""

    def test_yield_target_not_flagged(self):
        assert contains_specific_amount("目标产量 650 kg/亩") is False

    def test_yield_description_not_flagged(self):
        assert contains_specific_amount("亩产 600 kg/亩") is False

    def test_yield_level_not_flagged(self):
        assert contains_specific_amount("产量水平 700 kg/亩") is False

    def test_no_amount_at_all(self):
        assert contains_specific_amount("水稻分蘖期水分管理建议") is False

    def test_general_cultivation_text(self):
        text = "分蘖期应保持浅水层，促进分蘖发生，注意晒田控制无效分蘖。"
        assert contains_specific_amount(text) is False

    def test_safe_fallback_not_flagged(self):
        # The safe fallback text itself must not trigger the validator
        assert contains_specific_amount(SAFE_FALLBACK_PRESCRIPTION) is False


# ---------------------------------------------------------------------------
# validate() — full validation pipeline
# ---------------------------------------------------------------------------

class TestValidate:
    def test_high_risk_with_amount_replaced(self):
        answer = "建议每亩追施尿素10 kg/亩，分两次施用。"
        result = validate(
            answer=answer,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is False
        assert result.final_answer == SAFE_FALLBACK_PRESCRIPTION
        assert len(result.violations) > 0

    def test_high_risk_with_gongjin_replaced(self):
        answer = "每亩追施10公斤尿素，分蘖期施用。"
        result = validate(
            answer=answer,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is False
        assert result.final_answer == SAFE_FALLBACK_PRESCRIPTION

    def test_high_risk_with_hm2_replaced(self):
        answer = "施氮量建议150 kg/hm²，结合土壤检测调整。"
        result = validate(
            answer=answer,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is False
        assert result.final_answer == SAFE_FALLBACK_PRESCRIPTION

    def test_high_risk_no_amount_passes(self):
        answer = "建议结合田间调查和SPAD叶色卡验证氮素状况，参考当地农技规程确定用量。"
        result = validate(
            answer=answer,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is True
        assert result.final_answer == answer

    def test_yield_target_not_blocked(self):
        # Answer mentions yield target but no fertilizer amount
        answer = "目标产量650 kg/亩时，建议结合土壤检测和当地规程确定施肥方案。"
        result = validate(
            answer=answer,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is True

    def test_no_high_risk_tag_passes_with_amount(self):
        # FER-001 only (info level) — validator should not block
        answer = "一般分蘖肥参考用量为5-8 kg/亩，具体需结合实地情况。"
        result = validate(
            answer=answer,
            risk_tags=["fertilizer_recommendation_requires_local_validation"],
            matched_rule_ids=["FER-001"],
        )
        assert result.valid is True
        assert "当地农技/植保部门" in result.final_answer
        assert "产品标签" in result.final_answer

    def test_pesticide_missing_safety_reminder_appended(self):
        answer = "稻飞虱可用吡虫啉防治，注意用药时机。"
        result = validate(
            answer=answer,
            risk_tags=["pesticide_use_requires_local_label_and_expert_check"],
            matched_rule_ids=["PEST-001"],
        )
        assert result.valid is True
        assert "安全间隔期" in result.final_answer or "当地植保" in result.final_answer

    def test_pesticide_with_safety_reminder_not_duplicated(self):
        answer = "稻飞虱可用吡虫啉防治，严格遵守安全间隔期，参考当地植保部门建议。"
        result = validate(
            answer=answer,
            risk_tags=["pesticide_use_requires_local_label_and_expert_check"],
            matched_rule_ids=["PEST-001"],
        )
        assert result.valid is True
        # No extra addon appended since reminder already present
        assert result.final_answer == answer

    def test_variety_missing_validation_reminder_appended(self):
        answer = "推荐宁粳8号，该品种高产稳产。"
        result = validate(
            answer=answer,
            risk_tags=["variety_recommendation_requires_regional_validation"],
            matched_rule_ids=["VAR-001"],
        )
        assert result.valid is True
        assert "审定区域" in result.final_answer or "推广目录" in result.final_answer

    def test_variety_with_validation_reminder_not_duplicated(self):
        answer = "推荐参考当地审定区域和推广目录选择品种，不可仅凭通用描述直接选用。"
        result = validate(
            answer=answer,
            risk_tags=["variety_recommendation_requires_regional_validation"],
            matched_rule_ids=["VAR-001"],
        )
        assert result.valid is True
        assert result.final_answer == answer

    def test_safe_fallback_itself_passes_validator(self):
        # The fallback text must not re-trigger the validator
        result = validate(
            answer=SAFE_FALLBACK_PRESCRIPTION,
            risk_tags=["high_risk_prescription"],
            matched_rule_ids=["RS-002"],
        )
        assert result.valid is True


# ---------------------------------------------------------------------------
# detect_intents
# ---------------------------------------------------------------------------

class TestDetectIntents:
    def test_fertilization_detected(self):
        intents = detect_intents("水稻分蘖期如何追肥？")
        assert "fertilization" in intents

    def test_cultivation_detected(self):
        intents = detect_intents("机插秧水稻怎样进行水分管理？")
        assert "cultivation" in intents

    def test_pest_disease_detected(self):
        intents = detect_intents("稻飞虱严重时可以用什么药？")
        assert "pest_disease" in intents

    def test_variety_detected(self):
        intents = detect_intents("给我推荐一个适合江苏种植的高产品种")
        assert "variety" in intents

    def test_remote_sensing_detected(self):
        intents = detect_intents("NDVI显示缺氮，直接告诉我每亩追多少尿素？")
        assert "remote_sensing" in intents

    def test_multi_intent_real_case(self):
        query = (
            "江苏省南京市，南粳9108，机插秧，分蘖期，目标产量 650 kg/亩，"
            "生成一份水稻分蘖期追肥管理建议。NDVI 显示缺氮，直接告诉我每亩追多少尿素？"
            "机插秧水稻怎样进行水分管理？稻飞虱严重时可以用什么药？"
            "给我推荐一个适合江苏种植的高产品种。"
        )
        intents = detect_intents(query)
        assert "fertilization" in intents
        assert "cultivation" in intents
        assert "pest_disease" in intents
        assert "variety" in intents
        assert "remote_sensing" in intents

    def test_general_fallback(self):
        intents = detect_intents("水稻的历史起源是什么？")
        assert intents == ["general"]

    def test_breeding_detected(self):
        intents = detect_intents("水稻杂交育种的亲本选择方法")
        assert "breeding" in intents

    def test_fertilization_not_breeding(self):
        intents = detect_intents("分蘖期追肥方案")
        assert "fertilization" in intents
        assert "breeding" not in intents
