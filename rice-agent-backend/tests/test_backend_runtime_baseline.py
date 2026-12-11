from __future__ import annotations

import importlib
import sys
import warnings
from importlib import metadata

from shapely.geometry import Point


def test_supported_python_runtime_is_312() -> None:
    assert sys.version_info[:2] == (3, 12)


def test_fitz_is_provided_by_pymupdf_not_standalone_distribution() -> None:
    assert metadata.version("PyMuPDF")
    providers = metadata.packages_distributions().get("fitz", [])
    assert any(provider.casefold() == "pymupdf" for provider in providers)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fitz = importlib.import_module("fitz")
    pymupdf = importlib.import_module("pymupdf")
    assert fitz.open is pymupdf.open
    try:
        metadata.version("fitz")
    except metadata.PackageNotFoundError:
        pass
    else:
        raise AssertionError("standalone fitz distribution must not be installed")


def test_required_gis_stack_performs_in_memory_crs_transform() -> None:
    import fiona
    import geopandas as gpd
    import pyproj
    import shapely

    assert fiona.__version__
    assert pyproj.__version__
    assert shapely.__version__
    points = gpd.GeoSeries([Point(118.8, 32.0)], crs="EPSG:4326")
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
    x, y = transformer.transform(points.iloc[0].x, points.iloc[0].y)
    assert points.crs is not None
    assert x > 0
    assert y > 0


def test_app_openapi_and_test_data_boundaries_are_available() -> None:
    from app.core.config import settings
    from app.db.session import get_database_url
    from app.main import app

    assert get_database_url().startswith("sqlite:///")
    assert settings.openai_api_key == ""
    assert settings.milvus_collection == "__pytest_isolated__"
    assert settings.knowledge_live_vector_index_enabled is False
    schema = app.openapi()
    assert schema["info"]["title"] == "rice-agent-backend"
    assert "/api/health" in schema["paths"]
