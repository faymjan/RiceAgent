from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.adapters import algorithm_client, algorithm_registry_store
from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services import algorithm_registry_service


SERVICE_API_KEY = "test-algorithm-service-key"


def _headers(user_id: str, role: str = "farm_admin", org_id: str = "org_a") -> dict[str, str]:
    return {
        "X-Org-Id": org_id,
        "X-User-Id": user_id,
        "X-Role": role,
        "X-API-Key": SERVICE_API_KEY,
    }


@pytest.fixture()
def ingestion_db(tmp_path: Path, monkeypatch):
    registry_dir = tmp_path / "algorithm_registry"
    monkeypatch.setattr(settings, "algorithm_registry_services_path", str(registry_dir / "services.json"))
    monkeypatch.setattr(settings, "algorithm_registry_tasks_path", str(registry_dir / "tasks.json"))
    monkeypatch.setattr(settings, "algorithm_registry_results_path", str(registry_dir / "results.json"))
    monkeypatch.setattr(settings, "algorithm_registry_result_files_path", str(registry_dir / "result_files.json"))
    monkeypatch.setattr(settings, "algorithm_api_key", SERVICE_API_KEY)

    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="base_user", org_id="org_a", username="base_user", role="farm_admin"),
                User(id="ordinary_user", org_id="org_a", username="ordinary_user", role="user"),
                User(id="platform_user", org_id="org_a", username="platform_user", role="platform_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_other", org_id="org_a", name="Farm Other"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", field_code="A001", name="Field A"),
                Field(
                    id="field_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_code="O001",
                    name="Field Other",
                ),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", field_code="B001", name="Field B"),
                GrowingSeason(
                    id="season_a",
                    org_id="org_a",
                    farm_id="farm_a",
                    field_id="field_a",
                    year=2026,
                    season_name="2026 Rice",
                ),
                GrowingSeason(
                    id="season_other",
                    org_id="org_a",
                    farm_id="farm_other",
                    field_id="field_other",
                    year=2026,
                    season_name="2026 Other",
                ),
                GrowingSeason(
                    id="season_b",
                    org_id="org_b",
                    farm_id="farm_b",
                    field_id="field_b",
                    year=2026,
                    season_name="2026 Cross",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_base",
                    org_id="org_a",
                    user_id="base_user",
                    farm_id="farm_a",
                    role_on_farm="manager",
                ),
            ]
        )
        db.commit()

    tasks = {
        "rice_cultivation_plan": algorithm_registry_service.create_task(
            algorithm_id="cultivation-plan",
            downstream_task_id="cult-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            created_by="base_user",
        ),
        "rgb_fertilizer_prescription": algorithm_registry_service.create_task(
            algorithm_id="rgb-fertilizer",
            downstream_task_id="rgb-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            created_by="base_user",
        ),
        "uav_multispectral_fertilizer_prescription": algorithm_registry_service.create_task(
            algorithm_id="uav-multispectral-fertilizer",
            downstream_task_id="uav-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            created_by="base_user",
        ),
        "satellite_fertilizer_prescription": algorithm_registry_service.create_task(
            algorithm_id="satellite-fertilizer",
            downstream_task_id="sat-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_a",
            season_id="season_a",
            created_by="base_user",
        ),
        "rice_phenology_prediction": algorithm_registry_service.create_task(
            algorithm_id="rice-phenology",
            downstream_task_id="phenology-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_a",
            field_id="field_a",
            season_id="season_a",
            created_by="base_user",
        ),
        "other_rgb": algorithm_registry_service.create_task(
            algorithm_id="rgb-fertilizer",
            downstream_task_id="rgb-other-job",
            status="finished",
            pct=100,
            message="finished",
            source_module="test",
            org_id="org_a",
            farm_id="farm_other",
            field_id="field_other",
            season_id="season_other",
            created_by="platform_user",
        ),
    }
    try:
        yield SimpleNamespace(tasks=tasks)
    finally:
        reset_engine()


