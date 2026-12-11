from __future__ import annotations

from importlib import reload

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.services import algorithm_metadata_registry_service
from app.services.algorithm_runtime_identity_service import CANONICAL_ALGORITHM_SOURCE_COMMIT


client = TestClient(app)


def _role_headers(role: str) -> dict[str, str]:
    return {"X-Role": role, "X-User-Id": f"{role}_tester"}


def test_registry_contains_five_business_algorithms(monkeypatch):
    monkeypatch.setattr(
        settings,
        "algorithm_repository_head",
        CANONICAL_ALGORITHM_SOURCE_COMMIT,
    )
    reload(algorithm_metadata_registry_service)
    response = algorithm_metadata_registry_service.list_algorithms(include_all=True)
    keys = {item.algorithm_key for item in response.items}
    assert response.total == 5
    assert keys == {
        "cultivation",
        "phenology",
        "rgb_fertilization",
        "multispectral_fertilization",
        "satellite_fertilization",
    }
    by_key = {item.algorithm_key: item for item in response.items}
    cultivation = next(item for item in response.items if item.algorithm_key == "cultivation")
    assert cultivation.integration_status == "ACTIVE"
    assert cultivation.enabled_for_real_tasks is True
    assert cultivation.agent_can_trigger_task is True
    assert cultivation.blocker_code is None
    rgb = by_key["rgb_fertilization"]
    assert rgb.integration_status == "ACTIVE"
    assert rgb.enabled_for_real_tasks is True
    assert rgb.agent_can_trigger_task is True
    assert rgb.blocker_code is None
    assert rgb.imagery_types == ["UAV_RGB_ORTHOMOSAIC"]
    for item in response.items:
        assert item.delivery_manifest_sha256
        assert item.algorithm_repository_head == CANONICAL_ALGORITHM_SOURCE_COMMIT
        assert item.algorithm_worktree_dirty == "CAPTURED_PER_EXECUTION"
        assert item.adapter_version == "rice-agent-five-adapters/1.2.0"


def test_phenology_is_direct_and_async_algorithms_are_async_task():
    phenology = algorithm_metadata_registry_service.get_algorithm(
        "rice_phenology_prediction",
        include_all=True,
    )
    assert phenology.execution_mode == "direct"

    for key in {
        "rice_cultivation_plan",
        "rgb_fertilizer_prescription",
        "uav_multispectral_fertilizer_prescription",
    }:
        metadata = algorithm_metadata_registry_service.get_algorithm(key, include_all=True)
        assert metadata.execution_mode == "async_task"
    satellite = algorithm_metadata_registry_service.get_algorithm(
        "satellite_fertilization",
        include_all=True,
    )
    assert satellite.execution_mode == "direct"


def test_fertilizer_prescription_algorithms_share_product_capability():
    response = algorithm_metadata_registry_service.list_algorithms(include_all=True)
    fertilizer_algorithms = {
        item.algorithm_key: item
        for item in response.items
        if item.product_capability == "施肥处方智能分析"
    }
    assert set(fertilizer_algorithms) == {
        "rgb_fertilization",
        "multispectral_fertilization",
        "satellite_fertilization",
    }


def test_fertilizer_prescription_algorithms_block_direct_fertilizer_actions():
    response = algorithm_metadata_registry_service.list_algorithms(include_all=True)
    for item in response.items:
        if item.product_capability != "施肥处方智能分析":
            continue
        assert item.default_numeric_result_allowed is False
        assert "apply_fertilizer_directly" in item.blocked_actions
        assert "create_fertilizer_record_directly" in item.blocked_actions
        assert "不能自动施肥" in item.agent_cannot_do


def test_cultivation_plan_blocks_direct_operation_record_creation():
    metadata = algorithm_metadata_registry_service.get_algorithm(
        "rice_cultivation_plan",
        include_all=True,
    )
    assert metadata.default_numeric_result_allowed is False
    assert "create_farm_operation_record_directly" in metadata.blocked_actions
    assert "apply_fertilizer_directly" in metadata.blocked_actions
    assert "不是已经执行的农事记录" in " ".join(metadata.limitations)


def test_ordinary_user_does_not_see_private_farm_algorithm_entries():
    resp = client.get("/api/algorithm-registry", headers=_role_headers("user"))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys = {item["algorithm_key"] for item in data["items"]}
    assert keys == {"phenology"}
    assert "cultivation" not in keys
    assert "rgb_fertilization" not in keys

    detail = client.get(
        "/api/algorithm-registry/rgb_fertilizer_prescription",
        headers=_role_headers("user"),
    )
    assert detail.status_code == 403


def test_base_manager_sees_farm_algorithm_capabilities_with_scope_metadata():
    resp = client.get("/api/algorithm-registry", headers=_role_headers("base_manager"))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    keys = {item["algorithm_key"] for item in data["items"]}
    assert len(keys) == 5
    cultivation = next(item for item in data["items"] if item["algorithm_key"] == "cultivation")
    assert cultivation["requires_farm_context"] is True
    assert cultivation["requires_field_context"] is True
    assert cultivation["requires_season_context"] is True


def test_platform_manager_sees_all_algorithm_capabilities():
    resp = client.get("/api/algorithm-registry", headers=_role_headers("platform_admin"))
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["total"] == 5
    assert {item["algorithm_key"] for item in data["items"]} == {
        "cultivation",
        "phenology",
        "rgb_fertilization",
        "multispectral_fertilization",
        "satellite_fertilization",
    }


def test_capabilities_group_rgb_multispectral_and_satellite_together():
    resp = client.get("/api/algorithm-registry/capabilities", headers=_role_headers("platform_admin"))
    assert resp.status_code == 200, resp.text
    capabilities = {
        item["product_capability"]: set(item["algorithms"])
        for item in resp.json()["items"]
    }
    assert capabilities["施肥处方智能分析"] == {
        "rgb_fertilization",
        "multispectral_fertilization",
        "satellite_fertilization",
    }


def test_fertilizer_prescription_route_recommendation():
    recommend = algorithm_metadata_registry_service.recommend_fertilizer_prescription_algorithm

    multispectral = recommend(has_multispectral_imagery=True, has_rgb_imagery=True)
    assert multispectral.status == "ready"
    assert multispectral.recommended_algorithm_key == "multispectral_fertilization"

    rgb = recommend(has_rgb_imagery=True)
    assert rgb.status == "ready"
    assert rgb.recommended_algorithm_key == "rgb_fertilization"

    satellite = recommend(has_aoi=True)
    assert satellite.status == "ready"
    assert satellite.recommended_algorithm_key == "satellite_fertilization"

    insufficient = recommend()
    assert insufficient.status == "data_insufficient"
    assert insufficient.recommended_algorithm_key is None
    assert "不发起算法任务" in insufficient.reason
