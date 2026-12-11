from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AlgorithmResultScope(BaseModel):
    org_id: str | None = None
    farm_id: str | None = None
    field_id: str | None = None
    season_id: str | None = None
    aoi_scope: dict[str, Any] | None = None


class AlgorithmResultArtifactIn(BaseModel):
    artifact_type: str
    artifact_role: str | None = None
    display_name: str | None = None
    file_name: str | None = None
    public_download_path: str | None = None
    storage_uri: str | None = None
    internal_base_url: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    checksum_sha256: str | None = None
    unit: str | None = None
    rate_semantics: str | None = None
    crs: str | None = None
    nodata: float | None = None
    dji_package_layout: str | None = None


class AlgorithmResultSummaryIn(BaseModel):
    registry_task_id: str | None = None
    algorithm_key: str
    algorithm_version: str | None = None
    job_id: str | None = None
    external_task_id: str | None = None
    runtime_source_identity: dict[str, Any] | None = None
    result_type: str
    scope: AlgorithmResultScope | None = None
    summary: dict[str, Any] = Field(default_factory=dict)
    numeric_result_allowed: bool | None = None
    review_required: bool | None = None
    confidence_level: str | None = None
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    artifacts: list[AlgorithmResultArtifactIn] = Field(default_factory=list)


class AlgorithmResultArtifactOut(BaseModel):
    artifact_type: str
    artifact_role: str | None = None
    display_name: str
    file_name: str
    mime_type: str | None = None
    size_bytes: int | None = None
    checksum_sha256: str | None = None
    unit: str | None = None
    rate_semantics: str | None = None
    crs: str | None = None
    nodata: float | None = None
    dji_package_layout: str | None = None
    proxy_download_url: str | None = None


class AlgorithmResultIngestionResponse(BaseModel):
    result_id: str
    registry_task_id: str
    algorithm_key: str
    algorithm_id: str
    result_type: str
    status: str = "registered"
    numeric_result_allowed: bool = False
    review_required: bool = True
    confidence_level: str | None = None
    blocked_actions: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    artifacts: list[AlgorithmResultArtifactOut] = Field(default_factory=list)
    message: str = "summary ingested into business Results Registry"