def _scope(**overrides):
    value = {
        "org_id": "org_a",
        "farm_id": "farm_a",
        "field_id": "field_a",
        "season_id": "season_a",
    }
    value.update(overrides)
    return value


def _summary_payload(algorithm_key: str, task_id: str, **overrides):
    result_type = "phenology_prediction" if algorithm_key == "rice_phenology_prediction" else (
        "cultivation_plan" if algorithm_key == "rice_cultivation_plan" else "fertilizer_prescription"
    )
    payload = {
        "registry_task_id": task_id,
        "algorithm_key": algorithm_key,
        "algorithm_version": "v-test",
        "job_id": f"{algorithm_key}-job",
        "external_task_id": {
            "rice_cultivation_plan": "cult-job",
            "rgb_fertilizer_prescription": "rgb-job",
            "uav_multispectral_fertilizer_prescription": "uav-job",
            "satellite_fertilizer_prescription": "sat-job",
            "rice_phenology_prediction": "phenology-job",
        }.get(algorithm_key, "external-job"),
        "result_type": result_type,
        "scope": (
            _scope(field_id=None, aoi_scope={"type": "Polygon"})
            if algorithm_key == "satellite_fertilizer_prescription"
            else _scope()
        ),
        "summary": {"headline": "result ready"},
        "numeric_result_allowed": True,
        "review_required": True,
        "confidence_level": "medium",
        "blocked_actions": ["summary_blocked_action"],
        "limitations": ["summary limitation"],
        "artifacts": [
            {
                "artifact_type": "prescription_map",
                "display_name": "处方图",
                "file_name": "prescription.tif",
                "public_download_path": "/api/download/result/prescription.tif",
                "storage_uri": "s3://private-bucket/internal/prescription.tif",
                "internal_base_url": "http://127.0.0.1:18001",
                "mime_type": "image/tiff",
                "size_bytes": 128,
                "checksum_sha256": "abc123",
            }
        ],
    }
    payload.update(overrides)
    return payload


