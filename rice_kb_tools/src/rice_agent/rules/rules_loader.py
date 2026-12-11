"""Rules loader: read rule_items and risk_boundaries from Excel into structured dicts."""

from pathlib import Path

import pandas as pd


def _clean_row(row: dict) -> dict:
    """Convert NaN to None, strip string values."""
    cleaned = {}
    for k, v in row.items():
        if pd.isna(v):
            cleaned[k] = None
        elif isinstance(v, str):
            cleaned[k] = v.strip()
        else:
            cleaned[k] = v
    return cleaned


def _is_enabled(row: dict) -> bool:
    """Check if a row is enabled (when 'enabled' field exists)."""
    val = row.get("enabled")
    if val is None:
        return True
    if isinstance(val, bool):
        return val
    s = str(val).strip().lower()
    return s in ("true", "1", "yes", "是")


def _convert_priority(val, warnings: list, context: str) -> int | None:
    """Try to convert priority to int."""
    if val is None:
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        warnings.append(f"{context}: priority value '{val}' cannot be converted to int")
        return val


def load_rule_items(file_path: str | Path, warnings: list | None = None) -> list[dict]:
    if warnings is None:
        warnings = []

    fp = Path(file_path)
    if not fp.exists():
        warnings.append(f"rule_items file not found: {fp}")
        return []

    df = pd.read_excel(fp, sheet_name=0)
    df = df.dropna(how="all")

    items = []
    disabled_count = 0
    for idx, row in df.iterrows():
        record = _clean_row(row.to_dict())
        if not _is_enabled(record):
            disabled_count += 1
            continue
        if "priority" in record:
            record["priority"] = _convert_priority(
                record["priority"], warnings,
                f"rule_items row {idx} (id={record.get('rule_id', '?')})"
            )
        items.append(record)

    if disabled_count > 0:
        warnings.append(f"rule_items: {disabled_count} disabled record(s) skipped")

    return items


def load_risk_boundaries(file_path: str | Path, warnings: list | None = None) -> list[dict]:
    if warnings is None:
        warnings = []

    fp = Path(file_path)
    if not fp.exists():
        warnings.append(f"risk_boundaries file not found: {fp}")
        return []

    df = pd.read_excel(fp, sheet_name=0)
    df = df.dropna(how="all")

    items = []
    disabled_count = 0
    for idx, row in df.iterrows():
        record = _clean_row(row.to_dict())
        if not _is_enabled(record):
            disabled_count += 1
            continue
        items.append(record)

    if disabled_count > 0:
        warnings.append(f"risk_boundaries: {disabled_count} disabled record(s) skipped")

    return items


def summarize_rules_bundle(bundle: dict) -> dict:
    rule_items = bundle.get("rule_items", [])
    risk_boundaries = bundle.get("risk_boundaries", [])

    by_rule_type = {}
    for r in rule_items:
        cat = r.get("category") or "unknown"
        by_rule_type[cat] = by_rule_type.get(cat, 0) + 1

    by_risk_level = {}
    for r in rule_items + risk_boundaries:
        level = r.get("risk_level") or r.get("risk_type") or "unknown"
        if "risk_level" in r:
            level = r["risk_level"] or "unknown"
            by_risk_level[level] = by_risk_level.get(level, 0) + 1

    by_data_status = {}
    for r in rule_items + risk_boundaries:
        status = r.get("data_status") or "unknown"
        by_data_status[status] = by_data_status.get(status, 0) + 1

    return {
        "rule_items_count": len(rule_items),
        "risk_boundaries_count": len(risk_boundaries),
        "by_rule_type": by_rule_type,
        "by_risk_level": by_risk_level,
        "by_data_status": by_data_status,
        "disabled_count": bundle.get("_disabled_count", 0),
    }


def load_rules_bundle(
    rule_items_path: str | Path,
    risk_boundaries_path: str | Path,
) -> dict:
    warnings = []

    rule_items = load_rule_items(rule_items_path, warnings)
    risk_boundaries = load_risk_boundaries(risk_boundaries_path, warnings)

    bundle = {
        "rule_items": rule_items,
        "risk_boundaries": risk_boundaries,
        "warnings": warnings,
    }
    bundle["summary"] = summarize_rules_bundle(bundle)
    return bundle
