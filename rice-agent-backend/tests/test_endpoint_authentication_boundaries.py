from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app
from app.routers import eval as eval_router
from app.routers import health as health_router
from app.schemas.eval import EvalSummaryResponse


@pytest.fixture()
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def _identity_headers(role: str) -> dict[str, str]:
    return {
        "X-User-Id": f"endpoint-boundary-{role}",
        "X-Role": role,
    }


def test_lightweight_health_remains_public_when_identity_fixture_is_disabled(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "test_identity_fixture_enabled", False)

    response = client.get("/api/health")

    assert response.status_code == 200, response.text
    assert response.json()["mode"] == "lightweight"


def test_declared_public_endpoints_remain_available_in_production(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "rice_agent_environment", "production")
    monkeypatch.setattr(settings, "dev_identity_override_enabled", True)

    health = client.get("/api/health")
    recommendation = client.get(
        "/api/algorithm-registry/recommendations/fertilizer-prescription",
        params={"has_rgb_imagery": True},
    )

    assert health.status_code == 200, health.text
    assert recommendation.status_code == 200, recommendation.text


@pytest.mark.parametrize(
    ("method", "path", "request_kwargs"),
    [
        ("GET", "/api/health/deep", {}),
        ("GET", "/api/eval-summary", {}),
        ("POST", "/api/search", {"json": {"query": "rice"}}),
        ("POST", "/api/rule-check", {"json": {"query": "check rice rule"}}),
        (
            "POST",
            "/api/speech/transcribe",
            {"files": {"audio": ("sample.wav", b"RIFF-test", "audio/wav")}},
        ),
        ("POST", "/api/web-evidence/search", {"json": {"query": "rice"}}),
    ],
)
def test_protected_endpoints_reject_missing_identity_when_test_fixture_is_disabled(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    method: str,
    path: str,
    request_kwargs: dict[str, Any],
) -> None:
    monkeypatch.setattr(settings, "test_identity_fixture_enabled", False)

    response = client.request(method, path, **request_kwargs)

    assert response.status_code == 401, response.text
    assert response.json()["detail"] == "test identity fixture is disabled"
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.parametrize("role", ["user", "org_admin"])
@pytest.mark.parametrize("path", ["/api/health/deep", "/api/eval-summary"])
def test_non_platform_users_cannot_access_platform_endpoints(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    path: str,
) -> None:
    def fail_if_called(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("privileged service work must not run before authorization")

    monkeypatch.setattr(health_router, "_run_check", fail_if_called)
    monkeypatch.setattr(eval_router.eval_service, "eval_summary", fail_if_called)

    response = client.get(path, headers=_identity_headers(role))

    assert response.status_code == 403, response.text
    assert response.json()["detail"] == "platform administrator privilege is required"


@pytest.mark.parametrize("role", ["platform_manager", "platform_admin"])
@pytest.mark.parametrize("path", ["/api/health/deep", "/api/eval-summary"])
def test_platform_roles_can_access_platform_endpoints(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    role: str,
    path: str,
) -> None:
    monkeypatch.setattr(health_router, "_run_check", lambda *_args, **_kwargs: ("ok", None))
    monkeypatch.setattr(
        eval_router.eval_service,
        "eval_summary",
        lambda **_kwargs: EvalSummaryResponse(
            request_id="endpoint-boundary-eval",
            collection="test",
            total_chunks=0,
            total_sources=0,
            avg_retrieval_score=0.0,
            eval_cases=0,
            hit_rate_top5=0.0,
            generated_at="2026-08-10T00:00:00+00:00",
        ),
    )

    response = client.get(path, headers=_identity_headers(role))

    assert response.status_code == 200, response.text
