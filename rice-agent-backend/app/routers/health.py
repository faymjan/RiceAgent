from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import datetime, timezone
from typing import Callable

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.adapters import milvus_client
from app.core.config import settings
from app.db.session import get_engine
from app.services import authorization_service
from app.services.auth_context_service import CurrentUserContext, get_current_user_context

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    service: str
    mode: str
    checks: dict[str, str]
    version: str
    timestamp: str


class DeepHealthResponse(HealthResponse):
    warnings: list[str] = Field(default_factory=list)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@router.get("/health", response_model=HealthResponse)
def health():
    return HealthResponse(
        status="ok",
        service="rice-agent-backend",
        mode="lightweight",
        checks={"app": "ok"},
        version=settings.app_version,
        timestamp=_now(),
    )


def _run_check(name: str, fn: Callable[[], str], *, timeout_seconds: float = 2.0) -> tuple[str, str | None]:
    executor = ThreadPoolExecutor(max_workers=1)
    future = executor.submit(fn)
    try:
        return future.result(timeout=timeout_seconds), None
    except FutureTimeoutError:
        return "timeout", f"{name} health check timed out after {timeout_seconds:g}s"
    except Exception as exc:
        return "error", f"{name} health check failed: {exc}"
    finally:
        executor.shutdown(wait=False, cancel_futures=True)


def _check_database() -> str:
    engine = get_engine()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return "ok"


def _check_milvus() -> str:
    return "ok" if milvus_client.ping() else "degraded"


@router.get("/health/deep", response_model=DeepHealthResponse)
def deep_health(
    current_user: CurrentUserContext = Depends(get_current_user_context),
):
    authorization_service.require_platform_admin(current_user)
    checks: dict[str, str] = {"app": "ok"}
    warnings: list[str] = []

    database_status, database_warning = _run_check("database", _check_database, timeout_seconds=2.0)
    checks["database"] = database_status
    if database_warning:
        warnings.append(database_warning)

    milvus_status, milvus_warning = _run_check("milvus", _check_milvus, timeout_seconds=2.0)
    checks["milvus"] = milvus_status
    if milvus_warning:
        warnings.append(milvus_warning)
    elif milvus_status != "ok":
        warnings.append(
            f"milvus health check degraded for {settings.milvus_host}:{settings.milvus_port}/"
            f"{settings.milvus_collection}"
        )

    checks["algorithms"] = "skipped"
    warnings.append("algorithms health is skipped in /api/health/deep; use /api/algorithms/health for gateway details")

    checks["embedding"] = "skipped"
    warnings.append("embedding health is skipped by default to avoid model loading or HuggingFace downloads")

    status = "ok"
    if any(value in {"degraded", "timeout"} for value in checks.values()):
        status = "degraded"
    if any(value == "error" for value in checks.values()):
        status = "degraded"

    return DeepHealthResponse(
        status=status,
        service="rice-agent-backend",
        mode="deep",
        checks=checks,
        warnings=warnings,
        version=settings.app_version,
        timestamp=_now(),
    )
