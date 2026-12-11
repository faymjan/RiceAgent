"""
Bind high-yield creation candidates to official source_ids from Source system snapshot.

Reads data_sources_v1.xlsx or data_sources_v1.json exported by rice_source_registry_html,
then matches each SRC-PENDING-HY-xxxxxx placeholder in the high_yield_creation candidate
tables to an official source_id.

Boundaries:
  - Does NOT generate official source_ids.
  - Does NOT bypass Source system review.
  - Does NOT write to any database or Milvus.
  - Does NOT set can_be_used_for_prescription=true.
  - Does NOT auto-approve candidates.

Usage:
  python bind_high_yield_candidates_to_source_snapshot.py \\
    --source-snapshot path/to/data_sources_v1.xlsx \\
    --candidate-dir   output/candidates/high_yield_creation \\
    --output-dir      reports/high_yield_creation/source_binding
"""

import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# ── Styling ────────────────────────────────────────────────────────────────────

HEADER_FILL   = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT   = Font(bold=True, color="FFFFFF", size=10)
BOUND_FILL    = PatternFill("solid", fgColor="E2EFDA")   # green: bound
PENDING_FILL  = PatternFill("solid", fgColor="FFF2CC")   # yellow: needs_source_registration
INELIG_FILL   = PatternFill("solid", fgColor="FCE4D6")   # red-ish: not_eligible
AMBIG_FILL    = PatternFill("solid", fgColor="F2F2F2")   # grey: ambiguous
ALT_FILL      = PatternFill("solid", fgColor="EBF3FB")

ROW_FILLS = {
    "matched":                  BOUND_FILL,
    "bound":                    BOUND_FILL,
    "needs_source_registration": PENDING_FILL,
    "source_not_eligible":      INELIG_FILL,
    "ambiguous":                AMBIG_FILL,
    "ambiguous_source_match":   AMBIG_FILL,
}

DISCLAIMER = (
    "rice_kb_tools 只读取 Source 系统快照，不生成正式 source_id。"
    "绑定 official_source_id 不等于候选通过人工审核。"
    "can_be_used_for_prescription 固定为 False。"
)

# ── Snapshot field names (data_sources_v1 schema) ─────────────────────────────
# These are the expected column names from rice_source_registry_html export.
# Adjust if the export schema changes.

SNAP_SOURCE_ID      = "source_id"
SNAP_FILE_NAME      = "original_file_name"
SNAP_TITLE          = "source_title"
SNAP_SHA256         = "sha256"
SNAP_REVIEW_STATUS  = "review_status"
SNAP_AUTH_STATUS    = "authorization_status"
SNAP_IS_TEST        = "is_test"
SNAP_DEPRECATED_AT  = "deprecated_at"
SNAP_REPLACED_BY    = "replaced_by_source_id"
SNAP_BATCH_ID       = "batch_id"

# ── Helpers ────────────────────────────────────────────────────────────────────

def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _normalize_fname(name: str) -> str:
    """Lowercase, strip extension, collapse whitespace, remove punctuation."""
    name = _str(name)
    name = re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", name)
    name = unicodedata.normalize("NFKC", name)
    name = name.lower().strip()
    name = re.sub(r"[\s\-_]+", "", name)
    return name


def _read_xlsx_sheet(path: Path, sheet: str | None = None) -> tuple[list, list]:
    wb = openpyxl.load_workbook(str(path), read_only=True)
    ws = wb[sheet] if sheet and sheet in wb.sheetnames else wb.active
    headers = [c.value for c in next(ws.iter_rows(max_row=1))]
    rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
    wb.close()
    return headers, rows


