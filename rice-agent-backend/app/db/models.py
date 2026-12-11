from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import UserDefinedType

from app.db.base import Base


class GeometryPoint(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geometry(Point, 4326)"


@compiles(GeometryPoint, "postgresql")
def _compile_geometry_postgresql(type_: GeometryPoint, compiler, **kw: object) -> str:
    return "geometry(Point, 4326)"


@compiles(GeometryPoint, "sqlite")
def _compile_geometry_sqlite(type_: GeometryPoint, compiler, **kw: object) -> str:
    return "TEXT"


class GeometryMultiPolygon(UserDefinedType):
    cache_ok = True

    def get_col_spec(self, **kw: object) -> str:
        return "geometry(MultiPolygon, 4326)"


@compiles(GeometryMultiPolygon, "postgresql")
def _compile_multipolygon_postgresql(type_: GeometryMultiPolygon, compiler, **kw: object) -> str:
    return "geometry(MultiPolygon, 4326)"


@compiles(GeometryMultiPolygon, "sqlite")
def _compile_multipolygon_sqlite(type_: GeometryMultiPolygon, compiler, **kw: object) -> str:
    return "TEXT"


def utc_now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)


class SourceAuthority(Base):
    __tablename__ = 'source_authorities'
    version: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    active_key: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    source_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source_ref: Mapped[str] = mapped_column(String(256), nullable=False)
    source_version: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    confirmed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    confirmer_role: Mapped[str] = mapped_column(String(60), nullable=False)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    invalidated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    invalidation_reason: Mapped[Optional[str]] = mapped_column(String(256), nullable=True)
    invalidated_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    __table_args__ = (UniqueConstraint('active_key', name='uq_source_authority_active'),
                     Index('ix_source_authority_history', 'org_id', 'kind', 'resource_id'))


class Organization(Base, TimestampMixin):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, unique=True)

    farms: Mapped[list["Farm"]] = relationship(back_populates="organization")


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    display_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    role: Mapped[str] = mapped_column(String(60), default="user", nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)


class UserFarmAssignment(Base, TimestampMixin):
    __tablename__ = "user_farm_assignments"

    assignment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    role_on_farm: Mapped[str] = mapped_column(String(60), default="viewer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("org_id", "user_id", "farm_id", name="uq_user_farm_assignment"),
        Index("ix_user_farm_assignments_scope", "org_id", "user_id", "is_active"),
    )


class UserFieldAssignment(Base, TimestampMixin):
    __tablename__ = "user_field_assignments"

    assignment_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("users.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[str] = mapped_column(String(64), ForeignKey("fields.id"), nullable=False, index=True)
    role_on_field: Mapped[str] = mapped_column(String(60), default="viewer", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("org_id", "user_id", "field_id", name="uq_user_field_assignment"),
        Index("ix_user_field_assignments_scope", "org_id", "user_id", "farm_id", "is_active"),
    )


class Farm(Base, TimestampMixin):
    __tablename__ = "farms"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    province: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    district: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    centroid_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    centroid_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    geom: Mapped[Optional[str]] = mapped_column(GeometryMultiPolygon(), nullable=True)
    created_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    organization: Mapped[Organization] = relationship(back_populates="farms")
    fields: Mapped[list["Field"]] = relationship(back_populates="farm")
    seasons: Mapped[list["GrowingSeason"]] = relationship(back_populates="farm")
    soil_sample_points: Mapped[list["SoilSamplePoint"]] = relationship(back_populates="farm")

    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_farms_org_name"),
        Index("ix_farms_org_name", "org_id", "name"),
    )


class Field(Base, TimestampMixin):
    __tablename__ = "fields"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_code: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    area_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    centroid_lon: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    centroid_lat: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    boundary_geojson: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    geom: Mapped[Optional[str]] = mapped_column(GeometryMultiPolygon(), nullable=True)
    source_file: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source_layer: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    need_manual_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    farm: Mapped[Farm] = relationship(back_populates="fields")

    __table_args__ = (
        UniqueConstraint("farm_id", "name", name="uq_fields_farm_name"),
        UniqueConstraint("farm_id", "field_code", name="uq_fields_farm_code"),
        Index("ix_fields_org_farm", "org_id", "farm_id"),
    )