def test_valid_summaries_can_be_ingested_for_all_registered_algorithms(ingestion_db):
    client = TestClient(app)
    for algorithm_key in {
        "rice_phenology_prediction",
        "rice_cultivation_plan",
        "rgb_fertilizer_prescription",
        "uav_multispectral_fertilizer_prescription",
        "satellite_fertilizer_prescription",
    }:
        response = client.post(
            "/api/algorithm-results/ingest-summary",
            json=_summary_payload(algorithm_key, ingestion_db.tasks[algorithm_key].task_id),
            headers=_headers("base_user"),
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["result_id"].startswith("alg_result_")
        assert data["registry_task_id"] == ingestion_db.tasks[algorithm_key].task_id
        task = algorithm_registry_service.get_task(
            ingestion_db.tasks[algorithm_key].task_id,
            refresh=False,
            org_id="org_a",
        )
        assert task.status == "result_ingested"


def test_unknown_algorithm_key_is_rejected(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("unknown_algorithm", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 404


def test_result_type_incompatible_with_registry_is_rejected(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            ingestion_db.tasks["rgb_fertilizer_prescription"].task_id,
            result_type="cultivation_plan",
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 422


def test_numeric_result_allowed_uses_conservative_policy(ingestion_db):
    client = TestClient(app)
    rgb = client.post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert rgb.status_code == 200, rgb.text
    assert rgb.json()["numeric_result_allowed"] is False

    phenology = client.post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rice_phenology_prediction", ingestion_db.tasks["rice_phenology_prediction"].task_id),
        headers=_headers("base_user"),
    )
    assert phenology.status_code == 200, phenology.text
    assert phenology.json()["numeric_result_allowed"] is True


def test_blocked_actions_and_limitations_are_preserved(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert "apply_fertilizer_directly" in data["blocked_actions"]
    assert "create_fertilizer_record_directly" in data["blocked_actions"]
    assert "summary_blocked_action" in data["blocked_actions"]
    assert "summary limitation" in data["limitations"]


def test_storage_uri_and_internal_url_do_not_appear_in_api_or_store(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert "s3://private-bucket" not in response.text
    assert "127.0.0.1" not in response.text

    stored = Path(settings.algorithm_registry_results_path).read_text(encoding="utf-8")
    assert "s3://private-bucket" not in stored
    assert "127.0.0.1" not in stored


def test_external_user_headers_cannot_replace_service_credential(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers={"X-Org-Id": "org_a", "X-User-Id": "platform_user", "X-Role": "platform_admin"},
    )
    assert response.status_code == 401
    assert algorithm_registry_store.load_results()["results"] == {}


def test_invalid_service_credential_is_rejected(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers={"X-API-Key": "wrong-key"},
    )
    assert response.status_code == 401
    assert algorithm_registry_store.load_results()["results"] == {}


def test_service_summary_scope_must_match_registry_task(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            ingestion_db.tasks["other_rgb"].task_id,
            external_task_id="rgb-other-job",
            scope=_scope(),
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 403


def test_platform_admin_can_ingest_platform_scope_result(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            ingestion_db.tasks["other_rgb"].task_id,
            external_task_id="rgb-other-job",
            scope=_scope(farm_id="farm_other", field_id="field_other", season_id="season_other"),
        ),
        headers=_headers("platform_user", role="platform_admin"),
    )
    assert response.status_code == 200, response.text
    assert response.json()["registry_task_id"] == ingestion_db.tasks["other_rgb"].task_id


def test_missing_scope_does_not_generate_trusted_result_id(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            ingestion_db.tasks["rgb_fertilizer_prescription"].task_id,
            scope=None,
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 422
    data = algorithm_registry_store.load_results()
    assert data["results"] == {}


def test_missing_registry_task_id_does_not_guess_result_link(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            None,
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 422
    assert algorithm_registry_store.load_results()["results"] == {}


def test_historical_task_without_ownership_fails_closed(ingestion_db):
    historical = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="historical-rgb-job",
        status="finished",
        pct=100,
        message="historical task",
        source_module="legacy_import",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
    )
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            historical.task_id,
            external_task_id="historical-rgb-job",
        ),
        headers={"X-API-Key": SERVICE_API_KEY},
    )
    assert response.status_code == 404
    assert algorithm_registry_store.load_results()["results"] == {}


def test_failed_task_cannot_generate_trusted_result(ingestion_db):
    failed = algorithm_registry_service.create_task(
        algorithm_id="rgb-fertilizer",
        downstream_task_id="rgb-failed-job",
        status="error",
        pct=20,
        message="failed",
        source_module="test",
        org_id="org_a",
        farm_id="farm_a",
        field_id="field_a",
        season_id="season_a",
        created_by="base_user",
        error_message="algorithm failed",
    )
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload(
            "rgb_fertilizer_prescription",
            failed.task_id,
            external_task_id="rgb-failed-job",
        ),
        headers=_headers("base_user"),
    )
    assert response.status_code == 409
    assert algorithm_registry_store.load_results()["results"] == {}


def test_prescription_summary_does_not_create_fertilizer_record(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert "fertilizer_record_id" not in response.text
    assert "create_fertilizer_record_directly" in response.json()["blocked_actions"]


def test_cultivation_summary_does_not_create_farm_operation_record(ingestion_db):
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rice_cultivation_plan", ingestion_db.tasks["rice_cultivation_plan"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    assert "operation_id" not in response.text
    assert "create_farm_operation_record_directly" in response.json()["blocked_actions"]


def test_artifact_metadata_is_normalized(ingestion_db):
    payload = _summary_payload(
        "rgb_fertilizer_prescription",
        ingestion_db.tasks["rgb_fertilizer_prescription"].task_id,
    )
    payload["artifacts"][0].update({
        "artifact_type": "machine_prescription_geotiff",
        "artifact_role": "machine_execution",
        "unit": "kg/mu",
        "rate_semantics": "fertilizer_product",
        "crs": "EPSG:4326",
        "nodata": -9999.0,
        "dji_package_layout": "DJI/RX/<basename>.tif|tfw|prj",
    })
    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=payload,
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
    artifact = response.json()["artifacts"][0]
    assert artifact["display_name"] == "处方图"
    assert artifact["file_name"] == "prescription.tif"
    assert artifact["checksum_sha256"] == "abc123"
    assert artifact["artifact_role"] == "machine_execution"
    assert artifact["unit"] == "kg/mu"
    assert artifact["rate_semantics"] == "fertilizer_product"
    assert artifact["crs"] == "EPSG:4326"
    assert artifact["nodata"] == -9999.0
    assert artifact["dji_package_layout"] == "DJI/RX/<basename>.tif|tfw|prj"

    files = algorithm_registry_store.load_result_files()["result_files"]
    file_record = next(iter(files.values()))
    assert file_record["storage_path"] is None
    assert file_record["download_url"] == "/api/download/result/prescription.tif"
    assert file_record["artifact_role"] == "machine_execution"
    assert file_record["unit"] == "kg/mu"
    assert file_record["crs"] == "EPSG:4326"


def test_unverified_multispectral_diagnostics_are_not_registered_as_evidence(ingestion_db):
    algorithm_key = "uav_multispectral_fertilizer_prescription"
    payload = _summary_payload(algorithm_key, ingestion_db.tasks[algorithm_key].task_id)
    payload["summary"] = {
        "pnc": 140.1,
        "nc": 3.57,
        "nni": 39.24,
        "average_rate_kg_per_mu": 10.0,
        "unit": "kg/mu",
        "unverified_diagnostics": {
            "scientific_validation_status": "UNVERIFIED",
            "values_available": False,
        },
    }
    payload["artifacts"] = [
        {
            "artifact_type": "pnc_tif",
            "artifact_role": "scientific_evidence",
            "file_name": "pnc_ms.tif",
            "public_download_path": "/api/download/result/pnc_ms.tif",
        },
        {
            "artifact_type": "machine_prescription_geotiff",
            "artifact_role": "machine_execution",
            "file_name": "rice_prescription_ms_dji.tif",
            "public_download_path": "/api/download/result/rice_prescription_ms_dji.tif",
            "unit": "kg/mu",
            "rate_semantics": "fertilizer_product",
        },
    ]

    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=payload,
        headers=_headers("base_user"),
    )

    assert response.status_code == 200, response.text
    serialized_response = response.text.lower()
    assert "pnc_ms.tif" not in serialized_response
    assert "pnc_tif" not in serialized_response
    assert "unverified" in serialized_response
    files = algorithm_registry_store.load_result_files()["result_files"]
    assert len(files) == 1
    file_record = next(iter(files.values()))
    assert file_record["file_name"] == "rice_prescription_ms_dji.tif"
    stored = Path(settings.algorithm_registry_results_path).read_text(encoding="utf-8").lower()
    assert '"pnc":' not in stored
    assert '"nc":' not in stored
    assert '"nni":' not in stored
    assert "pnc_ms.tif" not in stored


def test_ingestion_does_not_call_algorithm_service(ingestion_db, monkeypatch):
    def _fail(*args, **kwargs):
        raise AssertionError("ingestion must not call downstream algorithm service")

    monkeypatch.setattr(algorithm_client, "get_rgb_progress", _fail)
    monkeypatch.setattr(algorithm_client, "get_algorithm_hub_services", _fail)

    response = TestClient(app).post(
        "/api/algorithm-results/ingest-summary",
        json=_summary_payload("rgb_fertilizer_prescription", ingestion_db.tasks["rgb_fertilizer_prescription"].task_id),
        headers=_headers("base_user"),
    )
    assert response.status_code == 200, response.text
