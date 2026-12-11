from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.db.models import Farm, Field, GrowingSeason, Organization, User
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app


client = TestClient(app)


@pytest.fixture()
def binding_db(tmp_path: Path, monkeypatch):
    index_path = tmp_path / "imagery_registry" / "index.json"
    monkeypatch.setattr(settings, "imagery_registry_index_path", str(index_path))
    configure_database_for_tests(f"sqlite:///{tmp_path / 'platform.db'}")
    session_local = get_session_factory()
    with session_local() as db:
        db.add_all(
            [
                Organization(id="org_a", name="Org A"),
                Organization(id="org_b", name="Org B"),
                User(id="admin_a", org_id="org_a", username="admin_a", role="org_admin"),
                Farm(id="farm_a", org_id="org_a", name="Farm A"),
                Farm(id="farm_b", org_id="org_b", name="Farm B"),
                Field(id="field_a", org_id="org_a", farm_id="farm_a", name="Field A"),
                Field(id="field_b", org_id="org_b", farm_id="farm_b", name="Field B"),
                GrowingSeason(id="season_a", org_id="org_a", farm_id="farm_a", field_id=None, year=2026, season_name="Rice", crop="rice"),
                GrowingSeason(id="season_b", org_id="org_b", farm_id="farm_b", field_id="field_b", year=2026, season_name="Rice", crop="rice"),
            ]
        )
        db.commit()
    try:
        yield index_path
    finally:
        reset_engine()


def _headers() -> dict[str, str]:
    return {"X-User-Id": "admin_a", "X-Role": "org_admin", "X-Org-Id": "org_a"}


def test_binds_existing_authorized_scope_idempotently(binding_db: Path):
    payload = {"farm_id": "farm_a", "field_id": "field_a", "season_id": "season_a"}
    first = client.post("/api/imagery/registry-scope-bindings", json=payload, headers=_headers())
    assert first.status_code == 200, first.text
    assert first.json() == {**payload, "created_farm": True, "created_field": True, "created_season": True}

    data = json.loads(binding_db.read_text(encoding="utf-8"))
    assert data["farms"]["farm_a"]["org_id"] == "org_a"
    assert data["fields"]["field_a"]["farm_id"] == "farm_a"
    # The DB season is farm-wide; the registry binding is explicitly to the
    # authorized requested field and leaves the DB row unchanged.
    assert data["seasons"]["season_a"]["field_id"] == "field_a"

    second = client.post("/api/imagery/registry-scope-bindings", json=payload, headers=_headers())
    assert second.status_code == 200, second.text
    assert second.json() == {**payload, "created_farm": False, "created_field": False, "created_season": False}


def test_rejects_mixed_scope(binding_db: Path):
    response = client.post(
        "/api/imagery/registry-scope-bindings",
        json={"farm_id": "farm_a", "field_id": "field_b", "season_id": "season_b"},
        headers=_headers(),
    )
    assert response.status_code == 403