class AlgorithmSubmission(Base, TimestampMixin):
    """Durable request reservation; no task is dispatched before this commits."""
    __tablename__ = "algorithm_submissions"
    reservation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    input_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    unresolved_fingerprint: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tool: Mapped[str] = mapped_column(String(64), nullable=False)
    mode: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_result_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    task_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    result_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    envelope_json: Mapped[str] = mapped_column(Text, nullable=False)
    outcome_json: Mapped[str] = mapped_column(Text, nullable=False)
    __table_args__ = (
        UniqueConstraint('org_id', 'user_id', 'idempotency_key', name='uq_submission_key'),
        UniqueConstraint('org_id', 'user_id', 'request_id', name='uq_submission_request'),
        UniqueConstraint('org_id', 'user_id', 'unresolved_fingerprint', name='uq_submission_unresolved'),
    )


class GrowingSeason(Base, TimestampMixin):
    __tablename__ = "growing_seasons"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True, index=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    crop: Mapped[str] = mapped_column(String(80), default="rice", nullable=False)
    season_name: Mapped[str] = mapped_column(String(160), nullable=False)
    variety_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    cultivation_method: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    sowing_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    transplanting_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(60), default="active", nullable=False)

    farm: Mapped[Farm] = relationship(back_populates="seasons")

    __table_args__ = (
        UniqueConstraint("farm_id", "field_id", "year", "season_name", name="uq_growing_seasons_scope"),
        Index("ix_growing_seasons_org_farm_year", "org_id", "farm_id", "year"),
    )


class SoilSamplePoint(Base, TimestampMixin):
    __tablename__ = "soil_sample_points"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("fields.id"), nullable=True, index=True)
    season_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("growing_seasons.id"), nullable=True, index=True)
    sample_code: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    raw_code: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    admin_code_sample_id: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    geom: Mapped[Optional[str]] = mapped_column(GeometryPoint(), nullable=True)
    geom_wkt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    projected_x: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    projected_y: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    ph: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    organic_matter_g_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    alkali_hydrolyzable_n_mg_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    available_k_mg_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    available_p_mg_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_n_g_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_k_g_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_p_g_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source_file: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    sampled_at: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    confidence_level: Mapped[str] = mapped_column(String(40), default="medium", nullable=False)
    need_manual_review: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    farm: Mapped[Farm] = relationship(back_populates="soil_sample_points")

    __table_args__ = (
        Index("ix_soil_sample_points_farm_sample", "farm_id", "sample_code"),
        Index("ix_soil_sample_points_org_farm_field", "org_id", "farm_id", "field_id"),
    )


class CultivationSamplingBinding(Base, TimestampMixin):
    """Explicit effective sample selected for one field and production season."""

    __tablename__ = "cultivation_sampling_bindings"

    binding_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[str] = mapped_column(String(64), ForeignKey("fields.id"), nullable=False, index=True)
    season_id: Mapped[str] = mapped_column(String(64), ForeignKey("growing_seasons.id"), nullable=False, index=True)
    sampling_point_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("soil_sample_points.id"), nullable=False, index=True
    )
    created_by: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=False, index=True
    )
    updated_by: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("users.id"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("org_id", "field_id", "season_id", name="uq_cultivation_sampling_binding_scope"),
        Index("ix_cultivation_sampling_binding_scope", "org_id", "farm_id", "field_id", "season_id"),
    )


class FarmOperationRecord(Base, TimestampMixin):
    __tablename__ = "farm_operation_records"

    operation_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[str] = mapped_column(String(64), ForeignKey("fields.id"), nullable=False, index=True)
    season_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("growing_seasons.id"), nullable=True, index=True)
    crop: Mapped[str] = mapped_column(String(80), default="rice", nullable=False)
    crop_stage: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    operation_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    operation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    operation_method: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    materials_used: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_problem: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    observed_condition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    weather_condition: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    area_affected_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    operator_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    attachments_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    related_algorithm_task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    related_result_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    related_source_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    confidence_level: Mapped[str] = mapped_column(String(40), default="unreviewed", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_farm_operation_records_scope", "org_id", "farm_id", "field_id", "season_id"),
        Index("ix_farm_operation_records_date", "org_id", "operation_date"),
        Index("ix_farm_operation_records_type", "org_id", "operation_type"),
    )


