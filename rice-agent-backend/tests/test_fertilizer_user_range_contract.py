from __future__ import annotations

import pytest

from app.adapters.algorithm_adapters import (
    MultispectralFertilizationAdapter,
    RgbFertilizationAdapter,
    SatelliteFertilizationAdapter,
)
from app.schemas.agent_algorithm_tools import AgentAlgorithmCreateTaskRequest
from app.schemas.agricultural_routing import AgriculturalRoutingRequest, RoutingAssetSummary
from app.schemas.algorithms import AlgorithmGatewayRequest, RgbFertilizerByAssetRequest, UnifiedAlgorithmTaskRequest
from app.services.agricultural_tool_routing_service import _algorithm_inputs, _required_missing
from app.services.fertilizer_dose_control_service import (
    DoseControlContractError,
    extract_explicit_user_range,
    normalize_dose_control,
)


@pytest.mark.parametrize(
    "text,minimum,maximum,source_unit",
    [
        ("最终控制在8到11公斤每亩", 8.0, 11.0, "kg/mu"),
        ("处方控制在8～11 kg/亩", 8.0, 11.0, "kg/mu"),
        ("处方控制在8–11 kg/亩", 8.0, 11.0, "kg/mu"),
        ("最终16.2至19.5斤/亩", 8.1, 9.75, "jin/mu"),
    ],
)
def test_explicit_natural_language_range_normalizes_to_kg_mu(text, minimum, maximum, source_unit):
    actual = extract_explicit_user_range(text)
    assert actual == {
        "dose_control_mode": "USER_RANGE",
        "min_rate_kg_per_mu": pytest.approx(minimum),
        "max_rate_kg_per_mu": pytest.approx(maximum),
        "source_unit": source_unit,
    }


def test_vague_less_fertilizer_never_guesses_range():
    actual = normalize_dose_control({}, user_text="我想少施一点", require_complete=False)
    assert actual["dose_control_mode"] == "USER_RANGE"
    assert actual["min_rate_kg_per_mu"] is None
    assert actual["max_rate_kg_per_mu"] is None
    assert actual["missing_fields"] == ["min_rate_kg_per_mu", "max_rate_kg_per_mu"]


@pytest.mark.parametrize(
    "payload",
    [
        {"dose_control_mode": "USER_RANGE"},
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": 8},
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": 12, "max_rate_kg_per_mu": 8},
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": -1, "max_rate_kg_per_mu": 8},
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": float("nan"), "max_rate_kg_per_mu": 8},
        {"dose_control_mode": "AUTO", "min_rate_kg_per_mu": 8, "max_rate_kg_per_mu": 12},
    ],
)
def test_invalid_contract_fails_closed(payload):
    with pytest.raises(DoseControlContractError):
        normalize_dose_control(payload)


def test_min_equals_max_and_legacy_jin_are_supported():
    assert normalize_dose_control(
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": 9, "max_rate_kg_per_mu": 9}
    )["min_rate_kg_per_mu"] == 9
    converted = normalize_dose_control(
        {"dose_control_mode": "USER_RANGE", "min_rate_jin_per_mu": 16.2, "max_rate_jin_per_mu": 19.5}
    )
    assert converted["min_rate_kg_per_mu"] == pytest.approx(8.1)
    assert converted["max_rate_kg_per_mu"] == pytest.approx(9.75)


@pytest.mark.parametrize(
    "adapter",
    [RgbFertilizationAdapter(), MultispectralFertilizationAdapter(), SatelliteFertilizationAdapter()],
)
def test_three_adapters_forward_identical_canonical_contract(adapter):
    request = adapter.map_request(
        {"dose_control_mode": "USER_RANGE", "min_rate_kg_per_mu": 8, "max_rate_kg_per_mu": 12}
    )
    assert request["dose_control_mode"] == "USER_RANGE"
    assert request["min_rate_kg_per_mu"] == 8
    assert request["max_rate_kg_per_mu"] == 12


def test_public_request_schemas_fail_closed_and_keep_auto_compatible():
    auto = RgbFertilizerByAssetRequest(asset_id="asset-1")
    assert auto.dose_control_mode == "AUTO"
    with pytest.raises(ValueError):
        RgbFertilizerByAssetRequest(
            asset_id="asset-1", dose_control_mode="USER_RANGE", min_rate_kg_per_mu=8
        )
    with pytest.raises(ValueError):
        AgentAlgorithmCreateTaskRequest(
            capability="fertilizer_prescription_analysis",
            dose_control_mode="USER_RANGE",
            min_rate_kg_per_mu=12,
            max_rate_kg_per_mu=8,
        )
    gateway = AlgorithmGatewayRequest(
        dose_control_mode="USER_RANGE", min_rate_kg_per_mu=8, max_rate_kg_per_mu=12
    )
    assert gateway.model_dump()["min_rate_kg_per_mu"] == 8
    unified = UnifiedAlgorithmTaskRequest(
        algorithm_key="satellite_fertilization",
        dose_control_mode="USER_RANGE",
        min_rate_kg_per_mu=8,
        max_rate_kg_per_mu=12,
    )
    assert unified.dose_control_mode == "USER_RANGE"


