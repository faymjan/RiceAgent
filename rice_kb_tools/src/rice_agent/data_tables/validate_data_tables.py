"""Core validation logic for Topic 6 data tables."""

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.rice_agent.data_tables.schema_registry import TableSchema, match_schema


@dataclass
class CheckResult:
    file_path: str
    table_name: str
    check_type: str
    level: str  # PASS / WARNING / ERROR
    message: str


def validate_file(filepath: Path, is_mock: bool = False) -> list[CheckResult]:
    results = []
    fname = filepath.name

    schema = match_schema(fname)
    if schema is None:
        results.append(CheckResult(
            file_path=str(filepath), table_name="unknown",
            check_type="schema_match", level="WARNING",
            message=f"No schema found for file: {fname}",
        ))
        return results

    table_name = schema.table_name

    # 1. File exists
    if not filepath.exists():
        results.append(CheckResult(
            file_path=str(filepath), table_name=table_name,
            check_type="file_exists", level="ERROR",
            message="File does not exist",
        ))
        return results
    results.append(CheckResult(
        file_path=str(filepath), table_name=table_name,
        check_type="file_exists", level="PASS", message="",
    ))

    # 2. Required sheets
    try:
        xl = pd.ExcelFile(filepath)
    except Exception as e:
        results.append(CheckResult(
            file_path=str(filepath), table_name=table_name,
            check_type="read_excel", level="ERROR",
            message=f"Cannot read Excel: {e}",
        ))
        return results

    sheet_names = xl.sheet_names
    has_data_sheet = "data" in sheet_names
    has_dict_sheet = "dictionary" in sheet_names

    if not is_mock:
        for sheet in schema.required_sheets:
            if sheet in sheet_names:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="sheet_exists", level="PASS",
                    message=f"Sheet '{sheet}' exists",
                ))
            else:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="sheet_exists", level="ERROR",
                    message=f"Missing required sheet: '{sheet}'",
                ))

    # Read data sheet
    if has_data_sheet:
        data_df = pd.read_excel(xl, sheet_name="data")
    elif not is_mock:
        return results
    else:
        data_df = pd.read_excel(xl, sheet_name=0)

    data_cols = list(data_df.columns)

    # 3. Dictionary sheet fields
    if has_dict_sheet:
        dict_df = pd.read_excel(xl, sheet_name="dictionary")
        dict_cols = list(dict_df.columns)
        for req_field in schema.dictionary_required_fields:
            if req_field in dict_cols:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="dictionary_field", level="PASS",
                    message=f"Dictionary has field '{req_field}'",
                ))
            else:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="dictionary_field", level="ERROR",
                    message=f"Dictionary missing field: '{req_field}'",
                ))

        # 10. Dictionary field_name coverage
        if "field_name" in dict_cols:
            dict_field_names = set(dict_df["field_name"].dropna().astype(str).tolist())
            for col in data_cols:
                if col not in dict_field_names:
                    results.append(CheckResult(
                        file_path=str(filepath), table_name=table_name,
                        check_type="dictionary_coverage", level="WARNING",
                        message=f"Data column '{col}' not documented in dictionary",
                    ))
    elif not is_mock:
        pass  # already reported as missing sheet

    # 4. Required fields in data sheet
    missing_required = [f for f in schema.required_fields if f not in data_cols]
    if missing_required:
        results.append(CheckResult(
            file_path=str(filepath), table_name=table_name,
            check_type="required_fields", level="ERROR",
            message=f"Data sheet missing required fields: {missing_required}",
        ))
    else:
        results.append(CheckResult(
            file_path=str(filepath), table_name=table_name,
            check_type="required_fields", level="PASS",
            message="All required fields present",
        ))

    # 5. Required fields not empty
    if len(data_df) > 0:
        for rf in schema.required_fields:
            if rf not in data_cols:
                continue
            null_count = data_df[rf].isna().sum()
            if null_count > 0:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="required_not_empty", level="ERROR",
                    message=f"Field '{rf}' has {null_count} empty value(s)",
                ))

    # 6. Primary key not empty
    pk = schema.primary_key
    if pk and pk in data_cols and len(data_df) > 0:
        pk_nulls = data_df[pk].isna().sum()
        if pk_nulls > 0:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="primary_key_not_empty", level="ERROR",
                message=f"Primary key '{pk}' has {pk_nulls} empty value(s)",
            ))
        else:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="primary_key_not_empty", level="PASS",
                message=f"Primary key '{pk}' has no empty values",
            ))

        # 7. Primary key uniqueness
        dup_count = data_df[pk].duplicated().sum()
        if dup_count > 0:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="primary_key_unique", level="ERROR",
                message=f"Primary key '{pk}' has {dup_count} duplicate(s)",
            ))
        else:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="primary_key_unique", level="PASS",
                message=f"Primary key '{pk}' is unique",
            ))

    # 8 & 9. Mock-specific checks
    if is_mock:
        if "data_status" not in data_cols:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="mock_data_status_exists", level="ERROR",
                message="Mock file missing 'data_status' field",
            ))
        else:
            results.append(CheckResult(
                file_path=str(filepath), table_name=table_name,
                check_type="mock_data_status_exists", level="PASS",
                message="Mock file has 'data_status' field",
            ))
            non_mock = data_df[data_df["data_status"] != "mock"]
            if len(non_mock) > 0:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="mock_data_status_value", level="ERROR",
                    message=f"{len(non_mock)} row(s) have data_status != 'mock'",
                ))
            else:
                results.append(CheckResult(
                    file_path=str(filepath), table_name=table_name,
                    check_type="mock_data_status_value", level="PASS",
                    message="All rows have data_status='mock'",
                ))

    return results


def validate_directory(dir_path: Path, is_mock: bool = False) -> list[CheckResult]:
    results = []
    if not dir_path.exists():
        results.append(CheckResult(
            file_path=str(dir_path), table_name="",
            check_type="directory_exists", level="ERROR",
            message=f"Directory does not exist: {dir_path}",
        ))
        return results

    xlsx_files = sorted(dir_path.glob("*.xlsx"))
    if not xlsx_files:
        results.append(CheckResult(
            file_path=str(dir_path), table_name="",
            check_type="files_found", level="WARNING",
            message="No .xlsx files found in directory",
        ))
        return results

    for fp in xlsx_files:
        results.extend(validate_file(fp, is_mock=is_mock))

    return results
