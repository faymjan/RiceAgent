from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.db.models import Farm, Field, GrowingSeason, Organization, SoilSamplePoint
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import agent_context_service
from app.services.auth_context_service import CurrentUserContext


@pytest.fixture()
def scoped_platform_db(tmp_path: Path):
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                Farm(id="farm_a", org_id="org_a", name="Farm A", province="江苏", city="南京"),
                Farm(id="farm_a_other", org_id="org_a", name="Farm A Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A", area_mu=12.0),
                Field(id="field_a_other", org_id="org_a", farm_id="farm_a_other", field_code="A002", name="Field Other"),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2024,
                    season_name="2024 水稻季",
                    variety_name="南粳9108",
                ),
                GrowingSeason(
                    id="season_a_other",
                    org_id="org_a",
                    farm_id="farm_a_other",
                    field_id="field_a_other",
                    year=2024,
                    season_name="2024 其他农场水稻季",
                ),
                GrowingSeason(
                    id="season_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    year=2024,
                    season_name="2024 跨组织水稻季",
                ),
                SoilSamplePoint(
                    id="soil_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    season_id="season_a",
                    sample_code="agent-scope-S001",
                    lon=121.0,
                    lat=31.0,
                    ph=6.4,
                    organic_matter_g_kg=22.0,
                    alkali_hydrolyzable_n_mg_kg=110.0,
                    available_p_mg_kg=24.0,
                    available_k_mg_kg=95.0,
                ),
                SoilSamplePoint(
                    id="soil_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    season_id="season_b",
                    sample_code="agent-scope-S002",
                    lon=122.0,
                    lat=32.0,
                    ph=7.0,
                ),
            ]
        )
        db.commit()
    try:
        yield
    finally:
        reset_engine()


def _empty_algorithm_registry():
    return patch(
        "app.services.algorithm_registry_service.list_tasks",
        return_value=SimpleNamespace(total=0, items=[]),
    )


def _empty_imagery_registry():
    return (
        patch("app.services.imagery_service.list_fields_for_user", return_value=[]),
        patch("app.services.imagery_service.list_seasons_for_user", return_value=[]),
        patch("app.services.imagery_service.list_assets_for_user", return_value=[]),
    )


def test_general_mode_ignores_private_ids_and_does_not_read_soil_summary(scoped_platform_db):
    with patch(
        "app.services.soil_service.get_soil_summary",
        side_effect=AssertionError("general mode must not read private soil summary"),
    ), patch(
        "app.services.agent_context_service._get_platform_farm",
        side_effect=AssertionError("general mode must not read private farm"),
    ), patch(
        "app.services.agent_context_service._get_platform_field",
        side_effect=AssertionError("general mode must not read private field"),
    ):
        resolved = agent_context_service.resolve_answer_context(
            context_mode="general",
            context_focus=None,
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
        )

    assert resolved.context_mode == "general"
    assert resolved.context_focus is None
    assert resolved.soil_summary is None
    assert "farm_a" not in resolved.prompt_context
    assert "field_a" not in resolved.prompt_context
    assert "season_a" not in resolved.prompt_context


def test_farm_mode_allows_current_org_farm_and_scoped_soil_summary(scoped_platform_db):
    imagery_patches = _empty_imagery_registry()
    with _empty_algorithm_registry(), imagery_patches[0], imagery_patches[1], imagery_patches[2]:
        resolved = agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="farm_overview",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
        )

    assert resolved.context_mode == "farm"
    assert resolved.answer_scope == "farm_overview"
    assert resolved.soil_summary
    assert resolved.soil_summary["sample_count"] == 1
    assert "Farm A" in resolved.prompt_context


def test_farm_mode_rejects_other_org_farm(scoped_platform_db):
    with pytest.raises(HTTPException) as exc:
        agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="farm_overview",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_b",
        )

    assert exc.value.status_code == 403


