from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User, UserFarmAssignment
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


client = TestClient(app)


def _headers(user_id: str, role: str, org_id: str) -> dict[str, str]:
    return {"X-User-Id": user_id, "X-Role": role, "X-Org-Id": org_id}


@pytest.fixture()
def imagery_auth_db(tmp_path: Path, monkeypatch):
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))
    monkeypatch.setattr(settings, "imagery_storage_root", str(tmp_path / "imagery"))
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="admin_a", org_id="org_a", username="img_admin_a", role="platform_admin"),
                User(id="admin_b", org_id="org_b", username="img_admin_b", role="platform_admin"),
                User(id="user_a", org_id="org_a", username="img_user_a", role="user"),
                User(id="user_none", org_id="org_a", username="img_user_none", role="user"),
            ]
        )
        db.commit()
    try:
        yield SessionLocal, index_path
    finally:
        reset_engine()


def _create_scope(headers: dict[str, str], suffix: str) -> tuple[dict, dict, dict]:
    farm_response = client.post(
        "/api/imagery/farms",
        json={"farm_name": f"Farm {suffix}"},
        headers=headers,
    )
    assert farm_response.status_code == 200, farm_response.text
    farm = farm_response.json()
    field_response = client.post(
        "/api/imagery/fields",
        json={"farm_id": farm["farm_id"], "field_name": f"Field {suffix}"},
        headers=headers,
    )
    assert field_response.status_code == 200, field_response.text
    field = field_response.json()
    season_response = client.post(
        "/api/imagery/seasons",
        json={
            "farm_id": farm["farm_id"],
            "field_id": field["field_id"],
            "season_name": f"Season {suffix}",
            "year": 2026,
        },
        headers=headers,
    )
    assert season_response.status_code == 200, season_response.text
    return farm, field, season_response.json()


def _upload(
    headers: dict[str, str],
    farm: dict,
    field: dict,
    season: dict,
    *,
    content: bytes = b"same-raster",
    created_by: str | None = None,
):
    data = {
        "farm_id": farm["farm_id"],
        "field_id": field["field_id"],
        "season_id": season["season_id"],
        "asset_name": "Scoped asset",
        "capture_date": "2026-08-10",
    }
    if created_by is not None:
        data["created_by"] = created_by
    return client.post(
        "/api/imagery/assets/upload",
        data=data,
        files={"image": ("scoped.tif", content, "image/tiff")},
        headers=headers,
    )


def test_asset_detail_and_list_enforce_org_and_assignment(imagery_auth_db):
    SessionLocal, _ = imagery_auth_db
    admin_a = _headers("admin_a", "platform_admin", "org_a")
    farm, field, season = _create_scope(admin_a, "A")
    uploaded = _upload(admin_a, farm, field, season)
    assert uploaded.status_code == 200, uploaded.text
    asset_id = uploaded.json()["asset_id"]

    with SessionLocal() as db:
        db.add_all(
            [
                Farm(id=farm["farm_id"], org_id="org_a", name="Farm A"),
                Field(
                    id=field["field_id"],
                    org_id="org_a",
                    farm_id=farm["farm_id"],
                    field_code="IMG-A",
                    name="Field A",
                ),
                GrowingSeason(
                    id=season["season_id"],
                    org_id="org_a",
                    farm_id=farm["farm_id"],
                    field_id=field["field_id"],
                    year=2026,
                    season_name="Season A",
                ),
                UserFarmAssignment(
                    assignment_id="ufa_img_user_a",
                    org_id="org_a",
                    user_id="user_a",
                    farm_id=farm["farm_id"],
                    role_on_farm="viewer",
                ),
            ]
        )
        db.commit()

    allowed = client.get(
        f"/api/imagery/assets/{asset_id}",
        headers=_headers("user_a", "user", "org_a"),
    )
    unassigned = client.get(
        f"/api/imagery/assets/{asset_id}",
        headers=_headers("user_none", "user", "org_a"),
    )
    cross_org = client.get(
        f"/api/imagery/assets/{asset_id}",
        headers=_headers("admin_b", "platform_admin", "org_b"),
    )
    hidden_list = client.get(
        "/api/imagery/assets",
        headers=_headers("admin_b", "platform_admin", "org_b"),
    )

    assert allowed.status_code == 200
    assert unassigned.status_code == 403
    assert cross_org.status_code == 403
    assert hidden_list.status_code == 200
    assert hidden_list.json() == {"assets": [], "total": 0}


def test_mixed_farm_field_season_upload_is_denied(imagery_auth_db):
    admin_a = _headers("admin_a", "platform_admin", "org_a")
    farm_a, field_a, season_a = _create_scope(admin_a, "A")
    farm_b, field_b, season_b = _create_scope(admin_a, "B")

    response = _upload(admin_a, farm_a, field_b, season_b)

    assert response.status_code == 403
    assert "field" in response.text.lower()
    assert farm_b["farm_id"] != farm_a["farm_id"]
    assert field_a["field_id"] != field_b["field_id"]
    assert season_a["season_id"] != season_b["season_id"]


def test_duplicate_hash_is_scoped_and_does_not_overwrite_foreign_asset(imagery_auth_db):
    admin_a = _headers("admin_a", "platform_admin", "org_a")
    admin_b = _headers("admin_b", "platform_admin", "org_b")
    farm_a, field_a, season_a = _create_scope(admin_a, "A")
    farm_b, field_b, season_b = _create_scope(admin_b, "B")

    asset_a = _upload(admin_a, farm_a, field_a, season_a).json()
    response_b = _upload(admin_b, farm_b, field_b, season_b)

    assert response_b.status_code == 200, response_b.text
    asset_b = response_b.json()
    assert asset_b["asset_id"] != asset_a["asset_id"]
    assert asset_b["is_duplicate"] is False
    assert client.get(
        f"/api/imagery/assets/{asset_a['asset_id']}",
        headers=admin_a,
    ).status_code == 200


def test_client_cannot_set_org_owner_or_internal_paths(imagery_auth_db):
    _, index_path = imagery_auth_db
    admin_a = _headers("admin_a", "platform_admin", "org_a")
    spoofed_farm = client.post(
        "/api/imagery/farms",
        json={"farm_name": "Spoof", "org_id": "org_b", "owner_user_id": "admin_b"},
        headers=admin_a,
    )
    assert spoofed_farm.status_code == 422

    farm, field, season = _create_scope(admin_a, "A")
    spoofed_field = client.post(
        "/api/imagery/fields",
        json={
            "farm_id": farm["farm_id"],
            "field_name": "Spoof field",
            "boundary_path": "C:/secret.txt",
        },
        headers=admin_a,
    )
    assert spoofed_field.status_code == 422

    uploaded = _upload(
        admin_a,
        farm,
        field,
        season,
        created_by="admin_b",
    )
    assert uploaded.status_code == 200, uploaded.text
    public = uploaded.json()
    assert "storage_path" not in public
    assert "boundary_path" not in public
    assert "created_by" not in public
    stored = json.loads(index_path.read_text(encoding="utf-8"))["assets"][public["asset_id"]]
    assert stored["org_id"] == "org_a"
    assert stored["created_by"] == "admin_a"