@pytest.mark.parametrize(
    "algorithm_key",
    ["rgb_fertilization", "multispectral_fertilization", "satellite_fertilization"],
)
def test_routing_extracts_explicit_range_for_all_fertilizer_tools(algorithm_key):
    request = AgriculturalRoutingRequest(
        user_query="最终控制在16.2到19.5斤每亩",
        context_snapshot={"algorithm_inputs": {}},
    )
    actual = _algorithm_inputs(request, algorithm_key)
    assert actual == {
        "dose_control_mode": "USER_RANGE",
        "min_rate_kg_per_mu": pytest.approx(8.1),
        "max_rate_kg_per_mu": pytest.approx(9.75),
    }


def test_vague_user_range_intent_blocks_eligibility_without_guessing():
    request = AgriculturalRoutingRequest(
        user_query="我想少施一点",
        farm_id="farm-1",
        field_id="field-1",
        season_id="season-1",
        context_snapshot={"algorithm_inputs": {}},
    )
    asset = RoutingAssetSummary(asset_id="asset-1", classification="RGB_IMAGE")
    missing = _required_missing("rgb_fertilization", request, [asset])
    assert [item.field for item in missing] == ["min_rate_kg_per_mu", "max_rate_kg_per_mu"]


@pytest.mark.parametrize(
    "adapter,raw",
    [
        (
            RgbFertilizationAdapter(),
            {"result": {"stats": {
                "average_rate_kg_per_mu": 10, "dose_control_mode": "USER_RANGE",
                "requested_min_rate_kg_per_mu": 8, "requested_max_rate_kg_per_mu": 12,
                "actual_min_rate_kg_per_mu": 8, "actual_mean_rate_kg_per_mu": 10,
                "actual_max_rate_kg_per_mu": 12, "zone_map_preserved": True,
                "spatial_order_preserved": True,
            }}},
        ),
        (
            MultispectralFertilizationAdapter(),
            {"result": {"stats": {
                "mean_rate_kg_per_mu": 10, "prescription_unit": "kg/mu",
                "dose_control_mode": "USER_RANGE", "requested_min_rate_kg_per_mu": 8,
                "requested_max_rate_kg_per_mu": 12, "actual_min_rate_kg_per_mu": 8,
                "actual_mean_rate_kg_per_mu": 10, "actual_max_rate_kg_per_mu": 12,
                "zone_map_preserved": True, "spatial_order_preserved": True,
            }}},
        ),
        (
            SatelliteFertilizationAdapter(),
            {"statistics": {
                "mean_rate_kg_per_mu": 10, "dose_control_mode": "USER_RANGE",
                "requested_min_rate_kg_per_mu": 8, "requested_max_rate_kg_per_mu": 12,
                "actual_min_rate_kg_per_mu": 8, "actual_mean_rate_kg_per_mu": 10,
                "actual_max_rate_kg_per_mu": 12, "zone_map_preserved": True,
                "spatial_order_preserved": True,
            }, "prescription_semantics": {"prescription_unit": "kg/mu"}},
        ),
    ],
)
def test_three_result_summaries_expose_same_user_constraint_semantics(adapter, raw):
    summary = adapter.map_success(raw).summary
    assert summary["unit"] == "kg/mu"
    assert summary["dose_control_mode"] == "USER_RANGE"
    assert summary["requested_min_rate_kg_per_mu"] == 8
    assert summary["requested_max_rate_kg_per_mu"] == 12
    assert summary["actual_mean_rate_kg_per_mu"] == 10
    assert summary["zone_map_preserved"] is True
    assert summary["spatial_order_preserved"] is True


def test_multispectral_result_reads_user_range_from_nested_live_service_contract():
    summary = MultispectralFertilizationAdapter().map_success(
        {
            "result": {
                "stats": {
                    "mean_rate_kg_per_mu": 8.52,
                    "prescription_unit": "kg/mu",
                    "dose_control": {
                        "mode": "USER_RANGE",
                        "requested": {
                            "min_rate_kg_per_mu": 8.1,
                            "max_rate_kg_per_mu": 9.75,
                        },
                        "actual_execution": {
                            "min_kg_per_mu": 8.24,
                            "mean_kg_per_mu": 8.52,
                            "max_kg_per_mu": 9.03,
                        },
                        "zone_map_preserved": True,
                        "spatial_order_preserved": True,
                    },
                }
            }
        }
    ).summary

    assert summary["dose_control_mode"] == "USER_RANGE"
    assert summary["requested_min_rate_kg_per_mu"] == pytest.approx(8.1)
    assert summary["requested_max_rate_kg_per_mu"] == pytest.approx(9.75)
    assert summary["actual_min_rate_kg_per_mu"] == pytest.approx(8.24)
    assert summary["actual_mean_rate_kg_per_mu"] == pytest.approx(8.52)
    assert summary["actual_max_rate_kg_per_mu"] == pytest.approx(9.03)
    assert summary["zone_map_preserved"] is True
    assert summary["spatial_order_preserved"] is True
