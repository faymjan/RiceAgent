import hashlib, json
from types import SimpleNamespace
import numpy as np
import pytest, rasterio
from rasterio.transform import from_bounds
from fastapi import HTTPException
from app.core.config import settings
from app.schemas.imagery import ImageryAssetResponse
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.services import (
    satellite_workflow_service as sat,
    imagery_service,
    algorithm_registry_service as registry,
    algorithm_execution_service as execution,
)
from app.services.production_submission_ports import qualify, ProductionSubmissionPorts
from app.services.algorithm_submission_service import submit
from app.adapters.algorithm_adapters import AdapterResult, SatelliteFertilizationAdapter
from app.adapters import algorithm_client
from test_cultivation_sampling_contract import cultivation_db, _headers
from test_slice1a_governed import USER

AOI = {
    "type": "Polygon",
    "coordinates": [
        [[119, 33], [119.01, 33], [119.01, 33.01], [119, 33.01], [119, 33]]
    ],
}
PARAMS = dict(
    fertilizer_type="custom",
    nitrogen_percent=46,
    DAT=30,
    crop_type="rice",
    baseline_mode="nitrogen_target",
    Ns=100,
    dose_control_mode="AUTO",
    band_mapping={"red": 1, "rededge": 2, "nir": 3},
)


def envelope():
    return SubmissionEnvelope(
        tool="satellite_fertilization",
        mode="satellite_upload",
        request_id="sat-request",
        idempotency_key="sat-key",
        assets=[{"asset_id": "sat-asset", "role": "image"}],
        scope={
            "farm_id": "farm_a",
            "season_id": "season_a",
            "fields": [{"field_id": "field_a"}],
            "geometry": AOI,
        },
        parameters=PARAMS,
    )


@pytest.fixture
def setup(cultivation_db, tmp_path, monkeypatch):
    path = tmp_path / "registered.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=20,
        height=20,
        count=3,
        dtype="uint16",
        crs="EPSG:4326",
        transform=from_bounds(119, 33, 119.02, 33.02, 20, 20),
    ) as dst:
        dst.write(np.ones((3, 20, 20), dtype="uint16") * 1000)
    asset = ImageryAssetResponse(
        org_id="org_a",
        asset_id="sat-asset",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        asset_name="Controlled satellite",
        capture_date="2026-06-01",
        file_size=path.stat().st_size,
        file_hash=hashlib.sha256(path.read_bytes()).hexdigest(),
        storage_path=str(path),
        source_type="satellite",
        created_at="2026-06-01",
        updated_at="2026-06-01",
    )
    monkeypatch.setattr(imagery_service, "get_asset", lambda _: asset)
    monkeypatch.setattr(
        settings, "algorithm_result_artifact_root", str(tmp_path / "artifacts")
    )
    monkeypatch.setattr(
        sat,
        "runtime_identity",
        lambda: {
            "commit": sat.SATELLITE_SOURCE_COMMIT,
            "entrypoint_sha256": "a" * 64,
            "provider": "element84-earth-search",
        },
    )
    monkeypatch.setattr(
        algorithm_client,
        "post_multipart",
        lambda *a, **k: {"ok": True, "raw": {"file_id": "a" * 32}},
    )
    sat.prepare_asset(asset.asset_id, USER)
    calls = []

    def execute(payload):
        calls.append(payload)
        return AdapterResult(
            status="failed",
            raw_response={"synchronous_response_confirmed": True},
            error={"message": "Controlled native failure"},
        )

    monkeypatch.setattr(sat.adapter(), "execute", execute)
    return SimpleNamespace(asset=asset, calls=calls, client=cultivation_db.client)


def checked():
    value = envelope()
    q = qualify(value, USER)
    assert q["ready"], q
    return value.model_copy(
        update={"expected_input_fingerprint": q["input_fingerprint"]}
    )


def run(value):
    return submit(value, current_user=USER, ports=ProductionSubmissionPorts(USER))


def test_sync_failure_replay_no_fake_queue_or_cancel(setup):
    value = checked()
    first = run(value)
    assert first.status == "failed"
    assert run(value).task_id == first.task_id and len(setup.calls) == 1
    task = registry.get_task(first.task_id, refresh=False, current_user=USER)
    assert [x.status for x in task.lifecycle_events] == [
        "SUBMITTING",
        "WAITING_REMOTE",
        "FAILED",
    ]
    assert not task.downstream_task_id
    with pytest.raises(HTTPException, match="SATELLITE_SYNCHRONOUS_CANCEL_UNSUPPORTED"):
        execution.cancel_task(task.task_id, current_user=USER)
    assert "file_id" in setup.calls[0] and not setup.calls[0]["_upload_files"]