def test_field_focus_allows_current_org_field_and_scoped_soil_summary(scoped_platform_db):
    imagery_patches = _empty_imagery_registry()
    with _empty_algorithm_registry(), imagery_patches[0], imagery_patches[1], imagery_patches[2]:
        resolved = agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
        )

    assert resolved.context_focus == "field"
    assert resolved.farm_id == "farm_a"
    assert resolved.field_id == "field_a"
    assert resolved.soil_summary
    assert resolved.soil_summary["field_id"] == "field_a"
    assert resolved.soil_summary["sample_count"] == 1
    assert resolved.soil_summary["metrics_summary"]["ph"]["mean"] == 6.4


def test_field_focus_uses_db_context_when_optional_imagery_registry_farm_is_absent(scoped_platform_db):
    current_user = CurrentUserContext(
        user_id="controlled_qa",
        org_id="org_a",
        role="org_admin",
        source="controlled_session",
    )
    with _empty_algorithm_registry(), patch(
        "app.services.imagery_service.list_fields_for_user",
        side_effect=HTTPException(status_code=404, detail="farm not found: farm_a"),
    ):
        resolved = agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            current_user=current_user,
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
        )

    assert resolved.context_focus == "field"
    assert resolved.farm_id == "farm_a"
    assert resolved.field_id == "field_a"
    assert resolved.season_id == "season_a"
    assert resolved.soil_summary and resolved.soil_summary["sample_count"] == 1


def test_field_focus_rejects_other_org_field(scoped_platform_db):
    with pytest.raises(HTTPException) as exc:
        agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_b",
        )

    assert exc.value.status_code == 403


def test_field_focus_rejects_field_outside_requested_farm(scoped_platform_db):
    with pytest.raises(HTTPException) as exc:
        agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a_other",
        )

    assert exc.value.status_code == 403


def test_field_focus_rejects_season_outside_requested_farm(scoped_platform_db):
    with pytest.raises(HTTPException) as exc:
        agent_context_service.resolve_answer_context(
            context_mode="farm",
            context_focus="field",
            answer_mode="intelligent_qa",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a_other",
        )

    assert exc.value.status_code == 403


def test_rule_aware_endpoint_uses_x_org_id_for_agent_context_scope(scoped_platform_db):
    client = TestClient(app)
    with _empty_algorithm_registry(), patch(
        "app.services.imagery_service.list_fields_for_user",
        return_value=[],
    ), patch(
        "app.services.imagery_service.list_seasons_for_user",
        return_value=[],
    ), patch(
        "app.services.imagery_service.list_assets_for_user",
        return_value=[],
    ), patch(
        "app.services.search_service.search_with_timeout",
        return_value=SimpleNamespace(results=[]),
    ), patch(
        "app.llm.client.chat_with_metadata",
        return_value=SimpleNamespace(
            content="授权范围内的田块土壤上下文已加载。",
            tokens=8,
            finish_reason="stop",
            stop_reason=None,
            truncated=False,
        ),
    ), patch(
        "app.core.config.settings.openai_api_key",
        "test-key",
    ):
        ok = client.post(
            "/api/rule-aware-answer",
            headers={"X-Org-Id": "org_a", "X-Role": "org_admin"},
            json={
                "question": "这个田块土壤情况如何？",
                "context_mode": "farm",
                "context_focus": "field",
                "farm_id": "farm_a",
                "field_id": "field_a",
                "season_id": "season_a",
            },
        )
        denied = client.post(
            "/api/rule-aware-answer",
            headers={"X-Org-Id": "org_b", "X-Role": "org_admin"},
            json={
                "question": "这个田块土壤情况如何？",
                "context_mode": "farm",
                "context_focus": "field",
                "farm_id": "farm_a",
                "field_id": "field_a",
                "season_id": "season_a",
            },
        )

    assert ok.status_code == 200, ok.text
    assert ok.json()["soil_summary"]["sample_count"] == 1
    assert denied.status_code == 403