class FertilizerApplicationRecord(Base, TimestampMixin):
    __tablename__ = "fertilizer_application_records"

    fertilizer_record_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    farm_id: Mapped[str] = mapped_column(String(64), ForeignKey("farms.id"), nullable=False, index=True)
    field_id: Mapped[str] = mapped_column(String(64), ForeignKey("fields.id"), nullable=False, index=True)
    season_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("growing_seasons.id"), nullable=True, index=True)
    crop: Mapped[str] = mapped_column(String(80), default="rice", nullable=False)
    crop_stage: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    application_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    fertilizer_stage: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fertilizer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    fertilizer_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    nutrient_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    application_method: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    amount_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    amount_unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    area_applied_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    total_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    operator_name: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    weather_condition: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    field_condition: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    related_algorithm_task_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    related_result_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    related_operation_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    followed_recommendation: Mapped[str] = mapped_column(String(40), default="unknown", nullable=False)
    deviation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(40), default="medium", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="draft", nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    updated_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_fertilizer_application_records_scope", "org_id", "farm_id", "field_id", "season_id"),
        Index("ix_fertilizer_application_records_date", "org_id", "application_date"),
        Index("ix_fertilizer_application_records_stage", "org_id", "fertilizer_stage"),
        Index("ix_fertilizer_application_records_review", "org_id", "review_status"),
    )


class KnowledgeDocument(Base, TimestampMixin):
    __tablename__ = "knowledge_documents"

    document_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    source_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    asset_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)
    original_file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(80), default="OTHER", nullable=False, index=True)
    crop: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    region: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    authors: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    publisher_or_organization: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    standard_number: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    language: Mapped[str] = mapped_column(String(40), default="zh-CN", nullable=False)
    knowledge_status: Mapped[str] = mapped_column(String(40), default="CANDIDATE", nullable=False, index=True)
    ingestion_status: Mapped[str] = mapped_column(String(40), default="UPLOADED", nullable=False, index=True)
    current_version_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_knowledge_documents_scope_status", "org_id", "knowledge_status", "ingestion_status"),
    )


class KnowledgeDocumentVersion(Base, TimestampMixin):
    __tablename__ = "knowledge_document_versions"

    version_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=False, index=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), default="application/pdf", nullable=False)
    storage_name: Mapped[str] = mapped_column(String(300), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    parser_type: Mapped[str] = mapped_column(String(80), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(80), nullable=False)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    vector_index_status: Mapped[str] = mapped_column(String(60), default="NOT_REQUESTED", nullable=False)
    ocr_status: Mapped[str] = mapped_column(String(60), default="NOT_REQUIRED", nullable=False)
    supersedes_version_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)

    __table_args__ = (
        UniqueConstraint("org_id", "file_sha256", name="uq_knowledge_version_org_sha256"),
        UniqueConstraint("document_id", "version_number", name="uq_knowledge_version_number"),
    )


class KnowledgePage(Base, TimestampMixin):
    __tablename__ = "knowledge_pages"

    page_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=False, index=True)
    document_version_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=False, index=True)
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    extracted_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    text_length: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    extraction_status: Mapped[str] = mapped_column(String(40), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    page_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    warnings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    text_source: Mapped[str] = mapped_column(String(40), default="NATIVE", nullable=False)
    ocr_provider: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ocr_version: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    __table_args__ = (
        UniqueConstraint("document_version_id", "page_number", name="uq_knowledge_page_number"),
    )


class KnowledgeChunk(Base, TimestampMixin):
    __tablename__ = "knowledge_chunks"

    chunk_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=False, index=True)
    document_version_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=False, index=True)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_estimate: Mapped[int] = mapped_column(Integer, nullable=False)
    heading: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    section_path: Mapped[Optional[str]] = mapped_column(String(600), nullable=True)
    parser_version: Mapped[str] = mapped_column(String(80), nullable=False)
    chunker_version: Mapped[str] = mapped_column(String(80), nullable=False)
    metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    vector_index_status: Mapped[str] = mapped_column(String(60), default="NOT_INDEXED", nullable=False)

    __table_args__ = (
        UniqueConstraint("document_version_id", "chunk_hash", name="uq_knowledge_chunk_hash"),
        UniqueConstraint("document_version_id", "chunk_index", name="uq_knowledge_chunk_index"),
    )


