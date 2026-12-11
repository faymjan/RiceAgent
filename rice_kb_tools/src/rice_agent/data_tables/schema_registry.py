"""Schema registry for Topic 6 data tables."""

from dataclasses import dataclass, field


DICTIONARY_REQUIRED_FIELDS = [
    "field_name",
    "field_label",
    "description",
    "required",
    "data_type",
    "allowed_values",
    "example",
    "notes",
]


@dataclass
class TableSchema:
    table_name: str
    file_pattern: str
    required_fields: list[str]
    optional_fields: list[str] = field(default_factory=list)
    primary_key: str = ""
    required_sheets: list[str] = field(default_factory=lambda: ["data", "dictionary"])
    dictionary_required_fields: list[str] = field(default_factory=lambda: list(DICTIONARY_REQUIRED_FIELDS))


SCHEMAS: dict[str, TableSchema] = {
    "variety_params": TableSchema(
        table_name="variety_params",
        file_pattern="variety_params",
        required_fields=["variety_id", "variety_name", "species_type", "growth_period_days",
                         "plant_height_cm", "tiller_capacity", "lodging_resistance",
                         "suitable_region", "source", "data_status"],
        optional_fields=["blast_resistance", "base_n_kg_per_mu"],
        primary_key="variety_id",
    ),
    "cultivation_params": TableSchema(
        table_name="cultivation_params",
        file_pattern="cultivation_params",
        required_fields=["param_id", "growth_stage", "param_name", "param_value",
                         "unit", "source", "data_status"],
        optional_fields=["lower_bound", "upper_bound", "condition"],
        primary_key="param_id",
    ),
    "soil_thresholds": TableSchema(
        table_name="soil_thresholds",
        file_pattern="soil_thresholds",
        required_fields=["threshold_id", "soil_type", "nutrient", "lower_bound",
                         "upper_bound", "unit", "action_if_below", "action_if_above",
                         "source", "data_status"],
        optional_fields=[],
        primary_key="threshold_id",
    ),
    "fertilizer_params": TableSchema(
        table_name="fertilizer_params",
        file_pattern="fertilizer_params",
        required_fields=["param_id", "growth_stage", "fertilizer_type",
                         "base_amount_kg_per_mu", "application_method",
                         "max_amount_kg_per_mu", "source", "data_status"],
        optional_fields=["n_content_pct", "adjustment_condition"],
        primary_key="param_id",
    ),
    "rule_items": TableSchema(
        table_name="rule_items",
        file_pattern="rule_items",
        required_fields=["rule_id", "rule_name", "category", "condition_expr",
                         "action", "priority", "risk_level", "source", "data_status"],
        optional_fields=["constraint"],
        primary_key="rule_id",
    ),
    "risk_boundaries": TableSchema(
        table_name="risk_boundaries",
        file_pattern="risk_boundaries",
        required_fields=["boundary_id", "risk_type", "parameter",
                         "consequence", "mitigation", "source", "data_status"],
        optional_fields=["lower_safe", "upper_safe", "unit"],
        primary_key="boundary_id",
    ),
    "case_items": TableSchema(
        table_name="case_items",
        file_pattern="case_items",
        required_fields=["case_id", "scenario", "region", "season", "problem",
                         "diagnosis", "prescription", "outcome", "source", "data_status"],
        optional_fields=["variety"],
        primary_key="case_id",
    ),
    "data_sources": TableSchema(
        table_name="data_sources",
        file_pattern="data_sources",
        required_fields=["source_id", "source_name", "source_type", "author",
                         "year", "reliability", "coverage", "data_status"],
        optional_fields=["url"],
        primary_key="source_id",
    ),
    "field_observation_schema": TableSchema(
        table_name="field_observation_schema",
        file_pattern="field_observation_schema",
        required_fields=["obs_id", "observation_date", "field_id", "growth_stage",
                         "plant_height_cm", "tiller_count_per_hill", "observer",
                         "data_status"],
        optional_fields=["leaf_color_grade", "spad_value", "pest_status", "water_depth_cm"],
        primary_key="obs_id",
    ),
    "remote_sensing_params": TableSchema(
        table_name="remote_sensing_params",
        file_pattern="remote_sensing_params",
        required_fields=["param_id", "index_name", "sensor_type", "threshold_healthy",
                         "threshold_stress", "applicable_stage", "calibration_method",
                         "limitation", "source", "data_status"],
        optional_fields=["spatial_resolution_m"],
        primary_key="param_id",
    ),
    "weather_risk_thresholds": TableSchema(
        table_name="weather_risk_thresholds",
        file_pattern="weather_risk_thresholds",
        required_fields=["threshold_id", "weather_event", "parameter", "critical_value",
                         "unit", "growth_stage", "risk_level", "consequence",
                         "mitigation", "source", "data_status"],
        optional_fields=["duration_days"],
        primary_key="threshold_id",
    ),
    "prescription_log": TableSchema(
        table_name="prescription_log",
        file_pattern="prescription_log",
        required_fields=["log_id", "prescription_date", "field_id", "growth_stage",
                         "prescription_type", "content", "basis", "risk_check_result",
                         "review_status", "data_status"],
        optional_fields=["rule_ids_applied", "reviewer"],
        primary_key="log_id",
    ),
}


def get_schema(table_name: str) -> TableSchema | None:
    return SCHEMAS.get(table_name)


def match_schema(filename: str) -> TableSchema | None:
    for schema in SCHEMAS.values():
        if schema.file_pattern in filename:
            return schema
    return None