def test_transport_unknown_holds_new_key(setup, monkeypatch):
    def execute(payload):
        setup.calls.append(payload)
        return AdapterResult(
            status="service_unavailable",
            raw_response={"synchronous_response_confirmed": False},
            error={"message": "timeout"},
        )

    monkeypatch.setattr(sat.adapter(), "execute", execute)
    value = checked()
    assert run(value).status == "outcome_unconfirmed"
    assert run(value).status == "outcome_unconfirmed"
    assert run(
        value.model_copy(
            update={
                "idempotency_key": "different",
                "execution_freshness": "FRESH_REQUIRED",
            }
        )
    ).status in {"blocked", "outcome_unconfirmed"}
    assert len(setup.calls) == 1


def test_stale_asset_cross_org(setup):
    setup.asset.file_hash = "0" * 64
    with pytest.raises(HTTPException):
        qualify(envelope(), USER)
    response = setup.client.post(
        "/api/agent/algorithm-tools/satellite/assets/sat-asset/prepare",
        headers=_headers("manager_b", org_id="org_b"),
    )
    assert response.status_code in {403, 404}


@pytest.mark.parametrize(
    "value",
    [
        None,
        {},
        {"type": "Point", "coordinates": [119, 33]},
        {
            "type": "Polygon",
            "coordinates": [[[190, 33], [191, 33], [191, 34], [190, 33]]],
        },
    ],
)
def test_invalid_aoi(value):
    with pytest.raises(HTTPException):
        sat.geometry(value)


def test_raw_file_id_range_blocked(setup):
    value = envelope().model_copy(
        update={"parameters": {**PARAMS, "file_id": "b" * 32}}
    )
    assert "UNSUPPORTED_BUSINESS_PARAMETER" in qualify(value, USER)["reason_codes"]
    value = envelope().model_copy(
        update={
            "parameters": {
                **PARAMS,
                "dose_control_mode": "USER_RANGE",
                "min_rate_kg_per_mu": 20,
                "max_rate_kg_per_mu": 10,
            }
        }
    )
    assert "BUSINESS_PARAMETERS_INVALID" in qualify(value, USER)["reason_codes"]


def test_source_pin(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "algorithm_result_artifact_root", str(tmp_path))
    monkeypatch.setattr(
        algorithm_client,
        "request_json",
        lambda *a, **k: {
            "ok": True,
            "raw": {"source_commit": "wrong", "source_worktree_dirty": False},
        },
    )
    with pytest.raises(HTTPException, match="SOURCE_IDENTITY"):
        sat.runtime_identity()


def test_qualitative_no_dose_metrics():
    result = SatelliteFertilizationAdapter().map_success(
        {
            "mode": "qualitative",
            "statistics": {
                "mean_rate_kg_per_mu": 3,
                "zone_stats": {"1": {"mean_rate_kg_mu": 5}},
                "valid_area_mu": 7,
            },
        }
    )
    assert (
        result.summary["unit"] == "zone_id"
        and result.summary["numeric_dose_available"] is False
    )
    assert (
        result.metrics == {"valid_area_mu": 7} and "average_rate" not in result.summary
    )


def test_http_failure_vs_transport_sanitized():
    adapter = SatelliteFertilizationAdapter()
    response = adapter.map_client_error(
        {"ok": False, "status_code": 502, "raw": {"message": "Upstream unavailable"}}
    )
    assert response.raw_response["synchronous_response_confirmed"] is True
    timeout = adapter.map_client_error(
        {
            "ok": False,
            "status_code": None,
            "message": "https://example.test/?key=TEST_SENTINEL",
            "error_type": "timeout",
        }
    )
    assert timeout.raw_response["synchronous_response_confirmed"] is False
    assert "TEST_SENTINEL" not in json.dumps(timeout.raw_response)


def test_satellite_owner_checkpoint_requires_clean_captured_identity():
    from app.services.algorithm_scientific_validity_service import assess_result

    identity = {
        "algorithm_repository_head": sat.SATELLITE_SOURCE_COMMIT,
        "algorithm_worktree_dirty": False,
        "runtime_entrypoint": "satellite_fertilizer/web_app.py",
    }
    assert (
        assess_result(
            {
                "algorithm_key": "satellite_fertilization",
                "runtime_source_identity": identity,
            }
        ).scientific_validity
        == "VALID"
    )
    assert (
        assess_result(
            {
                "algorithm_key": "satellite_fertilization",
                "runtime_source_identity": {
                    **identity,
                    "algorithm_worktree_dirty": True,
                },
            }
        ).scientific_validity
        == "VALIDITY_REVIEW_REQUIRED"
    )
    assert (
        assess_result(
            {
                "algorithm_key": "satellite_fertilization",
                "runtime_source_identity": {
                    **identity,
                    "algorithm_repository_head": "f" * 40,
                },
            }
        ).scientific_validity
        == "VALIDITY_REVIEW_REQUIRED"
    )
    # Already assessed history remains immutable.
    assert (
        assess_result(
            {
                "algorithm_key": "satellite_fertilization",
                "runtime_source_identity": identity,
                "scientific_validity": "VALIDITY_REVIEW_REQUIRED",
            }
        ).scientific_validity
        == "VALIDITY_REVIEW_REQUIRED"
    )