class KnowledgeIngestionTask(Base, TimestampMixin):
    __tablename__ = "knowledge_ingestion_tasks"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=False, index=True)
    document_version_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=False, index=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), default="QUEUED", nullable=False, index=True)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_step: Mapped[str] = mapped_column(String(80), default="queued", nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    warnings_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class AgronomicRule(Base, TimestampMixin):
    __tablename__ = "agronomic_rules"

    rule_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    rule_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    crop: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    current_version_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)


class AgronomicRuleVersion(Base, TimestampMixin):
    __tablename__ = "agronomic_rule_versions"

    rule_version_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rule_id: Mapped[str] = mapped_column(String(64), ForeignKey("agronomic_rules.rule_id"), nullable=False, index=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    rule_version: Mapped[int] = mapped_column(Integer, nullable=False)
    rule_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    crop: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    region: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    variety_or_group: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    planting_mode: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    growth_stage: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    condition_expression: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    recommendation_type: Mapped[str] = mapped_column(String(100), nullable=False)
    value_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    value_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    unit: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    rate_basis: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    fertilizer_product: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    nutrient_percent: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    prohibited_conditions: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    warning_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_document_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=True, index=True)
    source_document_version_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=True, index=True)
    source_page_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_page_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_chunk_ids_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="CANDIDATE", nullable=False, index=True)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    extraction_model: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    extraction_prompt_version: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    supersedes_rule_version_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        UniqueConstraint("rule_id", "rule_version", name="uq_agronomic_rule_version"),
        Index("ix_agronomic_rules_applicability", "org_id", "review_status", "rule_type", "crop", "region"),
    )


class AgronomicRuleEvidence(Base, TimestampMixin):
    __tablename__ = "agronomic_rule_evidence"

    evidence_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    rule_version_id: Mapped[str] = mapped_column(String(64), ForeignKey("agronomic_rule_versions.rule_version_id"), nullable=False, index=True)
    document_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_documents.document_id"), nullable=False, index=True)
    document_version_id: Mapped[str] = mapped_column(String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=False, index=True)
    page_start: Mapped[int] = mapped_column(Integer, nullable=False)
    page_end: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_id: Mapped[Optional[str]] = mapped_column(String(64), ForeignKey("knowledge_chunks.chunk_id"), nullable=True, index=True)
    evidence_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_agronomic_rule_evidence_trace", "rule_version_id", "document_version_id", "page_start"),
    )


class RiceVarietyImportBatch(Base):
    """Immutable source-batch envelope for structured rice-variety candidates."""

    __tablename__ = "rice_variety_import_batch"

    import_batch_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    batch_code: Mapped[str] = mapped_column(String(160), nullable=False)
    dataset_type: Mapped[str] = mapped_column(String(160), nullable=False)
    crop: Mapped[str] = mapped_column(String(80), default="rice", nullable=False, index=True)
    region: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    source_origin_status: Mapped[str] = mapped_column(String(80), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(80), nullable=False)
    usage_rights: Mapped[str] = mapped_column(String(160), nullable=False)
    characteristics_file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cultivation_file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), default="RAW", nullable=False, index=True)
    dry_run_summary: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    import_summary: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("org_id", "batch_code", name="uq_rice_variety_batch_org_code"),
    )


class RiceVarietySourceFile(Base):
    __tablename__ = "rice_variety_source_file"

    source_file_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    import_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    file_role: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    original_file_name: Mapped[str] = mapped_column(String(300), nullable=False)
    stored_reference: Mapped[str] = mapped_column(String(500), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    sheet_name: Mapped[str] = mapped_column(String(200), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False)
    header_snapshot: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("import_batch_id", "file_role", "file_sha256", name="uq_rice_variety_source_file"),
    )


