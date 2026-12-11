"""Adopt the real seven-table PostgreSQL schema as the migration baseline.

Revision ID: 0001_legacy_pg7
Revises: None

This is a MIGRATION ADOPTION BASELINE, not a claim that the historical schema
was created by Alembic.  On an empty database it recreates the schema captured
read-only from rice_agent_platform on 2026-08-10.  An existing database may be
stamped only through the fingerprint-guarded adoption tool.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from migrations.revision_helpers import require_empty_tables

revision: str = "0001_legacy_pg7"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REVISION_AUDIT = {
    "purpose": "MIGRATION_ADOPTION_BASELINE for the real legacy PG7 schema",
    "tables_created": [
        "organizations",
        "users",
        "farms",
        "fields",
        "growing_seasons",
        "soil_sample_points",
        "farm_operation_records",
    ],
    "columns_changed": [],
    "indexes": "30 non-constraint indexes captured from the legacy PostgreSQL schema",
    "constraints": "7 primary keys, 6 unique constraints, and 15 foreign keys from the legacy fingerprint",
    "data_preconditions": ["empty database, or guarded stamp after an exact legacy fingerprint match"],
    "upgrade_behavior": "creates the captured legacy schema only on an empty PostgreSQL/PostGIS database",
    "downgrade_behavior": "drops the seven baseline tables; isolated-test use only",
    "reversibility": "SCHEMA_REVERSIBLE_DATA_DESTRUCTIVE",
    "risk_level": "HIGH",
}


CREATE_TABLES = (
    """
    CREATE TABLE public.organizations (
        id character varying(64) NOT NULL,
        name character varying(200) NOT NULL,
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
    """
    CREATE TABLE public.users (
        id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        username character varying(120) NOT NULL,
        display_name character varying(120),
        role character varying(60) NOT NULL,
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
    """
    CREATE TABLE public.farms (
        id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        name character varying(200) NOT NULL,
        province character varying(80),
        city character varying(80),
        district character varying(80),
        address character varying(300),
        centroid_lon double precision,
        centroid_lat double precision,
        geom public.geometry(Point,4326),
        created_by character varying(64),
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
    """
    CREATE TABLE public.fields (
        id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        farm_id character varying(64) NOT NULL,
        name character varying(200) NOT NULL,
        area_mu double precision,
        centroid_lon double precision,
        centroid_lat double precision,
        boundary_geojson text,
        geom public.geometry(MultiPolygon,4326),
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL,
        field_code character varying(160),
        source_file character varying(500),
        source_layer character varying(200),
        need_manual_review boolean DEFAULT false NOT NULL
    )
    """,
    """
    CREATE TABLE public.growing_seasons (
        id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        farm_id character varying(64) NOT NULL,
        field_id character varying(64),
        year integer NOT NULL,
        crop character varying(80) NOT NULL,
        season_name character varying(160) NOT NULL,
        variety_name character varying(160),
        cultivation_method character varying(160),
        sowing_date date,
        transplanting_date date,
        status character varying(60) NOT NULL,
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
    """
    CREATE TABLE public.soil_sample_points (
        id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        farm_id character varying(64) NOT NULL,
        field_id character varying(64),
        season_id character varying(64),
        sample_code character varying(160) NOT NULL,
        raw_code character varying(160),
        admin_code_sample_id character varying(160),
        lon double precision NOT NULL,
        lat double precision NOT NULL,
        geom public.geometry(Point,4326),
        geom_wkt text,
        projected_x double precision,
        projected_y double precision,
        ph double precision,
        organic_matter_g_kg double precision,
        alkali_hydrolyzable_n_mg_kg double precision,
        available_k_mg_kg double precision,
        available_p_mg_kg double precision,
        total_n_g_kg double precision,
        total_k_g_kg double precision,
        total_p_g_kg double precision,
        source_file character varying(500),
        sampled_at date,
        confidence_level character varying(40) NOT NULL,
        need_manual_review boolean NOT NULL,
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
    """
    CREATE TABLE public.farm_operation_records (
        operation_id character varying(64) NOT NULL,
        org_id character varying(64) NOT NULL,
        farm_id character varying(64) NOT NULL,
        field_id character varying(64) NOT NULL,
        season_id character varying(64),
        crop character varying(80) NOT NULL,
        crop_stage character varying(120),
        operation_type character varying(80) NOT NULL,
        operation_date date NOT NULL,
        title character varying(200) NOT NULL,
        description text,
        operation_method text,
        materials_used text,
        target_problem text,
        observed_condition text,
        weather_condition character varying(160),
        area_affected_mu double precision,
        operator_name character varying(120),
        attachments_summary text,
        source_type character varying(40) NOT NULL,
        related_algorithm_task_id character varying(64),
        related_result_id character varying(64),
        related_source_id character varying(64),
        confidence_level character varying(40) NOT NULL,
        review_status character varying(40) NOT NULL,
        created_by character varying(64) NOT NULL,
        updated_by character varying(64),
        is_deleted boolean NOT NULL,
        deleted_at timestamp without time zone,
        created_at timestamp without time zone NOT NULL,
        updated_at timestamp without time zone NOT NULL
    )
    """,
)


CONSTRAINTS = (
    "ALTER TABLE ONLY public.organizations ADD CONSTRAINT organizations_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.organizations ADD CONSTRAINT organizations_name_key UNIQUE (name)",
    "ALTER TABLE ONLY public.users ADD CONSTRAINT users_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.users ADD CONSTRAINT users_username_key UNIQUE (username)",
    "ALTER TABLE ONLY public.farms ADD CONSTRAINT farms_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.farms ADD CONSTRAINT uq_farms_org_name UNIQUE (org_id, name)",
    "ALTER TABLE ONLY public.fields ADD CONSTRAINT fields_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.fields ADD CONSTRAINT uq_fields_farm_name UNIQUE (farm_id, name)",
    "ALTER TABLE ONLY public.growing_seasons ADD CONSTRAINT growing_seasons_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.growing_seasons ADD CONSTRAINT uq_growing_seasons_scope UNIQUE (farm_id, field_id, year, season_name)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_pkey PRIMARY KEY (id)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_sample_code_key UNIQUE (sample_code)",
    "ALTER TABLE ONLY public.farm_operation_records ADD CONSTRAINT farm_operation_records_pkey PRIMARY KEY (operation_id)",
)


INDEXES = (
    "CREATE INDEX ix_users_org_id ON public.users USING btree (org_id)",
    "CREATE INDEX ix_farms_org_id ON public.farms USING btree (org_id)",
    "CREATE INDEX ix_farms_org_name ON public.farms USING btree (org_id, name)",
    "CREATE INDEX ix_fields_farm_id ON public.fields USING btree (farm_id)",
    "CREATE INDEX ix_fields_org_farm ON public.fields USING btree (org_id, farm_id)",
    "CREATE INDEX ix_fields_org_id ON public.fields USING btree (org_id)",
    "CREATE INDEX ix_growing_seasons_farm_id ON public.growing_seasons USING btree (farm_id)",
    "CREATE INDEX ix_growing_seasons_field_id ON public.growing_seasons USING btree (field_id)",
    "CREATE INDEX ix_growing_seasons_org_farm_year ON public.growing_seasons USING btree (org_id, farm_id, year)",
    "CREATE INDEX ix_growing_seasons_org_id ON public.growing_seasons USING btree (org_id)",
    "CREATE INDEX ix_soil_sample_points_farm_id ON public.soil_sample_points USING btree (farm_id)",
    "CREATE INDEX ix_soil_sample_points_farm_sample ON public.soil_sample_points USING btree (farm_id, sample_code)",
    "CREATE INDEX ix_soil_sample_points_field_id ON public.soil_sample_points USING btree (field_id)",
    "CREATE INDEX ix_soil_sample_points_org_farm_field ON public.soil_sample_points USING btree (org_id, farm_id, field_id)",
    "CREATE INDEX ix_soil_sample_points_org_id ON public.soil_sample_points USING btree (org_id)",
    "CREATE INDEX ix_soil_sample_points_season_id ON public.soil_sample_points USING btree (season_id)",
    "CREATE INDEX ix_farm_operation_records_created_by ON public.farm_operation_records USING btree (created_by)",
    "CREATE INDEX ix_farm_operation_records_date ON public.farm_operation_records USING btree (org_id, operation_date)",
    "CREATE INDEX ix_farm_operation_records_farm_id ON public.farm_operation_records USING btree (farm_id)",
    "CREATE INDEX ix_farm_operation_records_field_id ON public.farm_operation_records USING btree (field_id)",
    "CREATE INDEX ix_farm_operation_records_is_deleted ON public.farm_operation_records USING btree (is_deleted)",
    "CREATE INDEX ix_farm_operation_records_operation_date ON public.farm_operation_records USING btree (operation_date)",
    "CREATE INDEX ix_farm_operation_records_operation_type ON public.farm_operation_records USING btree (operation_type)",
    "CREATE INDEX ix_farm_operation_records_org_id ON public.farm_operation_records USING btree (org_id)",
    "CREATE INDEX ix_farm_operation_records_related_algorithm_task_id ON public.farm_operation_records USING btree (related_algorithm_task_id)",
    "CREATE INDEX ix_farm_operation_records_related_result_id ON public.farm_operation_records USING btree (related_result_id)",
    "CREATE INDEX ix_farm_operation_records_related_source_id ON public.farm_operation_records USING btree (related_source_id)",
    "CREATE INDEX ix_farm_operation_records_scope ON public.farm_operation_records USING btree (org_id, farm_id, field_id, season_id)",
    "CREATE INDEX ix_farm_operation_records_season_id ON public.farm_operation_records USING btree (season_id)",
    "CREATE INDEX ix_farm_operation_records_type ON public.farm_operation_records USING btree (org_id, operation_type)",
)


FOREIGN_KEYS = (
    "ALTER TABLE ONLY public.users ADD CONSTRAINT users_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.farms ADD CONSTRAINT farms_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.fields ADD CONSTRAINT fields_farm_id_fkey FOREIGN KEY (farm_id) REFERENCES public.farms(id)",
    "ALTER TABLE ONLY public.fields ADD CONSTRAINT fields_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.growing_seasons ADD CONSTRAINT growing_seasons_farm_id_fkey FOREIGN KEY (farm_id) REFERENCES public.farms(id)",
    "ALTER TABLE ONLY public.growing_seasons ADD CONSTRAINT growing_seasons_field_id_fkey FOREIGN KEY (field_id) REFERENCES public.fields(id)",
    "ALTER TABLE ONLY public.growing_seasons ADD CONSTRAINT growing_seasons_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_farm_id_fkey FOREIGN KEY (farm_id) REFERENCES public.farms(id)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_field_id_fkey FOREIGN KEY (field_id) REFERENCES public.fields(id)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.soil_sample_points ADD CONSTRAINT soil_sample_points_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.growing_seasons(id)",
    "ALTER TABLE ONLY public.farm_operation_records ADD CONSTRAINT farm_operation_records_farm_id_fkey FOREIGN KEY (farm_id) REFERENCES public.farms(id)",
    "ALTER TABLE ONLY public.farm_operation_records ADD CONSTRAINT farm_operation_records_field_id_fkey FOREIGN KEY (field_id) REFERENCES public.fields(id)",
    "ALTER TABLE ONLY public.farm_operation_records ADD CONSTRAINT farm_operation_records_org_id_fkey FOREIGN KEY (org_id) REFERENCES public.organizations(id)",
    "ALTER TABLE ONLY public.farm_operation_records ADD CONSTRAINT farm_operation_records_season_id_fkey FOREIGN KEY (season_id) REFERENCES public.growing_seasons(id)",
)


def upgrade() -> None:
    for statement in (*CREATE_TABLES, *CONSTRAINTS, *INDEXES, *FOREIGN_KEYS):
        op.execute(statement)


def downgrade() -> None:
    tables = (
        "farm_operation_records",
        "soil_sample_points",
        "growing_seasons",
        "fields",
        "users",
        "farms",
        "organizations",
    )
    require_empty_tables(op.get_bind(), tables, revision=revision)
    for table in tables:
        op.drop_table(table, schema="public")
