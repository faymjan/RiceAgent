from __future__ import annotations

import importlib
import io
import json
import platform
import sys
import warnings
from contextlib import redirect_stderr, redirect_stdout
from importlib import metadata
from pathlib import Path
from typing import Any


BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


DEPENDENCIES = {
    "alembic": "alembic",
    "fastapi": "fastapi",
    "starlette": "starlette",
    "pydantic": "pydantic",
    "pydantic-settings": "pydantic-settings",
    "sqlalchemy": "SQLAlchemy",
    "psycopg": "psycopg",
    "pytest": "pytest",
    "pytest-asyncio": "pytest-asyncio",
    "httpx": "httpx",
    "pymilvus": "pymilvus",
    "numpy": "numpy",
    "pandas": "pandas",
    "geopandas": "geopandas",
    "shapely": "shapely",
    "pyproj": "pyproj",
    "fiona": "fiona",
    "PyMuPDF": "PyMuPDF",
    "openpyxl": "openpyxl",
    "transformers": "transformers",
    "torch": "torch",
    "openai": "openai",
    "uvicorn": "uvicorn",
    "python-multipart": "python-multipart",
    "setuptools": "setuptools",
    "marshmallow": "marshmallow",
    "protobuf": "protobuf",
}

CORE_IMPORTS = (
    "alembic",
    "fastapi",
    "pydantic",
    "sqlalchemy",
    "psycopg",
    "pymilvus",
    "httpx",
    "geopandas",
    "shapely",
    "pyproj",
    "fiona",
    "pymupdf",
    "fitz",
    "openpyxl",
    "transformers",
    "torch",
    "openai",
    "pytest",
)


def _distribution_version(distribution: str) -> str | None:
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _import_status(module_name: str) -> dict[str, Any]:
    captured_output = io.StringIO()
    with warnings.catch_warnings(record=True) as caught, redirect_stdout(captured_output), redirect_stderr(captured_output):
        warnings.simplefilter("always")
        try:
            importlib.import_module(module_name)
        except Exception as exc:  # diagnostic boundary: preserve exact class only
            return {
                "status": "error",
                "error_type": type(exc).__name__,
                "warnings": [type(item.message).__name__ for item in caught],
                "import_output": "present" if captured_output.getvalue() else "none",
            }
    return {
        "status": "ok",
        "warnings": [type(item.message).__name__ for item in caught],
        "import_output": "present" if captured_output.getvalue() else "none",
    }


def main() -> int:
    versions = {name: _distribution_version(dist) for name, dist in DEPENDENCIES.items()}
    imports = {name: _import_status(name) for name in CORE_IMPORTS}

    fitz_providers = metadata.packages_distributions().get("fitz", [])
    standalone_fitz_version = _distribution_version("fitz")
    pymupdf_version = versions["PyMuPDF"]
    pdf_provider_ok = bool(pymupdf_version) and any(
        provider.casefold() == "pymupdf" for provider in fitz_providers
    )

    app_status: dict[str, Any]
    try:
        from app.core.config import settings
        from app.main import app

        openapi = app.openapi()
        app_status = {
            "status": "ok",
            "title": app.title,
            "route_count": len(app.routes),
            "openapi_path_count": len(openapi.get("paths", {})),
            "database_configuration": "present" if settings.rice_agent_database_url else "default_sqlite",
            "external_configuration": {
                "openai_api_key": "present" if settings.openai_api_key else "missing",
                "algorithm_api_key": "present" if settings.algorithm_api_key else "missing",
                "web_search_api_key": "present" if settings.web_search_api_key else "missing",
                "milvus_collection": "configured" if settings.milvus_collection else "missing",
            },
        }
    except Exception as exc:  # diagnostic boundary: never expose config values
        app_status = {"status": "error", "error_type": type(exc).__name__}

    python_supported = sys.version_info[:2] == (3, 12)
    imports_ok = all(item["status"] == "ok" for item in imports.values())
    overall_ok = python_supported and imports_ok and pdf_provider_ok and standalone_fitz_version is None

    payload = {
        "status": "PASS" if overall_ok else "FAIL",
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "python_supported": python_supported,
        "platform": platform.platform(),
        "architecture": platform.machine(),
        "dependency_versions": versions,
        "import_status": imports,
        "database_driver_availability": imports["psycopg"]["status"],
        "gis_import_status": {
            name: imports[name]["status"] for name in ("geopandas", "shapely", "pyproj", "fiona")
        },
        "pdf_parser_status": {
            "status": "ok" if pdf_provider_ok and standalone_fitz_version is None else "error",
            "provider_distribution": "PyMuPDF" if pdf_provider_ok else None,
            "provider_version": pymupdf_version,
            "fitz_module_providers": fitz_providers,
            "standalone_fitz_distribution": standalone_fitz_version,
        },
        "milvus_client_status": imports["pymilvus"]["status"],
        "pytest_availability": imports["pytest"]["status"],
        "app_import_and_openapi": app_status,
        "not_required_backend_dependencies": {
            "rasterio": _distribution_version("rasterio"),
            "GDAL": _distribution_version("GDAL"),
        },
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if overall_ok and app_status["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