def _write_sheet(ws, headers: list, rows: list):
    for ci, col in enumerate(headers, 1):
        cell = ws.cell(1, ci, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True)
    for ri, row in enumerate(rows, 2):
        status = _str(row.get("match_status") or row.get("binding_status"))
        fill = ROW_FILLS.get(status) or (ALT_FILL if ri % 2 == 0 else None)
        for ci, col in enumerate(headers, 1):
            val = row.get(col, "")
            cell = ws.cell(ri, ci, str(val) if val is not None else "")
            cell.alignment = Alignment(wrap_text=True)
            if fill:
                cell.fill = fill
    for ci, col in enumerate(headers, 1):
        max_len = max((len(str(r.get(col, "") or "")) for r in rows), default=0)
        ws.column_dimensions[get_column_letter(ci)].width = min(
            max(len(col) * 2, max_len // 3 + 4), 60
        )
    ws.freeze_panes = "A2"


# ── Load Source snapshot ───────────────────────────────────────────────────────

def load_snapshot(path: Path) -> list[dict]:
    """Load data_sources_v1.xlsx or .json into a list of dicts."""
    suffix = path.suffix.lower()
    if suffix == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        # Support both list and {"sources": [...]} envelope
        if isinstance(raw, list):
            return raw
        for key in ("sources", "data", "records", "items"):
            if key in raw and isinstance(raw[key], list):
                return raw[key]
        raise ValueError(f"Cannot find source list in JSON: top-level keys={list(raw.keys())}")
    elif suffix in (".xlsx", ".xls"):
        _, rows = _read_xlsx_sheet(path)
        return rows
    else:
        raise ValueError(f"Unsupported snapshot format: {suffix}. Use .xlsx or .json")


def validate_snapshot_schema(rows: list) -> list[str]:
    """Return list of missing required fields (warnings only, not fatal)."""
    required = [SNAP_SOURCE_ID, SNAP_FILE_NAME, SNAP_TITLE, SNAP_REVIEW_STATUS]
    if not rows:
        return ["snapshot is empty"]
    sample = rows[0]
    return [f for f in required if f not in sample]


# ── Eligibility check ──────────────────────────────────────────────────────────

def _is_eligible(snap_row: dict) -> tuple[bool, str]:
    """Return (eligible, reason). Eligible means approved + authorized + not test + not deprecated."""
    review  = _str(snap_row.get(SNAP_REVIEW_STATUS)).lower()
    auth    = _str(snap_row.get(SNAP_AUTH_STATUS)).lower()
    is_test = _str(snap_row.get(SNAP_IS_TEST)).lower() in ("1", "true", "yes")
    depr    = _str(snap_row.get(SNAP_DEPRECATED_AT))

    if is_test:
        return False, "is_test=1"
    if depr:
        replaced = _str(snap_row.get(SNAP_REPLACED_BY))
        return False, f"deprecated_at={depr}" + (f"; replaced_by={replaced}" if replaced else "")
    if review != "approved":
        return False, f"review_status={review or 'missing'} (not approved)"
    if auth in ("unauthorized", ""):
        return False, f"authorization_status={auth or 'missing'} (not authorized)"
    return True, "ok"


# ── Matching engine ────────────────────────────────────────────────────────────

class SourceMatcher:
    """Match SRC-PENDING-HY-xxxxxx placeholders to official source_ids."""

    def __init__(self, snapshot_rows: list[dict]):
        self.rows = snapshot_rows
        # Build lookup indices
        self._by_sha256: dict[str, list[dict]]  = defaultdict(list)
        self._by_fname:  dict[str, list[dict]]  = defaultdict(list)
        self._by_title:  dict[str, list[dict]]  = defaultdict(list)
        self._by_norm:   dict[str, list[dict]]  = defaultdict(list)

        for r in snapshot_rows:
            sha = _str(r.get(SNAP_SHA256)).lower()
            if sha:
                self._by_sha256[sha].append(r)
            fname = _str(r.get(SNAP_FILE_NAME))
            if fname:
                self._by_fname[fname].append(r)
                self._by_norm[_normalize_fname(fname)].append(r)
            title = _str(r.get(SNAP_TITLE))
            if title:
                self._by_title[title].append(r)

    def match(self, pending_id: str, file_name: str, source_title: str,
              sha256: str = "") -> dict:
        """
        Returns a match result dict with keys:
          official_source_id, match_status, match_method, match_confidence, reason,
          review_status, authorization_status, is_test, deprecated_at, replaced_by_source_id,
          matched_rows (internal, removed before output)
        """
        candidates: list[tuple[list[dict], str, float]] = []  # (rows, method, confidence)

        # 1. sha256 exact
        if sha256:
            hits = self._by_sha256.get(sha256.lower(), [])
            if hits:
                candidates.append((hits, "sha256", 1.0))

        # 2. original_file_name exact
        if file_name:
            hits = self._by_fname.get(file_name, [])
            if hits:
                candidates.append((hits, "original_file_name", 0.95))

        # 3. source_title exact
        if source_title:
            hits = self._by_title.get(source_title, [])
            if hits:
                candidates.append((hits, "source_title", 0.85))

        # 4. normalized file name
        if file_name:
            norm = _normalize_fname(file_name)
            hits = self._by_norm.get(norm, [])
            if hits:
                candidates.append((hits, "normalized_file_name", 0.70))

        if not candidates:
            return {
                "official_source_id": "",
                "match_status": "needs_source_registration",
                "match_method": "",
                "match_confidence": 0.0,
                "reason": "no match found in Source snapshot",
                "review_status": "",
                "authorization_status": "",
                "is_test": "",
                "deprecated_at": "",
                "replaced_by_source_id": "",
                "_matched_rows": [],
            }

        # Use highest-confidence match set
        best_rows, best_method, best_conf = candidates[0]

        # Deduplicate by source_id
        seen_ids: dict[str, dict] = {}
        for r in best_rows:
            sid = _str(r.get(SNAP_SOURCE_ID))
            if sid and sid not in seen_ids:
                seen_ids[sid] = r

        unique_rows = list(seen_ids.values())

        if len(unique_rows) > 1:
            ids = ", ".join(_str(r.get(SNAP_SOURCE_ID)) for r in unique_rows)
            return {
                "official_source_id": "",
                "match_status": "ambiguous",
                "match_method": best_method,
                "match_confidence": best_conf,
                "reason": f"matched {len(unique_rows)} source_ids: {ids}",
                "review_status": "",
                "authorization_status": "",
                "is_test": "",
                "deprecated_at": "",
                "replaced_by_source_id": "",
                "_matched_rows": unique_rows,
            }

        snap = unique_rows[0]
        eligible, elig_reason = _is_eligible(snap)

        return {
            "official_source_id": _str(snap.get(SNAP_SOURCE_ID)) if eligible else "",
            "match_status": "matched" if eligible else "source_not_eligible",
            "match_method": best_method,
            "match_confidence": best_conf,
            "reason": "ok" if eligible else elig_reason,
            "review_status": _str(snap.get(SNAP_REVIEW_STATUS)),
            "authorization_status": _str(snap.get(SNAP_AUTH_STATUS)),
            "is_test": _str(snap.get(SNAP_IS_TEST)),
            "deprecated_at": _str(snap.get(SNAP_DEPRECATED_AT)),
            "replaced_by_source_id": _str(snap.get(SNAP_REPLACED_BY)),
            "_matched_rows": [snap],
        }


# ── Build source-level binding table ──────────────────────────────────────────

def build_source_binding(
    src_registry: list[dict],
    matcher: SourceMatcher,
    kc_rows: list[dict],
    cp_rows: list[dict],
    case_rows: list[dict],
) -> list[dict]:
    kc_by_sid   = Counter(_str(r.get("source_id_pending")) for r in kc_rows)
    cp_by_sid   = Counter(_str(r.get("source_id_pending")) for r in cp_rows)
    case_by_sid = Counter(_str(r.get("source_id_pending")) for r in case_rows)

    results = []
    for src in src_registry:
        pending_id  = _str(src.get("source_id_pending"))
        file_name   = _str(src.get("file_name"))
        title       = _str(src.get("source_title"))

        m = matcher.match(pending_id, file_name, title)

        results.append({
            "pending_source_id":      pending_id,
            "official_source_id":     m["official_source_id"],
            "source_title":           title,
            "original_file_name":     file_name,
            "sha256":                 "",
            "match_status":           m["match_status"],
            "match_method":           m["match_method"],
            "match_confidence":       m["match_confidence"],
            "reason":                 m["reason"],
            "review_status":          m["review_status"],
            "authorization_status":   m["authorization_status"],
            "is_test":                m["is_test"],
            "deprecated_at":          m["deprecated_at"],
            "replaced_by_source_id":  m["replaced_by_source_id"],
            "knowledge_count":        kc_by_sid.get(pending_id, 0),
            "cultivation_param_count": cp_by_sid.get(pending_id, 0),
            "case_count":             case_by_sid.get(pending_id, 0),
        })
    return results


# ── Build candidate-level binding table ───────────────────────────────────────

def _candidate_binding_status(match_status: str) -> str:
    return {
        "matched":                  "bound",
        "needs_source_registration": "needs_source_registration",
        "source_not_eligible":      "source_not_eligible",
        "ambiguous":                "ambiguous_source_match",
    }.get(match_status, "needs_source_registration")


def bind_candidates(
    rows: list[dict],
    id_field: str,
    source_binding_map: dict[str, dict],
) -> list[dict]:
    out = []
    for r in rows:
        pending_id = _str(r.get("source_id_pending"))
        sb = source_binding_map.get(pending_id, {})
        out.append({
            id_field:                  _str(r.get(id_field)),
            "pending_source_id":       pending_id,
            "official_source_id":      sb.get("official_source_id", ""),
            "binding_status":          _candidate_binding_status(sb.get("match_status", "")),
            "source_title":            _str(r.get("source_title")),
            "source_file":             _str(r.get("source_file") or r.get("file_name")),
            "can_be_used_for_prescription": False,   # always locked
            "need_manual_review":      True,          # always required
            "final_decision":          _str(r.get("final_decision", "pending")),
            "reason":                  sb.get("reason", ""),
        })
    return out


# ── Summary stats ──────────────────────────────────────────────────────────────

def compute_summary(src_binding: list[dict],
                    kc_bound: list[dict],
                    cp_bound: list[dict],
                    case_bound: list[dict]) -> dict:
    src_statuses = Counter(r["match_status"] for r in src_binding)
    return {
        "source_total":                    len(src_binding),
        "matched_source_count":            src_statuses.get("matched", 0),
        "needs_source_registration_count": src_statuses.get("needs_source_registration", 0),
        "source_not_eligible_count":       src_statuses.get("source_not_eligible", 0),
        "ambiguous_count":                 src_statuses.get("ambiguous", 0),
        "knowledge_bound_count":           sum(1 for r in kc_bound   if r["binding_status"] == "bound"),
        "cultivation_param_bound_count":   sum(1 for r in cp_bound   if r["binding_status"] == "bound"),
        "case_bound_count":                sum(1 for r in case_bound if r["binding_status"] == "bound"),
        "all_bound_candidate_count": (
            sum(1 for r in kc_bound   if r["binding_status"] == "bound") +
            sum(1 for r in cp_bound   if r["binding_status"] == "bound") +
            sum(1 for r in case_bound if r["binding_status"] == "bound")
        ),
    }


# ── Safety check ──────────────────────────────────────────────────────────────

def safety_check(src_binding, kc_bound, cp_bound, case_bound) -> list[str]:
    violations = []
    for label, rows, id_f in [
        ("source",  src_binding, "pending_source_id"),
        ("knowledge", kc_bound, "candidate_id"),
        ("cultivation_param", cp_bound, "record_id"),
        ("case", case_bound, "case_id"),
    ]:
        for r in rows:
            if str(r.get("can_be_used_for_prescription", "")).lower() in ("true", "1"):
                violations.append(f"{label}/{r.get(id_f)}: can_be_used_for_prescription=true")
            if _str(r.get("binding_status") or r.get("match_status")) == "bound":
                if _str(r.get("official_source_id", "")).upper().startswith("SRC-PENDING"):
                    violations.append(
                        f"{label}/{r.get(id_f)}: bound to pending placeholder, not official id"
                    )
    return violations


# ── Excel writer ───────────────────────────────────────────────────────────────

def write_binding_excel(src_binding, kc_bound, cp_bound, case_bound, summary, out_path: Path):
    wb = Workbook()

    sheets = [
        ("source_binding",           src_binding),
        ("knowledge_binding",        kc_bound),
        ("cultivation_param_binding", cp_bound),
        ("case_binding",             case_bound),
    ]

    first = True
    for sheet_name, rows in sheets:
        if first:
            ws = wb.active
            ws.title = sheet_name
            first = False
        else:
            ws = wb.create_sheet(sheet_name)
        if rows:
            _write_sheet(ws, list(rows[0].keys()), rows)

    # Summary sheet
    ws_s = wb.create_sheet("summary")
    ws_s.cell(1, 1, "metric").fill = HEADER_FILL
    ws_s.cell(1, 1).font = HEADER_FONT
    ws_s.cell(1, 2, "value").fill = HEADER_FILL
    ws_s.cell(1, 2).font = HEADER_FONT
    for ri, (k, v) in enumerate(summary.items(), 2):
        ws_s.cell(ri, 1, k)
        ws_s.cell(ri, 2, v)
    ws_s.column_dimensions["A"].width = 40
    ws_s.column_dimensions["B"].width = 15

    # Disclaimer sheet
    ws_d = wb.create_sheet("disclaimer")
    ws_d.cell(1, 1, "重要声明").fill = HEADER_FILL
    ws_d.cell(1, 1).font = HEADER_FONT
    ws_d.cell(2, 1, DISCLAIMER)
    ws_d.cell(3, 1, "matched ≠ approved。候选仍需人工审核。")
    ws_d.cell(4, 1, "can_be_used_for_prescription 固定为 False，不允许修改。")
    ws_d.cell(5, 1, "official_source_id 来自 Source 系统快照，rice_kb_tools 不生成。")
    ws_d.column_dimensions["A"].width = 100

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


# ── Markdown writer ────────────────────────────────────────────────────────────

def write_binding_md(src_binding, kc_bound, cp_bound, case_bound, summary,
                     snapshot_path: Path, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    lines = [
        "# 高产创建候选 Source 绑定报告\n\n",
        f"生成时间：{now}\n\n",
        f"Source 快照：`{snapshot_path.name}`\n\n",
        f"> {DISCLAIMER}\n\n",
        "---\n\n",
        "## 1. 汇总统计\n\n",
        "| 指标 | 数量 |\n",
        "|---|---|\n",
    ]
    for k, v in summary.items():
        lines.append(f"| {k} | {v} |\n")
    lines.append("\n")

    lines += [
        "---\n\n",
        "## 2. 文件级 Source 绑定结果\n\n",
        "| pending_source_id | official_source_id | 文件名 | match_status | match_method | confidence | reason |\n",
        "|---|---|---|---|---|---|---|\n",
    ]
    for r in src_binding:
        lines.append(
            f"| `{r['pending_source_id']}` | `{r['official_source_id'] or '—'}` "
            f"| `{r['original_file_name']}` | **{r['match_status']}** "
            f"| {r['match_method'] or '—'} | {r['match_confidence']} | {r['reason']} |\n"
        )

    lines += [
        "\n---\n\n",
        "## 3. 候选级绑定状态\n\n",
        f"### 知识候选（{len(kc_bound)} 条）\n\n",
    ]
    kc_status = Counter(r["binding_status"] for r in kc_bound)
    for s, n in kc_status.most_common():
        lines.append(f"- {s}: {n} 条\n")

    lines += [
        f"\n### 栽培参数候选（{len(cp_bound)} 条）\n\n",
    ]
    cp_status = Counter(r["binding_status"] for r in cp_bound)
    for s, n in cp_status.most_common():
        lines.append(f"- {s}: {n} 条\n")

    lines += [
        f"\n### 案例候选（{len(case_bound)} 条）\n\n",
    ]
    case_status = Counter(r["binding_status"] for r in case_bound)
    for s, n in case_status.most_common():
        lines.append(f"- {s}: {n} 条\n")

    lines += [
        "\n---\n\n",
        "## 4. 红线确认\n\n",
        "- 未写入数据库 ✅\n",
        "- 未连接 Milvus ✅\n",
        "- 未生成正式 source_id ✅\n",
        "- can_be_used_for_prescription 全部为 False ✅\n",
        "- final_decision 未自动写成 approved/verified ✅\n\n",
        "---\n\n",
        "## 5. 下一步\n\n",
        "1. 对 needs_source_registration 的文件，前往 rice_source_registry_html 补登记。\n",
        "2. 对 source_not_eligible 的文件，检查 review_status / authorization_status。\n",
        "3. 对 ambiguous 的文件，人工确认正确的 official_source_id。\n",
        "4. 完成 Source 绑定后，仍需人工审核候选内容（final_decision）。\n",
        "5. 只有完成 Source 绑定 + 候选人工审核 + 处方安全审核后，才可进入正式知识库准备。\n",
    ]

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


# ── JSON writer ────────────────────────────────────────────────────────────────

def write_binding_json(src_binding, kc_bound, cp_bound, case_bound, summary,
                       snapshot_path: Path, violations: list, out_path: Path):
    import datetime
    payload = {
        "generated_at": datetime.datetime.now().isoformat(),
        "snapshot_file": snapshot_path.name,
        "disclaimer": DISCLAIMER,
        "safety": {
            "can_be_used_for_prescription": False,
            "database_written": False,
            "milvus_connected": False,
            "official_source_id_generated": False,
            "rice_agent_platform_touched": False,
        },
        "safety_violations": violations,
        "summary": summary,
        "source_binding": src_binding,
        "knowledge_binding": kc_bound,
        "cultivation_param_binding": cp_bound,
        "case_binding": case_bound,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str),
                        encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description=(
            "Bind high-yield creation candidates to official source_ids "
            "from Source system snapshot (data_sources_v1.xlsx or .json). "
            "Does NOT generate source_ids, write databases, or approve candidates."
        )
    )
    ap.add_argument(
        "--source-snapshot",
        required=True,
        metavar="PATH",
        help="Path to data_sources_v1.xlsx or data_sources_v1.json exported by rice_source_registry_html",
    )
    ap.add_argument(
        "--candidate-dir",
        default="output/candidates/high_yield_creation",
        metavar="DIR",
        help="Directory containing high_yield_creation candidate xlsx files (default: output/candidates/high_yield_creation)",
    )
    ap.add_argument(
        "--output-dir",
        default="reports/high_yield_creation/source_binding",
        metavar="DIR",
        help="Output directory for binding reports (default: reports/high_yield_creation/source_binding)",
    )
    args = ap.parse_args()

    snapshot_path  = Path(args.source_snapshot)
    candidate_dir  = Path(args.candidate_dir)
    output_dir     = Path(args.output_dir)

    # ── Validate inputs ────────────────────────────────────────────────────────
    if not snapshot_path.exists():
        print(f"ERROR: source snapshot not found: {snapshot_path}")
        print("  Provide the path to data_sources_v1.xlsx or data_sources_v1.json")
        print("  exported from rice_source_registry_html.")
        raise SystemExit(1)

    for fname in [
        "source_registry_candidate.xlsx",
        "knowledge_candidates.xlsx",
        "cultivation_params_candidates.xlsx",
        "case_items_candidates.xlsx",
    ]:
        p = candidate_dir / fname
        if not p.exists():
            print(f"ERROR: candidate file not found: {p}")
            raise SystemExit(1)

    # ── Load snapshot ──────────────────────────────────────────────────────────
    print(f"Loading Source snapshot: {snapshot_path} ...")
    try:
        snap_rows = load_snapshot(snapshot_path)
    except Exception as e:
        print(f"ERROR loading snapshot: {e}")
        raise SystemExit(1)

    print(f"  {len(snap_rows)} source records loaded")

    warnings = validate_snapshot_schema(snap_rows)
    if warnings:
        for w in warnings:
            print(f"  WARNING: snapshot schema issue: {w}")

    # ── Load candidates ────────────────────────────────────────────────────────
    print(f"Loading candidates from {candidate_dir} ...")
    _, src_registry = _read_xlsx_sheet(candidate_dir / "source_registry_candidate.xlsx")
    _, kc_rows      = _read_xlsx_sheet(candidate_dir / "knowledge_candidates.xlsx")
    _, cp_rows      = _read_xlsx_sheet(candidate_dir / "cultivation_params_candidates.xlsx")
    _, case_rows    = _read_xlsx_sheet(candidate_dir / "case_items_candidates.xlsx")
    print(f"  sources={len(src_registry)}, knowledge={len(kc_rows)}, "
          f"params={len(cp_rows)}, cases={len(case_rows)}")

    # ── Match ──────────────────────────────────────────────────────────────────
    matcher = SourceMatcher(snap_rows)

    src_binding = build_source_binding(src_registry, matcher, kc_rows, cp_rows, case_rows)

    # Build pending_id → binding result map for candidate-level binding
    src_map = {r["pending_source_id"]: r for r in src_binding}

    kc_bound   = bind_candidates(kc_rows,   "candidate_id", src_map)
    cp_bound   = bind_candidates(cp_rows,   "record_id",    src_map)
    case_bound = bind_candidates(case_rows, "case_id",      src_map)

    summary = compute_summary(src_binding, kc_bound, cp_bound, case_bound)

    # ── Print results ──────────────────────────────────────────────────────────
    print("\nSource binding results:")
    for r in src_binding:
        status = r["match_status"]
        oid    = r["official_source_id"] or "—"
        print(f"  {r['pending_source_id']} -> {oid} [{status}] ({r['match_method'] or 'no match'})")

    print(f"\nSummary:")
    for k, v in summary.items():
        print(f"  {k}: {v}")

    # ── Safety check ──────────────────────────────────────────────────────────
    violations = safety_check(src_binding, kc_bound, cp_bound, case_bound)
    if violations:
        print(f"\nSAFETY VIOLATIONS ({len(violations)}):")
        for v in violations:
            print(f"  {v}")
        raise SystemExit(2)
    else:
        print("\nSafety check: no violations.")

    # ── Write outputs ──────────────────────────────────────────────────────────
    write_binding_excel(src_binding, kc_bound, cp_bound, case_bound, summary,
                        output_dir / "high_yield_source_binding_report.xlsx")
    write_binding_md(src_binding, kc_bound, cp_bound, case_bound, summary,
                     snapshot_path,
                     output_dir / "high_yield_source_binding_report.md")
    write_binding_json(src_binding, kc_bound, cp_bound, case_bound, summary,
                       snapshot_path, violations,
                       output_dir / "high_yield_source_binding_report.json")

    print(f"\nOutputs written to {output_dir}")
    print("  high_yield_source_binding_report.xlsx")
    print("  high_yield_source_binding_report.md")
    print("  high_yield_source_binding_report.json")


if __name__ == "__main__":
    main()