class RiceVarietyRawRow(Base):
    __tablename__ = "rice_variety_raw_row"

    raw_row_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    import_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    source_file_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_source_file.source_file_id"), nullable=False, index=True
    )
    sheet_name: Mapped[str] = mapped_column(String(200), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_payload: Mapped[str] = mapped_column(Text, nullable=False)
    raw_row_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    ingestion_status: Mapped[str] = mapped_column(String(40), default="RAW", nullable=False, index=True)
    normalization_status: Mapped[str] = mapped_column(String(40), default="RAW", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("source_file_id", "sheet_name", "source_row_number", name="uq_rice_variety_source_row"),
    )


class RiceVariety(Base, TimestampMixin):
    __tablename__ = "rice_variety"

    variety_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    canonical_name: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    variety_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    indica_japonica_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    hybrid_type: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    entity_status: Mapped[str] = mapped_column(String(40), default="CANDIDATE", nullable=False, index=True)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("org_id", "normalized_name", name="uq_rice_variety_org_normalized_name"),
    )


class RiceVarietyNameObservation(Base):
    __tablename__ = "rice_variety_name_observation"

    name_observation_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    variety_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=True, index=True
    )
    raw_name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    normalized_name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    source_raw_row_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_raw_row.raw_row_id"), nullable=False, index=True
    )
    observation_type: Mapped[str] = mapped_column(String(80), nullable=False)
    match_status: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    match_reason: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)

    __table_args__ = (
        UniqueConstraint("source_raw_row_id", "raw_name", name="uq_rice_variety_name_observation"),
    )


class RiceVarietyAlias(Base):
    __tablename__ = "rice_variety_alias"

    alias_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    variety_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=True, index=True
    )
    alias_name: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    alias_type: Mapped[str] = mapped_column(String(80), default="ALIAS_CANDIDATE", nullable=False)
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NEEDS_REVIEW", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class RiceVarietyApproval(Base):
    __tablename__ = "rice_variety_approval"

    approval_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    variety_id: Mapped[str] = mapped_column(String(128), ForeignKey("rice_variety.variety_id"), nullable=False, index=True)
    approval_number: Mapped[str] = mapped_column(String(240), nullable=False, index=True)
    approval_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    approval_region: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("variety_id", "approval_number", "approval_region", name="uq_rice_variety_approval"),
    )


class RiceVarietyCharacteristicVersion(Base):
    __tablename__ = "rice_variety_characteristic_version"

    characteristic_version_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    variety_id: Mapped[str] = mapped_column(String(128), ForeignKey("rice_variety.variety_id"), nullable=False, index=True)
    approval_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_approval.approval_id"), nullable=True, index=True
    )
    source_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    growth_duration_days: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    plant_height_cm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    effective_panicles_per_mu_10k: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    grains_per_panicle: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    seed_setting_rate_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    thousand_grain_weight_g: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    disease_resistance_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    milled_rice_rate_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    chalky_grain_rate_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    chalkiness_degree_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gel_consistency_mm: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    amylose_content_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    grain_length_width_ratio: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    characteristic_text_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    value_details: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)


class RiceVarietyCultivationParameterVersion(Base):
    __tablename__ = "rice_variety_cultivation_parameter_version"

    parameter_version_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    variety_id: Mapped[str] = mapped_column(String(128), ForeignKey("rice_variety.variety_id"), nullable=False, index=True)
    source_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    production_trial_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    region_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    region_code_candidate: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    yield_kg_per_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    sowing_window_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transplanting_window_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seedling_age_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    machine_seedling_age_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seed_rate_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seed_rate_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    seed_rate_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    seed_rate_unit: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    planting_density_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    basic_seedling_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pure_nitrogen_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pure_nitrogen_min_kg_per_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pure_nitrogen_max_kg_per_mu: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    npk_ratio_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    base_tillering_panicle_ratio_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    field_drying_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    seedling_management_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transplanting_management_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fertilization_management_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    water_management_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    pest_disease_management_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    condition_branches: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    value_details: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)
    quality_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        Index(
            "ix_rice_variety_cultivation_lookup",
            "variety_id",
            "production_trial_year",
            "region_code_candidate",
            "review_status",
        ),
    )


