from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest


# These overrides are applied before test modules import app.core.config.  They
# make a local developer .env incapable of routing pytest to production data or
# external providers.
_TEST_ROOT = Path(tempfile.mkdtemp(prefix="rice_agent_backend_pytest_")).resolve()
_ISOLATED_DATABASE_URL = f"sqlite:///{(_TEST_ROOT / 'platform.sqlite3').as_posix()}"

_ISOLATED_ENVIRONMENT = {
    "RICE_AGENT_ENVIRONMENT": "test",
    "TEST_IDENTITY_FIXTURE_ENABLED": "true",
    "DEV_IDENTITY_OVERRIDE_ENABLED": "false",
    "V1_DATABASE_AUTH_ENABLED": "false",
    "V1_CONTROLLED_AUTH_ENABLED": "false",
    "RICE_AGENT_DATABASE_URL": _ISOLATED_DATABASE_URL,
    "RICE_AGENT_SQLITE_PATH": str(_TEST_ROOT / "platform.sqlite3"),
    "MILVUS_HOST": "127.0.0.1",
    "MILVUS_PORT": "1",
    "MILVUS_COLLECTION": "__pytest_isolated__",
    "OPENAI_API_KEY": "",
    "OPENAI_BASE_URL": "http://127.0.0.1:1/v1",
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "RAG_MODEL_LOCAL_PATH": "",
    "RAG_MODEL_LOCAL_ONLY": "true",
    "RAG_PRELOAD_EMBEDDING_MODEL": "false",
    "KNOWLEDGE_LIVE_VECTOR_INDEX_ENABLED": "false",
    "WEB_SEARCH_PROVIDER": "mock",
    "WEB_SEARCH_API_KEY": "",
    "SPEECH_PROVIDER": "mock",
    "XUNFEI_APP_ID": "",
    "XUNFEI_API_KEY": "",
    "XUNFEI_API_SECRET": "",
    "ALGORITHM_API_KEY": "",
    "ALGORITHM_HUB_BASE_URL": "",
    "CULTIVATION_ALGORITHM_BASE_URL": "",
    "PHENOLOGY_ALGORITHM_BASE_URL": "",
    "RGB_ALGORITHM_BASE_URL": "",
    "MULTISPECTRAL_ALGORITHM_BASE_URL": "",
    "SATELLITE_ALGORITHM_BASE_URL": "",
    "RGB_FERTILIZER_BASE_URL": "",
    "UAV_MULTISPECTRAL_BASE_URL": "",
    "SATELLITE_FERTILIZER_BASE_URL": "",
    "RICE_PHENOLOGY_BASE_URL": "",
    "IMAGERY_STORAGE_ROOT": str(_TEST_ROOT / "imagery"),
    "IMAGERY_REGISTRY_INDEX_PATH": str(_TEST_ROOT / "imagery_registry" / "index.json"),
    "CHAT_FILE_STORAGE_ROOT": str(_TEST_ROOT / "chat_files"),
    "KNOWLEDGE_STORAGE_ROOT": str(_TEST_ROOT / "knowledge"),
    "ALGORITHM_REGISTRY_SERVICES_PATH": str(_TEST_ROOT / "algorithm_registry" / "services.json"),
    "ALGORITHM_REGISTRY_TASKS_PATH": str(_TEST_ROOT / "algorithm_registry" / "tasks.json"),
    "ALGORITHM_REGISTRY_RESULTS_PATH": str(_TEST_ROOT / "algorithm_registry" / "results.json"),
    "ALGORITHM_REGISTRY_RESULT_FILES_PATH": str(_TEST_ROOT / "algorithm_registry" / "result_files.json"),
    "ALGORITHM_ROUTING_TRACES_PATH": str(_TEST_ROOT / "algorithm_registry" / "routing_traces.json"),
    "ALGORITHM_RESULT_CONFLICT_TRACES_PATH": str(
        _TEST_ROOT / "algorithm_registry" / "result_conflict_traces.json"
    ),
}

os.environ.update(_ISOLATED_ENVIRONMENT)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--run-postgres-migrations",
        action="store_true",
        default=False,
        help="run destructive-only-to-ephemeral PostgreSQL migration integration tests",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if config.getoption("--run-postgres-migrations"):
        return
    selected: list[pytest.Item] = []
    deselected: list[pytest.Item] = []
    for item in items:
        (deselected if item.get_closest_marker("postgres_migration") else selected).append(item)
    if deselected:
        config.hook.pytest_deselected(items=deselected)
        items[:] = selected


def pytest_configure(config: pytest.Config) -> None:
    from app.core.config import settings

    if not settings.rice_agent_database_url.startswith("sqlite:///"):
        raise pytest.UsageError("pytest database isolation failed: SQLite is required")
    if settings.openai_api_key:
        raise pytest.UsageError("pytest external-service isolation failed: OPENAI_API_KEY must be empty")
    if settings.milvus_collection != "__pytest_isolated__":
        raise pytest.UsageError("pytest Milvus isolation failed: isolated collection name is required")
    if settings.milvus_port != 1:
        raise pytest.UsageError("pytest Milvus isolation failed: unreachable sentinel port is required")
    if settings.knowledge_live_vector_index_enabled:
        raise pytest.UsageError("pytest Milvus isolation failed: live vector indexing must be disabled")


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    # The exact target was created by tempfile.mkdtemp above and never comes
    # from user configuration.  Open Windows handles may defer some cleanup.
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)