def test_success_artifact_reuse_fresh_and_read_only(setup, monkeypatch):
    from app.adapters import algorithm_registry_store
    from app.services import algorithm_results_service

    identity = {
        "algorithm_repository_head": sat.SATELLITE_SOURCE_COMMIT,
        "algorithm_worktree_dirty": False,
        "runtime_entrypoint": "satellite_fertilizer/web_app.py",
    }

    def execute(payload):
        setup.calls.append(payload)
        return AdapterResult(
            status="success",
            runtime_identity=identity,
            summary={"mode": "quantitative"},
            raw_response={
                "mode": "quantitative",
                "download_assets": {
                    "render": {"url": "/download/test-output.tif", "role": "map_render"}
                },
            },
        )

    monkeypatch.setattr(sat.adapter(), "execute", execute)
    monkeypatch.setattr(
        algorithm_client,
        "_download_binary",
        lambda *a, **k: {
            "ok": True,
            "content": setup.asset.file_hash.encode(),
            "content_type": "image/tiff",
        },
    )
    value = checked()
    first = run(value)
    assert first.status == "success"
    files = algorithm_results_service.get_task_result(
        first.task_id, current_user=USER
    ).result_files
    assert len(files) == 1 and files[0].status == "available"
    assert run(value).task_id == first.task_id
    reused = run(
        value.model_copy(
            update={"request_id": "read-match", "idempotency_key": "read-match"}
        )
    )
    assert reused.status == "reused" and reused.result_id == first.result_id
    fresh = run(
        value.model_copy(
            update={
                "request_id": "fresh",
                "idempotency_key": "fresh",
                "execution_freshness": "FRESH_REQUIRED",
            }
        )
    )
    assert (
        fresh.status == "success"
        and fresh.task_id != first.task_id
        and fresh.result_id != first.result_id
    )
    assert len(setup.calls) == 2
    before = len(algorithm_registry_store.load_tasks()["tasks"])
    algorithm_results_service.get_task_result(first.task_id, current_user=USER)
    assert len(algorithm_registry_store.load_tasks()["tasks"]) == before


def test_direct_unified_api_cannot_forge_file_id(setup):
    from app.schemas.algorithms import UnifiedAlgorithmTaskRequest

    with pytest.raises(HTTPException, match="SUBMISSION_PORT_REQUIRED"):
        execution.create_and_dispatch_task(
            UnifiedAlgorithmTaskRequest(
                algorithm_key="satellite_fertilization",
                farm_id="farm_a",
                season_id="season_a",
                field_id="field_a",
                asset_id="sat-asset",
                source_mode="uploaded_asset",
                inputs={"file_id": "a" * 32},
            ),
            current_user=USER,
        )
    assert not setup.calls


@pytest.mark.parametrize(
    "url",
    [
        "https://other.test/download/test.tif",
        "/download/test.tif?token=TEST_SECRET",
        "/download/../secret.tif",
        "/download/%2e%2e/secret.tif",
    ],
)
def test_untrusted_artifact_references_never_download(tmp_path, monkeypatch, url):
    monkeypatch.setattr(settings, "algorithm_result_artifact_root", str(tmp_path))
    monkeypatch.setattr(
        algorithm_client,
        "_download_binary",
        lambda *a, **k: pytest.fail("must block before download"),
    )
    with pytest.raises(HTTPException, match="REFERENCE_UNSAFE"):
        sat.cache_result_artifacts(
            AdapterResult(
                status="success",
                raw_response={"download_assets": {"render": {"url": url}}},
            )
        )


def test_qualitative_public_raw_has_no_rate_or_machine_contract():
    result = SatelliteFertilizationAdapter().map_success(
        {
            "mode": "qualitative",
            "statistics": {"mean_rate_kg_per_mu": 12},
            "dose_control_mode": "USER_RANGE",
            "download_assets": {
                "execution": {"url": "/download/machine.tif"},
                "package": {"url": "/download/machine.zip"},
                "render": {"url": "/download/zones.tif"},
            },
        }
    )
    public = json.dumps(result.raw_response)
    assert "mean_rate_kg" not in public and "USER_RANGE" not in public
    assert "machine.tif" not in public and "machine.zip" not in public
    assert (
        result.raw_response["download_assets"]["render"]["url"] == "/download/zones.tif"
    )