class RiceVarietyRecordLink(Base):
    __tablename__ = "rice_variety_record_link"

    link_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    characteristic_raw_row_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_raw_row.raw_row_id"), nullable=True, index=True
    )
    cultivation_raw_row_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_raw_row.raw_row_id"), nullable=True, index=True
    )
    variety_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=True, index=True
    )
    match_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    match_reason: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    review_status: Mapped[str] = mapped_column(String(40), default="NORMALIZED", nullable=False, index=True)


class RiceVarietyDataIssue(Base):
    __tablename__ = "rice_variety_data_issue"

    issue_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    import_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    source_file_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_source_file.source_file_id"), nullable=True, index=True
    )
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    variety_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=True, index=True
    )
    issue_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    field_name: Mapped[Optional[str]] = mapped_column(String(200), nullable=True, index=True)
    raw_values: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    severity: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(40), default="OPEN", nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    recommended_action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class RiceVarietyReviewBatch(Base):
    """Deterministic, organization-scoped queue of varieties selected for review."""

    __tablename__ = "rice_variety_review_batch"

    review_batch_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    import_batch_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety_import_batch.import_batch_id"), nullable=False, index=True
    )
    batch_code: Mapped[str] = mapped_column(String(180), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    status: Mapped[str] = mapped_column(String(40), default="PENDING_REVIEW", nullable=False, index=True)
    selection_policy_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    shortlist_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    excluded_high_risk_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    statistics_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint("org_id", "batch_code", name="uq_rice_variety_review_batch_org_code"),
    )


class RiceVarietyEvidenceLink(Base):
    """Evidence trace for one review target without changing source candidate rows."""

    __tablename__ = "rice_variety_evidence_link"

    evidence_link_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    variety_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=False, index=True
    )
    target_entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_entity_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    review_scope: Mapped[Optional[str]] = mapped_column(String(80), nullable=True, index=True)
    evidence_status: Mapped[str] = mapped_column(String(40), default="NO_EVIDENCE", nullable=False, index=True)
    source_raw_row_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    source_document_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("knowledge_documents.document_id"), nullable=True, index=True
    )
    source_document_version_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=True, index=True
    )
    source_page_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_page_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_chunk_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    file_sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    citation_label: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    evidence_details_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        Index(
            "ix_rice_variety_evidence_target",
            "org_id",
            "variety_id",
            "target_entity_type",
            "target_entity_id",
        ),
    )


class RiceVarietyReviewDecision(Base):
    """Append-only scoped decision; one approval never promotes unrelated scopes."""

    __tablename__ = "rice_variety_review_decision"

    review_decision_id: Mapped[str] = mapped_column(String(128), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), ForeignKey("organizations.id"), nullable=False, index=True)
    review_batch_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_review_batch.review_batch_id"), nullable=True, index=True
    )
    variety_id: Mapped[str] = mapped_column(
        String(128), ForeignKey("rice_variety.variety_id"), nullable=False, index=True
    )
    target_entity_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    target_entity_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    review_scope: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(40), default="PENDING", nullable=False, index=True)
    reviewer_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    review_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_status: Mapped[str] = mapped_column(String(40), default="NO_EVIDENCE", nullable=False, index=True)
    evidence_link_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_evidence_link.evidence_link_id"), nullable=True, index=True
    )
    source_document_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("knowledge_documents.document_id"), nullable=True, index=True
    )
    source_document_version_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("knowledge_document_versions.version_id"), nullable=True, index=True
    )
    source_page_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_page_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_chunk_ids: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    effective_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    effective_to: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    original_value_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    revised_value_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    revised_unit: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    review_metadata_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    supersedes_review_decision_id: Mapped[Optional[str]] = mapped_column(
        String(128), ForeignKey("rice_variety_review_decision.review_decision_id"), nullable=True, index=True
    )
    is_engineering_fixture: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        Index(
            "ix_rice_variety_review_latest",
            "org_id",
            "variety_id",
            "target_entity_type",
            "target_entity_id",
            "review_scope",
            "created_at",
        ),
    )
