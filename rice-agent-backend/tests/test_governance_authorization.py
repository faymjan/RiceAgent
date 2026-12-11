from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import (
    agronomic_rule_service,
    auth_context_service,
    knowledge_service,
    rice_variety_review_service,
    rice_variety_service,
)


def _current_user(role: str, *, user_id: str = "governance_test_user"):
    return auth_context_service.CurrentUserContext(
        user_id=user_id,
        org_id="org_demo",
        role=role,
        source="test_header",
    )


@pytest.fixture(autouse=True)
def _clear_auth_override():
    yield
    app.dependency_overrides.pop(auth_context_service.get_current_user_context, None)


def _use_role(role: str, *, user_id: str = "governance_test_user") -> None:
    app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: _current_user(
        role,
        user_id=user_id,
    )


def _must_not_run(*_args, **_kwargs):
    raise AssertionError("business mutation must not run before governance authorization")


def test_normal_user_cannot_upload_or_version_knowledge_document(monkeypatch):
    _use_role("user", user_id="ordinary_user")
    monkeypatch.setattr(knowledge_service, "create_document_upload", _must_not_run)

    response = TestClient(app).post(
        "/api/knowledge/documents/upload",
        files={"file": ("candidate.pdf", b"%PDF-1.4\n", "application/pdf")},
        data={"title": "unprivileged candidate", "document_id": "kb_doc_existing"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "organization governance privilege is required"


def test_normal_user_keeps_scoped_knowledge_read_access(monkeypatch):
    _use_role("user", user_id="ordinary_user")
    observed: dict[str, str] = {}

    def list_documents(_db, *, org_id: str):
        observed["org_id"] = org_id
        return {"total": 0, "items": []}

    monkeypatch.setattr(knowledge_service, "list_documents", list_documents)

    response = TestClient(app).get("/api/knowledge/documents")

    assert response.status_code == 200
    assert response.json() == {"total": 0, "items": []}
    assert observed == {"org_id": "org_demo"}


@pytest.mark.parametrize(
    ("path", "payload", "service_name"),
    [
        (
            "/api/agronomic-rules",
            {
                "rule_type": "WATER_MANAGEMENT",
                "crop": "rice",
                "recommendation_type": "guidance",
            },
            "create_candidate_rule",
        ),
        (
            "/api/agronomic-rules/ag_rule_other/review",
            {"review_status": "APPROVED"},
            "review_rule",
        ),
    ],
)
def test_normal_user_cannot_mutate_agronomic_rule_governance(
    monkeypatch,
    path: str,
    payload: dict,
    service_name: str,
):
    _use_role("user", user_id="ordinary_user")
    monkeypatch.setattr(agronomic_rule_service, service_name, _must_not_run)

    response = TestClient(app).post(path, json=payload)

    assert response.status_code == 403
    assert response.json()["detail"] == "organization governance privilege is required"


def test_normal_user_keeps_scoped_agronomic_rule_read_access(monkeypatch):
    _use_role("user", user_id="ordinary_user")
    monkeypatch.setattr(
        agronomic_rule_service,
        "list_rules",
        lambda _db, **_kwargs: {"total": 0, "items": []},
    )

    response = TestClient(app).get("/api/agronomic-rules")

    assert response.status_code == 200
    assert response.json() == {"total": 0, "items": []}


def test_platform_manager_can_create_agronomic_rule_candidate(monkeypatch):
    _use_role("platform_manager", user_id="platform_reviewer")
    observed: dict[str, str] = {}

    def create_candidate_rule(_db, *, payload, org_id: str, user_id: str):
        observed.update(org_id=org_id, user_id=user_id, rule_type=payload.rule_type)
        return {
            "rule_id": "ag_rule_authorized",
            "rule_version_id": "ag_rule_ver_authorized",
            "rule_version": 1,
            "rule_type": payload.rule_type,
            "crop": payload.crop,
            "condition_expression": {},
            "recommendation_type": payload.recommendation_type,
            "review_status": "CANDIDATE",
            "created_at": datetime.now(UTC),
        }

    monkeypatch.setattr(agronomic_rule_service, "create_candidate_rule", create_candidate_rule)

    response = TestClient(app).post(
        "/api/agronomic-rules",
        json={
            "rule_type": "WATER_MANAGEMENT",
            "crop": "rice",
            "recommendation_type": "guidance",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["review_status"] == "CANDIDATE"
    assert observed == {
        "org_id": "org_demo",
        "user_id": "platform_reviewer",
        "rule_type": "WATER_MANAGEMENT",
    }


def test_normal_user_cannot_create_variety_review_decision(monkeypatch):
    _use_role("user", user_id="ordinary_user")
    monkeypatch.setattr(rice_variety_review_service, "create_review_decision", _must_not_run)

    response = TestClient(app).post(
        "/api/rice-varieties/rv_candidate/review-decisions",
        json={
            "target_entity_type": "RICE_VARIETY",
            "target_entity_id": "rv_candidate",
            "review_scope": "VARIETY_IDENTITY",
            "decision": "APPROVED",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "organization governance privilege is required"


def test_normal_user_can_read_variety_candidates_without_governance_mutation(monkeypatch):
    _use_role("user", user_id="ordinary_user")
    monkeypatch.setattr(
        rice_variety_service,
        "list_varieties",
        lambda _db, **_kwargs: {"total": 0, "items": []},
    )

    response = TestClient(app).get("/api/rice-varieties")

    assert response.status_code == 200
    assert response.json() == {"total": 0, "items": []}


def test_platform_manager_can_submit_variety_review_decision(monkeypatch):
    _use_role("platform_manager", user_id="platform_reviewer")
    observed: dict[str, str] = {}

    def create_review_decision(
        _db,
        *,
        variety_id: str,
        org_id: str,
        reviewer_id: str,
        reviewer_role: str,
        payload,
    ):
        observed.update(
            variety_id=variety_id,
            org_id=org_id,
            reviewer_id=reviewer_id,
            reviewer_role=reviewer_role,
            decision=payload.decision.value,
        )
        return {"review_decision_id": "rv_review_authorized"}

    monkeypatch.setattr(rice_variety_review_service, "create_review_decision", create_review_decision)

    response = TestClient(app).post(
        "/api/rice-varieties/rv_candidate/review-decisions",
        json={
            "target_entity_type": "RICE_VARIETY",
            "target_entity_id": "rv_candidate",
            "review_scope": "VARIETY_IDENTITY",
            "decision": "APPROVED",
        },
    )

    assert response.status_code == 201, response.text
    assert response.json() == {"review_decision_id": "rv_review_authorized"}
    assert observed == {
        "variety_id": "rv_candidate",
        "org_id": "org_demo",
        "reviewer_id": "platform_reviewer",
        "reviewer_role": "platform_manager",
        "decision": "APPROVED",
    }
