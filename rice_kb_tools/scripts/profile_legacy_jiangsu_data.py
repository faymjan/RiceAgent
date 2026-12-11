"""
Legacy Jiangsu rice-wheat Excel data profiler.

Scans .xls/.xlsx files, produces field-level statistics, detects sensitive
fields, classifies each sheet into a data layer, and writes a Markdown report
(+ optional JSON).

Usage:
    python scripts/profile_legacy_jiangsu_data.py \
        --input-dir data/raw/legacy_jiangsu \
        --output reports/legacy_jiangsu_data_profile.md
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

# ---------------------------------------------------------------------------
# Keyword sets for field classification
# ---------------------------------------------------------------------------

COORD_KEYWORDS = {"lon", "longitude", "lng", "经度", "lat", "latitude", "纬度",
                  "tx", "ty"}
COORD_X_KEYWORDS = {"x", "lon", "longitude", "lng", "经度", "tx"}
COORD_Y_KEYWORDS = {"y", "lat", "latitude", "纬度", "ty"}

DATE_KEYWORDS = {"year", "date", "time", "年", "月", "日", "日期", "年份", "doy"}

REGION_KEYWORDS = {"province", "city", "county", "district", "region",
                   "station", "stationno", "area", "行政区", "区县", "市",
                   "省", "地区", "站点"}

CROP_KEYWORDS = {"crop", "rice", "wheat", "variety", "cultivar",
                 "品种", "作物", "水稻", "小麦"}

SENSITIVE_KEYWORDS = {"password", "pwd", "pass", "telephone", "phone",
                      "mobile", "tel", "contact", "联系", "电话", "手机",
                      "密码", "用户名", "账号"}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _norm(name: str) -> str:
    """Lowercase, strip, collapse whitespace."""
    return re.sub(r"\s+", "_", str(name).strip().lower())


def _keyword_hit(col_norm: str, keywords: set[str]) -> bool:
    return any(kw in col_norm for kw in keywords)


def _mask_phone(val: str) -> str:
    s = str(val)
    if len(s) >= 7:
        return s[:3] + "****" + s[-4:]
    return "****"


def _safe_sample(series: pd.Series, col_norm: str, n: int = 3) -> list[str]:
    """Return up to n sample values; redact sensitive ones."""
    is_password = any(kw in col_norm for kw in {"password", "pwd", "pass", "密码"})
    is_phone = any(kw in col_norm for kw in {"telephone", "phone", "mobile", "tel",
                                              "电话", "手机"})
    is_account = any(kw in col_norm for kw in {"用户名", "账号"})

    samples = series.dropna().astype(str).unique()[:n].tolist()
    if is_password:
        return ["[REDACTED]"] * min(n, len(samples))
    if is_phone or is_account:
        return [_mask_phone(v) for v in samples]
    return samples


def _infer_dtype_label(series: pd.Series) -> str:
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    return "string"


def _numeric_stats(series: pd.Series) -> dict[str, Any]:
    num = pd.to_numeric(series, errors="coerce").dropna()
    if num.empty:
        return {}
    return {
        "min": round(float(num.min()), 6),
        "max": round(float(num.max()), 6),
        "mean": round(float(num.mean()), 6),
    }


def _date_stats(series: pd.Series) -> dict[str, Any]:
    try:
        dt = pd.to_datetime(series, errors="coerce").dropna()
        if dt.empty:
            return {}
        return {
            "min_date": str(dt.min().date()),
            "max_date": str(dt.max().date()),
        }
    except Exception:
        return {}


def _is_wgs84_lon(vals: pd.Series) -> bool:
    num = pd.to_numeric(vals, errors="coerce").dropna()
    return bool(not num.empty and num.between(-180, 180).all())


def _is_wgs84_lat(vals: pd.Series) -> bool:
    num = pd.to_numeric(vals, errors="coerce").dropna()
    return bool(not num.empty and num.between(-90, 90).all())


def _coord_looks_projected(vals: pd.Series) -> bool:
    num = pd.to_numeric(vals, errors="coerce").dropna()
    return bool(not num.empty and (num.abs() > 1000).any())


# ---------------------------------------------------------------------------
# Data-layer classification
# ---------------------------------------------------------------------------

def _classify_layer(fname: str, sheet: str, col_norms: list[str]) -> dict[str, Any]:
    """Heuristic layer classification based on filename + column names."""
    fn = fname.lower()
    cols = " ".join(col_norms)

    has_coord = any(_keyword_hit(c, COORD_KEYWORDS) for c in col_norms)
    has_crop = any(_keyword_hit(c, CROP_KEYWORDS) for c in col_norms)
    has_sensitive = any(_keyword_hit(c, SENSITIVE_KEYWORDS) for c in col_norms)
    has_region = any(_keyword_hit(c, REGION_KEYWORDS) for c in col_norms)
    has_html = any(kw in cols for kw in {"html", "content", "detail", "text"})
    has_param = any(kw in cols for kw in {"tbase", "topt", "phsen", "phcrit",
                                           "p1", "p2", "p3", "p4", "p5",
                                           "g1", "g2", "g3", "g4",
                                           "phint", "lnphs", "grno",
                                           "stgdur", "dtt", "daylength"})

    # File-name driven primary classification
    if any(x in fn for x in ("jscity", "jsavgweather", "jssoil", "jsweather",
                               "jstemperature")):
        primary = "regional_reference"
        secondary = []
        confidence = "high"
        reason = "Filename indicates regional/climate/soil reference data."
        can_import = False
        manual = False
        action = "Clean and load into regional_reference staging table."

    elif any(x in fn for x in ("jscrop", "rice", "wheat")):
        primary = "variety_param_candidate"
        secondary = ["regional_reference"] if has_region else []
        confidence = "medium"
        reason = "Filename indicates crop/variety or model parameter data."
        can_import = False
        manual = True
        action = "Manual review required before use as variety parameters."

    elif any(x in fn for x in ("content", "cropdetail")):
        primary = "knowledge_candidate"
        secondary = ["cultivation_case_candidate"]
        confidence = "medium"
        reason = "Likely contains text/HTML knowledge or cultivation cases."
        can_import = False
        manual = True
        action = "Clean HTML/encoding, then extract as RAG knowledge candidates."

    elif any(x in fn for x in ("jscooperative", "cooperinfo")):
        if has_sensitive:
            primary = "demo_farm_candidate"
            secondary = ["discard_or_sensitive"]
            confidence = "high"
            reason = "Cooperative/farm data with sensitive fields detected."
            can_import = False
            manual = True
            action = "Remove sensitive fields before any demo use. Do NOT import to users/organizations/farms."
        else:
            primary = "demo_farm_candidate"
            secondary = []
            confidence = "medium"
            reason = "Cooperative/farm reference data, no sensitive fields detected."
            can_import = False
            manual = True
            action = "Review and desensitize before demo use."

    else:
        # Fallback heuristics
        if has_sensitive:
            primary = "discard_or_sensitive"
            secondary = []
            confidence = "high"
            reason = "Sensitive fields detected."
            can_import = False
            manual = True
            action = "Remove or redact sensitive fields."
        elif has_coord and has_region:
            primary = "regional_reference"
            secondary = []
            confidence = "medium"
            reason = "Has coordinate and region fields."
            can_import = False
            manual = False
            action = "Review and load into regional_reference staging."
        elif has_crop or has_param:
            primary = "variety_param_candidate"
            secondary = []
            confidence = "medium"
            reason = "Has crop/variety or model parameter fields."
            can_import = False
            manual = True
            action = "Manual review required."
        elif has_html:
            primary = "knowledge_candidate"
            secondary = []
            confidence = "medium"
            reason = "Has HTML/text content fields."
            can_import = False
            manual = True
            action = "Clean HTML and extract knowledge."
        else:
            primary = "knowledge_candidate"
            secondary = []
            confidence = "low"
            reason = "Could not determine layer from filename/columns."
            can_import = False
            manual = True
            action = "Manual review required."

    return {
        "primary_layer": primary,
        "secondary_layers": secondary,
        "confidence": confidence,
        "reason": reason,
        "can_import_now": can_import,
        "recommended_next_action": action,
        "need_manual_review": manual,
    }


# ---------------------------------------------------------------------------
# Per-sheet profiling
# ---------------------------------------------------------------------------

def profile_sheet(df: pd.DataFrame, fname: str, sheet: str) -> dict[str, Any]:
    row_count = len(df)
    col_count = len(df.columns)
    dup_rows = int(df.duplicated().sum())

    columns_profile: list[dict[str, Any]] = []
    sensitive_fields: list[dict[str, str]] = []
    coord_fields: list[str] = []
    date_fields: list[str] = []
    region_fields: list[str] = []
    crop_fields: list[str] = []
    col_norms: list[str] = []

    for col in df.columns:
        col_norm = _norm(col)
        col_norms.append(col_norm)
        series = df[col]

        non_null = int(series.notna().sum())
        null_count = int(series.isna().sum())
        null_rate = round(null_count / row_count, 4) if row_count else 0.0
        unique_count = int(series.nunique(dropna=True))
        dup_count = int(non_null - unique_count) if non_null > unique_count else 0
        dtype_label = _infer_dtype_label(series)
        samples = _safe_sample(series, col_norm)

        entry: dict[str, Any] = {
            "column_name": col,
            "normalized_column_name": col_norm,
            "inferred_dtype": dtype_label,
            "non_null_count": non_null,
            "null_count": null_count,
            "null_rate": null_rate,
            "unique_count": unique_count,
            "duplicate_count": dup_count,
            "sample_values": samples,
        }

        if dtype_label in ("integer", "float"):
            entry.update(_numeric_stats(series))
        if dtype_label == "datetime" or _keyword_hit(col_norm, DATE_KEYWORDS):
            entry.update(_date_stats(series))

        # Sensitive check
        if _keyword_hit(col_norm, SENSITIVE_KEYWORDS):
            stype = "password" if any(k in col_norm for k in {"password", "pwd", "pass", "密码"}) \
                else "phone" if any(k in col_norm for k in {"telephone", "phone", "mobile", "tel", "电话", "手机"}) \
                else "account"
            sensitive_fields.append({
                "column": col,
                "sensitivity_type": stype,
                "action": "remove" if stype == "password" else "mask_or_remove",
            })
            entry["sensitive"] = True
            entry["sensitivity_type"] = stype

        if _keyword_hit(col_norm, COORD_KEYWORDS):
            coord_fields.append(col)
        if _keyword_hit(col_norm, DATE_KEYWORDS):
            date_fields.append(col)
        if _keyword_hit(col_norm, REGION_KEYWORDS):
            region_fields.append(col)
        if _keyword_hit(col_norm, CROP_KEYWORDS):
            crop_fields.append(col)

        columns_profile.append(entry)

    # Coordinate analysis
    coord_analysis: dict[str, Any] = {"has_coord_fields": bool(coord_fields)}
    if coord_fields:
        coord_analysis["coord_fields"] = coord_fields
        for cf in coord_fields:
            cn = _norm(cf)
            vals = df[cf]
            if _keyword_hit(cn, COORD_X_KEYWORDS):
                coord_analysis["lon_range"] = _numeric_stats(vals)
                coord_analysis["lon_looks_wgs84"] = _is_wgs84_lon(vals)
                coord_analysis["lon_looks_projected"] = _coord_looks_projected(vals)
            if _keyword_hit(cn, COORD_Y_KEYWORDS):
                coord_analysis["lat_range"] = _numeric_stats(vals)
                coord_analysis["lat_looks_wgs84"] = _is_wgs84_lat(vals)
                coord_analysis["lat_looks_projected"] = _coord_looks_projected(vals)

    # Date analysis
    date_analysis: dict[str, Any] = {"has_date_fields": bool(date_fields)}
    if date_fields:
        date_analysis["date_fields"] = date_fields
        year_vals: list[int] = []
        for df_col in date_fields:
            num = pd.to_numeric(df[df_col], errors="coerce").dropna()
            plausible_years = num[(num >= 1900) & (num <= 2030)]
            year_vals.extend(plausible_years.astype(int).tolist())
        if year_vals:
            date_analysis["year_range"] = [min(year_vals), max(year_vals)]
            date_analysis["is_historical"] = max(year_vals) < 2020
        date_analysis["can_use_as_current_production"] = False

    # Region analysis
    region_analysis: dict[str, Any] = {"has_region_fields": bool(region_fields)}
    if region_fields:
        region_analysis["region_fields"] = region_fields
        samples_r: list[str] = []
        for rf in region_fields[:2]:
            samples_r.extend(df[rf].dropna().astype(str).unique()[:3].tolist())
        region_analysis["sample_region_values"] = samples_r[:6]
        region_analysis["can_be_regional_reference"] = True

    # Crop/variety analysis
    crop_analysis: dict[str, Any] = {"has_crop_fields": bool(crop_fields)}
    if crop_fields:
        crop_analysis["crop_fields"] = crop_fields
        samples_c: list[str] = []
        for cf in crop_fields[:2]:
            samples_c.extend(df[cf].dropna().astype(str).unique()[:3].tolist())
        crop_analysis["sample_crop_values"] = samples_c[:6]
        crop_analysis["variety_param_candidate"] = True

    # PK candidates
    pk_candidates = [c["column_name"] for c in columns_profile
                     if c["unique_count"] == row_count and c["null_count"] == 0]

    layer = _classify_layer(fname, sheet, col_norms)

    return {
        "file_name": fname,
        "sheet_name": sheet,
        "row_count": row_count,
        "column_count": col_count,
        "duplicate_rows": dup_rows,
        "pk_candidates": pk_candidates,
        "columns": columns_profile,
        "sensitive_fields": sensitive_fields,
        "coord_analysis": coord_analysis,
        "date_analysis": date_analysis,
        "region_analysis": region_analysis,
        "crop_analysis": crop_analysis,
        "layer_classification": layer,
    }


# ---------------------------------------------------------------------------
# File reader
# ---------------------------------------------------------------------------

def read_file(path: Path) -> list[dict[str, Any]]:
    """Read all sheets from an xls/xlsx file. Returns list of sheet profiles."""
    results = []
    suffix = path.suffix.lower()
    fname = path.name

    try:
        if suffix == ".xls":
            xl = pd.ExcelFile(path, engine="xlrd")
        else:
            xl = pd.ExcelFile(path, engine="openpyxl")
    except Exception as e:
        return [{
            "file_name": fname,
            "sheet_name": None,
            "read_success": False,
            "error": str(e),
        }]

    for sheet in xl.sheet_names:
        try:
            df = xl.parse(sheet, header=0)
            # Flatten multi-level columns if any
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = ["_".join(str(c) for c in col).strip()
                               for col in df.columns]
            df.columns = [str(c) for c in df.columns]
            profile = profile_sheet(df, fname, sheet)
            profile["read_success"] = True
            profile["engine"] = "xlrd" if suffix == ".xls" else "openpyxl"
            results.append(profile)
        except Exception as e:
            results.append({
                "file_name": fname,
                "sheet_name": sheet,
                "read_success": False,
                "error": str(e),
            })

    return results


# ---------------------------------------------------------------------------
# Markdown report builder
# ---------------------------------------------------------------------------

def _md_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = " | ".join("---" for _ in headers)
    head = " | ".join(headers)
    lines = [f"| {head} |", f"| {sep} |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c) for c in row) + " |")
    return "\n".join(lines)


def build_report(all_profiles: list[dict[str, Any]], input_dir: str) -> str:
    lines: list[str] = []

    # Flatten to sheet-level
    sheets = [p for p in all_profiles if p.get("read_success", False)]
    failed = [p for p in all_profiles if not p.get("read_success", True)]

    total_files = len({p["file_name"] for p in all_profiles})
    ok_files = len({p["file_name"] for p in sheets})
    fail_files = len({p["file_name"] for p in failed})
    total_sheets = len(sheets)
    total_rows = sum(p.get("row_count", 0) for p in sheets)
    all_sensitive = [
        {"file": p["file_name"], "sheet": p["sheet_name"], **sf}
        for p in sheets for sf in p.get("sensitive_fields", [])
    ]
    layer_counts: dict[str, int] = {}
    for p in sheets:
        lc = p.get("layer_classification", {})
        pl = lc.get("primary_layer", "unknown")
        layer_counts[pl] = layer_counts.get(pl, 0) + 1

    # ---- Header ----
    lines.append("# Legacy Jiangsu Rice-Wheat Data Profile")
    lines.append("")
    lines.append(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ")
    lines.append(f"Source directory: `{input_dir}`  ")
    lines.append("")

    # ---- 1. Executive Summary ----
    lines.append("## 1. Executive Summary")
    lines.append("")
    lines.append(f"- Total files scanned: **{total_files}**")
    lines.append(f"- Successfully read: **{ok_files}**")
    lines.append(f"- Failed to read: **{fail_files}**")
    lines.append(f"- Total sheets profiled: **{total_sheets}**")
    lines.append(f"- Total rows: **{total_rows:,}**")
    lines.append(f"- Sensitive fields found: **{len(all_sensitive)}**")
    lines.append("")
    lines.append("**Data layer distribution (sheets):**")
    for layer, cnt in sorted(layer_counts.items()):
        lines.append(f"- {layer}: {cnt}")
    lines.append("")
    lines.append("> **Overall conclusion:** This is historical reference data from Jiangsu "
                 "rice-wheat systems, collected over a decade ago. It is NOT current "
                 "production data and must NOT be imported directly into rice_agent_platform.")
    lines.append("")

    # ---- 2. File Inventory ----
    lines.append("## 2. File Inventory")
    lines.append("")
    inv_headers = ["file_name", "sheets", "rows", "columns", "read_status",
                   "primary_layer", "manual_review", "sensitive_fields", "recommended_action"]
    inv_rows = []
    seen_files: dict[str, list] = {}
    for p in all_profiles:
        fn = p["file_name"]
        if fn not in seen_files:
            seen_files[fn] = []
        seen_files[fn].append(p)

    for fn, ps in seen_files.items():
        ok_ps = [p for p in ps if p.get("read_success", False)]
        fail_ps = [p for p in ps if not p.get("read_success", True)]
        if ok_ps:
            total_r = sum(p.get("row_count", 0) for p in ok_ps)
            total_c = sum(p.get("column_count", 0) for p in ok_ps)
            lc = ok_ps[0].get("layer_classification", {})
            primary = lc.get("primary_layer", "unknown")
            manual = str(lc.get("need_manual_review", False))
            sens = sum(len(p.get("sensitive_fields", [])) for p in ok_ps)
            action = lc.get("recommended_next_action", "")[:60]
            status = "OK" if not fail_ps else f"OK({len(ok_ps)})/FAIL({len(fail_ps)})"
        else:
            total_r = total_c = 0
            primary = "unknown"
            manual = "true"
            sens = 0
            action = ps[0].get("error", "")[:60]
            status = "FAILED"
        inv_rows.append([fn, len(ps), total_r, total_c, status,
                         primary, manual, sens, action])

    lines.append(_md_table(inv_headers, inv_rows))
    lines.append("")

    # ---- 3. Per-file Profile ----
    lines.append("## 3. Per-file Profile")
    lines.append("")

    for fn, ps in seen_files.items():
        lines.append(f"### {fn}")
        lines.append("")
        for p in ps:
            sname = p.get("sheet_name", "N/A")
            lines.append(f"#### Sheet: `{sname}`")
            lines.append("")
            if not p.get("read_success", False):
                lines.append(f"**Read failed:** {p.get('error', 'unknown error')}")
                lines.append("")
                continue

            lines.append(f"- row_count: {p['row_count']}")
            lines.append(f"- column_count: {p['column_count']}")
            lines.append(f"- duplicate_rows: {p['duplicate_rows']}")
            lines.append(f"- pk_candidates: {p['pk_candidates'] or 'none detected'}")
            lines.append("")

            # Columns table
            lines.append("**Columns:**")
            lines.append("")
            col_headers = ["column", "dtype", "non_null", "null_rate", "unique",
                           "sample_values", "notes"]
            col_rows = []
            for c in p["columns"]:
                notes = []
                if c.get("sensitive"):
                    notes.append(f"SENSITIVE:{c.get('sensitivity_type','')}")
                if "min" in c:
                    notes.append(f"min={c['min']} max={c['max']}")
                if "min_date" in c:
                    notes.append(f"{c['min_date']}~{c['max_date']}")
                samples_str = ", ".join(c.get("sample_values", []))[:60]
                col_rows.append([
                    c["column_name"],
                    c["inferred_dtype"],
                    c["non_null_count"],
                    f"{c['null_rate']:.1%}",
                    c["unique_count"],
                    samples_str,
                    "; ".join(notes),
                ])
            lines.append(_md_table(col_headers, col_rows))
            lines.append("")

            # Coord
            ca = p.get("coord_analysis", {})
            if ca.get("has_coord_fields"):
                lines.append("**Coordinate fields:**")
                lines.append(f"- Fields: {ca.get('coord_fields', [])}")
                if "lon_range" in ca:
                    lr = ca["lon_range"]
                    lines.append(f"- Longitude range: {lr.get('min')} ~ {lr.get('max')}")
                    lines.append(f"- Looks WGS84 lon: {ca.get('lon_looks_wgs84')}")
                    lines.append(f"- Looks projected: {ca.get('lon_looks_projected')}")
                if "lat_range" in ca:
                    lr = ca["lat_range"]
                    lines.append(f"- Latitude range: {lr.get('min')} ~ {lr.get('max')}")
                    lines.append(f"- Looks WGS84 lat: {ca.get('lat_looks_wgs84')}")
                lines.append("")

            # Date
            da = p.get("date_analysis", {})
            if da.get("has_date_fields"):
                lines.append("**Date/time fields:**")
                lines.append(f"- Fields: {da.get('date_fields', [])}")
                if "year_range" in da:
                    lines.append(f"- Year range: {da['year_range'][0]} ~ {da['year_range'][1]}")
                    lines.append(f"- Is historical: {da.get('is_historical', 'unknown')}")
                lines.append(f"- Can use as current production: **{da.get('can_use_as_current_production', False)}**")
                lines.append("")

            # Region
            ra = p.get("region_analysis", {})
            if ra.get("has_region_fields"):
                lines.append("**Region fields:**")
                lines.append(f"- Fields: {ra.get('region_fields', [])}")
                lines.append(f"- Sample values: {ra.get('sample_region_values', [])}")
                lines.append(f"- Can be regional_reference: {ra.get('can_be_regional_reference')}")
                lines.append("")

            # Crop
            cra = p.get("crop_analysis", {})
            if cra.get("has_crop_fields"):
                lines.append("**Crop/variety fields:**")
                lines.append(f"- Fields: {cra.get('crop_fields', [])}")
                lines.append(f"- Sample values: {cra.get('sample_crop_values', [])}")
                lines.append(f"- variety_param_candidate: {cra.get('variety_param_candidate')}")
                lines.append("")

            # Sensitive
            sf = p.get("sensitive_fields", [])
            if sf:
                lines.append("**⚠ Sensitive fields detected:**")
                for s in sf:
                    lines.append(f"- `{s['column']}` — type: {s['sensitivity_type']}, action: {s['action']}")
                lines.append("")

            # Layer
            lc = p.get("layer_classification", {})
            lines.append("**Data layer classification:**")
            lines.append(f"- primary_layer: **{lc.get('primary_layer')}**")
            lines.append(f"- secondary_layers: {lc.get('secondary_layers', [])}")
            lines.append(f"- confidence: {lc.get('confidence')}")
            lines.append(f"- reason: {lc.get('reason')}")
            lines.append(f"- can_import_now: {lc.get('can_import_now')}")
            lines.append(f"- need_manual_review: {lc.get('need_manual_review')}")
            lines.append(f"- recommended_next_action: {lc.get('recommended_next_action')}")
            lines.append("")

    # ---- 4. Sensitive Field Findings ----
    lines.append("## 4. Sensitive Field Findings")
    lines.append("")
    if all_sensitive:
        sens_headers = ["file", "sheet", "column", "sensitivity_type", "action"]
        sens_rows = [[s["file"], s["sheet"], s["column"],
                      s["sensitivity_type"], s["action"]] for s in all_sensitive]
        lines.append(_md_table(sens_headers, sens_rows))
    else:
        lines.append("No sensitive fields detected.")
    lines.append("")

    # ---- 5. Recommended Data Layer Mapping ----
    lines.append("## 5. Recommended Data Layer Mapping")
    lines.append("")
    layer_map: dict[str, list[str]] = {}
    for p in sheets:
        lc = p.get("layer_classification", {})
        pl = lc.get("primary_layer", "unknown")
        layer_map.setdefault(pl, []).append(f"{p['file_name']}:{p['sheet_name']}")

    for layer in ["regional_reference", "variety_param_candidate",
                  "cultivation_case_candidate", "knowledge_candidate",
                  "demo_farm_candidate", "discard_or_sensitive"]:
        items = layer_map.get(layer, [])
        lines.append(f"### {layer}")
        if items:
            for item in items:
                lines.append(f"- {item}")
        else:
            lines.append("- (none)")
        lines.append("")

    # ---- 6. Import Recommendation ----
    lines.append("## 6. Import Recommendation")
    lines.append("")
    lines.append("- **Do not import into rice_agent_platform directly.**")
    lines.append("- **Do not treat as current production data.**")
    lines.append("- **Do not write to PostgreSQL without staging + cleaning + manual review.**")
    lines.append("- **Sensitive fields (telephone, password, account) must be removed before any demo use.**")
    lines.append("- **Do not commit raw Excel files to git.**")
    lines.append("- Use staging tables and manual review pipelines before any production use.")
    lines.append("- Historical data (pre-2020) cannot substitute for current farm sensor data.")
    lines.append("")

    # ---- 7. Next Steps ----
    lines.append("## 7. Next Steps")
    lines.append("")
    lines.append("1. Clean `jscity` / `jsavgweather` / `jssoil2kmv2` / `jstemperature` → load into `regional_reference` staging.")
    lines.append("2. Clean `jscrop` / `rice` / `wheat` → manual review as `variety_param_candidate`.")
    lines.append("3. Clean HTML/encoding in `content` / `cropdetail` → extract as RAG `knowledge_candidate`.")
    lines.append("4. Desensitize `jscooperative` / `cooperinfo` → `demo_farm_candidate` (or discard if sensitive fields cannot be removed).")
    lines.append("5. This profiling task does not affect the Shanghai Guangming Farm soil data import task.")
    lines.append("6. All imports must go through staging → cleaning → manual review → approval before touching rice_agent_platform.")
    lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# JSON serialization helper
# ---------------------------------------------------------------------------

def _json_safe(obj: Any) -> Any:
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    return obj


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Profile legacy Jiangsu Excel data.")
    parser.add_argument("--input-dir", required=True,
                        help="Directory containing .xls/.xlsx files")
    parser.add_argument("--output", required=True,
                        help="Output Markdown report path")
    parser.add_argument("--json", dest="json_output", default=None,
                        help="Optional JSON output path")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_path = Path(args.output)

    if not input_dir.exists():
        print(f"ERROR: input directory not found: {input_dir}", file=sys.stderr)
        sys.exit(1)

    output_path.parent.mkdir(parents=True, exist_ok=True)

    files = sorted(input_dir.glob("*.xls")) + sorted(input_dir.glob("*.xlsx"))
    if not files:
        print(f"WARNING: no .xls/.xlsx files found in {input_dir}", file=sys.stderr)

    all_profiles: list[dict[str, Any]] = []
    for f in files:
        print(f"  Profiling {f.name} ...", flush=True)
        profiles = read_file(f)
        all_profiles.extend(profiles)
        for p in profiles:
            if p.get("read_success", False):
                print(f"    sheet={p['sheet_name']}  rows={p['row_count']}  "
                      f"cols={p['column_count']}  "
                      f"layer={p['layer_classification']['primary_layer']}")
            else:
                print(f"    sheet={p.get('sheet_name','?')}  FAILED: {p.get('error','')}")

    report_md = build_report(all_profiles, str(input_dir))
    output_path.write_text(report_md, encoding="utf-8")
    print(f"\nMarkdown report written to: {output_path}")

    if args.json_output:
        json_path = Path(args.json_output)
        json_path.parent.mkdir(parents=True, exist_ok=True)
        safe = _json_safe(all_profiles)
        json_path.write_text(json.dumps(safe, ensure_ascii=False, indent=2),
                             encoding="utf-8")
        print(f"JSON output written to: {json_path}")

    # Verify originals untouched
    for f in files:
        assert f.exists(), f"Original file missing after profiling: {f}"
    print("\nVerification: all original Excel files intact.")


if __name__ == "__main__":
    main()

