"""
P0-3B: Generate Source ID backfill plan and verified/candidate layer plan.

Reads P0-3A audit results from trustworthy_data_audit/ and all available
source mapping evidence, then produces:
  - source_id_backfill_plan.csv
  - verified_candidate_layer_plan.csv
  - source_mapping_candidates.csv
  - manual_mapping_required.csv
  - backfill_summary.json

Rules:
  - Does NOT modify any original Excel/CSV files.
  - Does NOT generate or forge source_ids.
  - Does NOT auto-promote candidate to verified.
  - Does NOT set can_be_used_for_prescription=true.
  - Confidence < 0.7 → needs_manual_mapping.
  - mock/template assets → no_source_available (by design).

Usage:
  python plan_source_id_backfill.py \\
    --root . \\
    --audit-dir rice_kb_tools/reports/trustworthy_data_audit \\
    --out-dir   rice_kb_tools/reports/source_id_backfill_plan
"""

import argparse
import csv
import json
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

# ── Constants ──────────────────────────────────────────────────────────────────

# File path fragments that identify mock/template assets — no real source exists
MOCK_TEMPLATE_PATTERNS = [
    "/mock/", "\\mock\\",
    "/templates/", "\\templates\\",
    "_template.",
    "mock_",
]

# File path fragments that identify candidate-only assets
CANDIDATE_PATTERNS = [
    "/candidates/", "\\candidates\\",
    "_candidates.",
    "source_registry_candidate",
]

# File path fragments that identify report/audit outputs (not primary data)
REPORT_PATTERNS = [
    "/reports/", "\\reports\\",
    "/trustworthy_data_audit/", "\\trustworthy_data_audit\\",
]

# Source ID patterns
OFFICIAL_SRC_PATTERN = re.compile(r"^(RICE_SRC_\d{6}|SRC-\d{4}-\d{4}|SRC-HY-\d{4}-\d{4})$")
PENDING_SRC_PATTERN  = re.compile(r"SRC-PENDING", re.IGNORECASE)

# ── Helpers ────────────────────────────────────────────────────────────────────

def _str(v) -> str:
    return str(v).strip() if v is not None else ""


def _normalize(name: str) -> str:
    name = _str(name)
    name = re.sub(r"\.[a-zA-Z0-9]{2,5}$", "", name)
    name = unicodedata.normalize("NFKC", name)
    name = name.lower().strip()
    name = re.sub(r"[\s\-_（）()【】\[\]]+", "", name)
    return name


def _is_mock_template(file_path: str) -> bool:
    return any(p in file_path for p in MOCK_TEMPLATE_PATTERNS)


def _is_candidate_file(file_path: str) -> bool:
    return any(p in file_path for p in CANDIDATE_PATTERNS)


def _is_report_file(file_path: str) -> bool:
    return any(p in file_path for p in REPORT_PATTERNS)


def _read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def _write_csv(path: Path, rows: list[dict], fieldnames: list[str] | None = None):
    if not rows:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(",".join(fieldnames or []) + "\n", encoding="utf-8")
        return
    fields = fieldnames or list(rows[0].keys())
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def _read_xlsx_rows(path: Path, sheet: str | None = None) -> tuple[list, list]:
    try:
        import openpyxl
        wb = openpyxl.load_workbook(str(path), read_only=True)
        ws = wb[sheet] if sheet and sheet in wb.sheetnames else wb.active
        headers = [c.value for c in next(ws.iter_rows(max_row=1))]
        rows = [dict(zip(headers, r)) for r in ws.iter_rows(min_row=2, values_only=True)]
        wb.close()
        return headers, rows
    except Exception:
        return [], []


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


# ── Source evidence loader ─────────────────────────────────────────────────────

class SourceEvidence:
    """
    Aggregates all available source_id evidence from:
      1. data_sources_v1.xlsx (official Source system snapshot)
      2. source_registry_candidate.xlsx (pending placeholders)
      3. high_yield source_binding report (pending → official mappings)
      4. knowledge_candidates / cultivation_params / case_items (source_file/title)
    """

    def __init__(self, root: Path):
        self.root = root
        # Maps: normalized_file_name → list of (official_source_id, source_title, confidence, basis)
        self._by_norm_fname: dict[str, list] = defaultdict(list)
        # Maps: normalized_title → list of (official_source_id, source_title, confidence, basis)
        self._by_norm_title: dict[str, list] = defaultdict(list)
        # Maps: pending_source_id → official_source_id (from binding report)
        self.pending_to_official: dict[str, str] = {}
        # Maps: pending_source_id → source_file (from source_registry_candidate)
        self.pending_to_file: dict[str, str] = {}
        # Maps: pending_source_id → source_title
        self.pending_to_title: dict[str, str] = {}

        self._load_data_sources_v1()
        self._load_source_registry_candidate()
        self._load_source_binding_report()

    def _load_data_sources_v1(self):
        candidates = [
            self.root / "rice_kb_tools/data/curated/data_sources_v1.xlsx",
        ]
        for p in candidates:
            if not p.exists():
                continue
            _, rows = _read_xlsx_rows(p, "data")
            for r in rows:
                sid   = _str(r.get("source_id"))
                fname = _str(r.get("source_file") or r.get("original_file_name"))
                title = _str(r.get("source_title"))
                if not sid:
                    continue
                if fname:
                    self._by_norm_fname[_normalize(fname)].append(
                        (sid, title, 0.95, "data_sources_v1:source_file")
                    )
                if title:
                    self._by_norm_title[_normalize(title)].append(
                        (sid, title, 0.85, "data_sources_v1:source_title")
                    )

    def _load_source_registry_candidate(self):
        p = self.root / "rice_kb_tools/output/candidates/high_yield_creation/source_registry_candidate.xlsx"
        if not p.exists():
            return
        _, rows = _read_xlsx_rows(p)
        for r in rows:
            pid   = _str(r.get("source_id_pending"))
            fname = _str(r.get("file_name"))
            title = _str(r.get("source_title"))
            if pid:
                if fname:
                    self.pending_to_file[pid] = fname
                if title:
                    self.pending_to_title[pid] = title

    def _load_source_binding_report(self):
        p = self.root / "rice_kb_tools/reports/high_yield_creation/source_binding/high_yield_source_binding_report.json"
        if not p.exists():
            return
        data = _read_json(p)
        if not data or "source_binding" not in data:
            return
        for r in data["source_binding"]:
            pid = _str(r.get("pending_source_id"))
            oid = _str(r.get("official_source_id"))
            status = _str(r.get("match_status"))
            if pid and oid and status == "matched":
                self.pending_to_official[pid] = oid
            # Also index by file name / title for cross-matching
            fname = _str(r.get("original_file_name"))
            title = _str(r.get("source_title"))
            if oid and fname:
                self._by_norm_fname[_normalize(fname)].append(
                    (oid, title, 0.95, "source_binding:original_file_name")
                )
            if oid and title:
                self._by_norm_title[_normalize(title)].append(
                    (oid, title, 0.85, "source_binding:source_title")
                )

    def lookup(self, source_file: str = "", source_title: str = "",
               pending_source_id: str = "") -> dict:
        """
        Returns best match: {official_source_id, confidence, basis, ambiguous}.
        Returns empty official_source_id if no confident match found.
        """
        # 1. Direct pending → official mapping (highest confidence)
        if pending_source_id and pending_source_id in self.pending_to_official:
            return {
                "official_source_id": self.pending_to_official[pending_source_id],
                "confidence": 0.95,
                "basis": "source_binding_report:pending_to_official",
                "ambiguous": False,
            }

        candidates: list[tuple[str, str, float, str]] = []  # (oid, title, conf, basis)

        # 2. Normalized file name
        if source_file:
            hits = self._by_norm_fname.get(_normalize(source_file), [])
            candidates.extend(hits)

        # 3. Normalized title
        if source_title:
            hits = self._by_norm_title.get(_normalize(source_title), [])
            candidates.extend(hits)

        # 4. Resolve pending_source_id via registry → file name → lookup
        if pending_source_id and not candidates:
            reg_file  = self.pending_to_file.get(pending_source_id, "")
            reg_title = self.pending_to_title.get(pending_source_id, "")
            if reg_file:
                candidates.extend(self._by_norm_fname.get(_normalize(reg_file), []))
            if reg_title:
                candidates.extend(self._by_norm_title.get(_normalize(reg_title), []))

        if not candidates:
            return {"official_source_id": "", "confidence": 0.0, "basis": "", "ambiguous": False}

        # Deduplicate by official_source_id, keep highest confidence
        best: dict[str, tuple] = {}
        for oid, title, conf, basis in candidates:
            if oid not in best or conf > best[oid][2]:
                best[oid] = (oid, title, conf, basis)

        unique = list(best.values())
        if len(unique) > 1:
            top = max(unique, key=lambda x: x[2])
            return {
                "official_source_id": "",
                "confidence": top[2],
                "basis": f"ambiguous:{','.join(x[0] for x in unique)}",
                "ambiguous": True,
            }

        oid, _, conf, basis = unique[0]
        return {"official_source_id": oid, "confidence": conf, "basis": basis, "ambiguous": False}


# ── Classify asset type ────────────────────────────────────────────────────────

def _classify_asset(file_path: str, sheet_name: str) -> str:
    fp = file_path.replace("\\", "/")
    if _is_mock_template(fp):
        return "mock_or_template"
    if _is_candidate_file(fp):
        return "candidate"
    if _is_report_file(fp):
        return "report_output"
    if "curated" in fp:
        return "curated"
    if "output" in fp:
        return "output"
    if fp.startswith("data/"):
        return "raw_data"
    return "other"


# ── Build backfill plan ────────────────────────────────────────────────────────

BACKFILL_FIELDS = [
    "file_path", "sheet_name", "row_identifier", "source_file", "source_title",
    "candidate_id", "current_source_id", "proposed_source_id",
    "match_basis", "confidence", "action", "note",
]

LAYER_FIELDS = [
    "file_path", "sheet_name", "row_identifier", "asset_type",
    "current_review_status", "source_id_status", "metadata_status",
    "prescription_status", "proposed_layer", "reason",
]


def build_backfill_plan(
    missing_sid_rows: list[dict],
    missing_rev_rows: list[dict],
    meta_incomplete_rows: list[dict],
    candidate_only_rows: list[dict],
    evidence: SourceEvidence,
) -> tuple[list[dict], list[dict], list[dict], list[dict]]:
    """
    Returns (backfill_plan, layer_plan, mapping_candidates, manual_required).
    """
    backfill_plan: list[dict] = []
    layer_plan: list[dict] = []
    mapping_candidates: list[dict] = []
    manual_required: list[dict] = []

    # Build lookup sets for quick cross-referencing
    missing_sid_keys  = {(r["file_path"], r["sheet_name"]) for r in missing_sid_rows}
    missing_rev_keys  = {(r["file_path"], r["sheet_name"]) for r in missing_rev_rows}
    meta_incomplete_keys = {(r["file_path"], r["sheet_name"]) for r in meta_incomplete_rows}

    # Collect all unique (file_path, sheet_name) across all issues
    all_keys: dict[tuple, dict] = {}
    for r in missing_sid_rows + missing_rev_rows + meta_incomplete_rows + candidate_only_rows:
        key = (r["file_path"], r["sheet_name"])
        if key not in all_keys:
            all_keys[key] = r

    for (fp, sn), row in all_keys.items():
        asset_type = _classify_asset(fp, sn)
        row_count  = int(row.get("row_count") or 0)

        # Determine source_file / source_title from the row itself
        source_file  = _str(row.get("source_file", ""))
        source_title = _str(row.get("source_title", ""))
        candidate_id = _str(row.get("candidate_id", ""))
        current_sid  = _str(row.get("source_id_column", ""))

        has_missing_sid  = (fp, sn) in missing_sid_keys
        has_missing_rev  = (fp, sn) in missing_rev_keys
        has_meta_issue   = (fp, sn) in meta_incomplete_keys
        has_prescription = bool(_str(row.get("prescription_column")))

        # ── Backfill plan entry ────────────────────────────────────────────────
        if has_missing_sid:
            if _is_mock_template(fp):
                action = "no_source_available"
                note   = "mock/template asset — no real source exists by design"
                proposed_sid = ""
                basis = ""
                conf  = 0.0
            elif _is_report_file(fp):
                action = "no_source_available"
                note   = "report/audit output — not a primary data asset"
                proposed_sid = ""
                basis = ""
                conf  = 0.0
            else:
                match = evidence.lookup(source_file=source_file, source_title=source_title)
                proposed_sid = match["official_source_id"]
                basis = match["basis"]
                conf  = match["confidence"]
                ambig = match["ambiguous"]

                if ambig:
                    action = "needs_manual_mapping"
                    note   = f"ambiguous match: {basis}"
                elif proposed_sid and conf >= 0.7:
                    action = "backfill_candidate"
                    note   = f"confidence={conf:.2f}; must be confirmed by human before applying"
                elif proposed_sid and conf < 0.7:
                    action = "needs_manual_mapping"
                    note   = f"low confidence={conf:.2f}; human verification required"
                else:
                    action = "needs_manual_mapping"
                    note   = "no matching source found in available evidence"

            bp_row = {
                "file_path":          fp,
                "sheet_name":         sn,
                "row_identifier":     f"{fp}::{sn}",
                "source_file":        source_file,
                "source_title":       source_title,
                "candidate_id":       candidate_id,
                "current_source_id":  current_sid,
                "proposed_source_id": proposed_sid,
                "match_basis":        basis,
                "confidence":         f"{conf:.2f}",
                "action":             action,
                "note":               note,
            }
            backfill_plan.append(bp_row)

            if action == "backfill_candidate":
                mapping_candidates.append(bp_row)
            elif action == "needs_manual_mapping":
                manual_required.append(bp_row)
        else:
            # Already has source_id (or not flagged as missing)
            backfill_plan.append({
                "file_path":          fp,
                "sheet_name":         sn,
                "row_identifier":     f"{fp}::{sn}",
                "source_file":        source_file,
                "source_title":       source_title,
                "candidate_id":       candidate_id,
                "current_source_id":  current_sid,
                "proposed_source_id": "",
                "match_basis":        "",
                "confidence":         "",
                "action":             "already_has_source_id",
                "note":               "source_id present or not required for this asset type",
            })

        # ── Layer plan entry ───────────────────────────────────────────────────
        source_id_status = (
            "missing"   if has_missing_sid else
            "pending"   if current_sid and PENDING_SRC_PATTERN.search(current_sid) else
            "present"
        )
        review_status_val = _str(row.get("review_status_column", ""))
        current_review = review_status_val if review_status_val else "unknown"
        metadata_status = "incomplete" if has_meta_issue else "ok"
        prescription_status = "has_prescription_field" if has_prescription else "no_prescription_field"

        # Determine proposed layer
        if _is_mock_template(fp):
            proposed_layer = "candidate_staging"
            reason = "mock/template asset — not production data"
        elif _is_report_file(fp):
            proposed_layer = "candidate_staging"
            reason = "report/audit output — not primary knowledge asset"
        elif _is_candidate_file(fp):
            proposed_layer = "candidate_staging"
            reason = "candidate table — requires source binding + human review before verified"
        elif has_prescription and source_id_status == "missing":
            proposed_layer = "prescription_blocked"
            reason = "has prescription field but missing source_id"
        elif has_prescription and current_review not in ("approved", "verified", "expert_reviewed"):
            proposed_layer = "prescription_blocked"
            reason = f"has prescription field but review_status={current_review}"
        elif source_id_status == "missing" and has_missing_rev:
            proposed_layer = "source_backfill_required"
            reason = "missing source_id and review_status"
        elif source_id_status == "missing":
            proposed_layer = "source_backfill_required"
            reason = "missing source_id"
        elif has_missing_rev:
            proposed_layer = "review_required"
            reason = f"review_status missing or insufficient (current={current_review})"
        elif has_meta_issue:
            proposed_layer = "metadata_fix_required"
            reason = f"metadata incomplete: {_str(row.get('missing_fields', ''))}"
        elif source_id_status == "present" and current_review in ("approved", "verified", "expert_reviewed"):
            proposed_layer = "verified_ready"
            reason = "source_id present and review_status approved/verified"
        else:
            proposed_layer = "candidate_staging"
            reason = "insufficient evidence to promote to verified_ready"

        layer_plan.append({
            "file_path":            fp,
            "sheet_name":           sn,
            "row_identifier":       f"{fp}::{sn}",
            "asset_type":           asset_type,
            "current_review_status": current_review,
            "source_id_status":     source_id_status,
            "metadata_status":      metadata_status,
            "prescription_status":  prescription_status,
            "proposed_layer":       proposed_layer,
            "reason":               reason,
        })

    return backfill_plan, layer_plan, mapping_candidates, manual_required


# ── Summary ────────────────────────────────────────────────────────────────────

def compute_summary(backfill_plan, layer_plan, mapping_candidates, manual_required) -> dict:
    from collections import Counter
    bp_actions = Counter(r["action"] for r in backfill_plan)
    lp_layers  = Counter(r["proposed_layer"] for r in layer_plan)
    return {
        "backfill_plan_total":              len(backfill_plan),
        "backfill_candidate_count":         bp_actions.get("backfill_candidate", 0),
        "needs_manual_mapping_count":       bp_actions.get("needs_manual_mapping", 0),
        "no_source_available_count":        bp_actions.get("no_source_available", 0),
        "already_has_source_id_count":      bp_actions.get("already_has_source_id", 0),
        "layer_plan_total":                 len(layer_plan),
        "verified_ready_count":             lp_layers.get("verified_ready", 0),
        "candidate_staging_count":          lp_layers.get("candidate_staging", 0),
        "source_backfill_required_count":   lp_layers.get("source_backfill_required", 0),
        "review_required_count":            lp_layers.get("review_required", 0),
        "metadata_fix_required_count":      lp_layers.get("metadata_fix_required", 0),
        "prescription_blocked_count":       lp_layers.get("prescription_blocked", 0),
        "mapping_candidates_count":         len(mapping_candidates),
        "manual_required_count":            len(manual_required),
        "safety": {
            "can_be_used_for_prescription_modified": False,
            "source_id_generated":                   False,
            "candidate_promoted_to_verified":        False,
            "original_files_modified":               False,
            "database_written":                      False,
        },
    }


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(
        description=(
            "P0-3B: Generate Source ID backfill plan and verified/candidate layer plan "
            "from P0-3A audit results. Does NOT modify original files, generate source_ids, "
            "or promote candidates to verified."
        )
    )
    ap.add_argument("--root",      default=".", metavar="DIR",
                    help="Project root directory (default: .)")
    ap.add_argument("--audit-dir", default="rice_kb_tools/reports/trustworthy_data_audit",
                    metavar="DIR",
                    help="P0-3A audit output directory")
    ap.add_argument("--out-dir",   default="rice_kb_tools/reports/source_id_backfill_plan",
                    metavar="DIR",
                    help="Output directory for backfill plan files")
    args = ap.parse_args()

    root      = Path(args.root).resolve()
    audit_dir = root / args.audit_dir
    out_dir   = root / args.out_dir

    # ── Validate ───────────────────────────────────────────────────────────────
    if not audit_dir.exists():
        print(f"ERROR: audit directory not found: {audit_dir}")
        print("  Run audit_trustworthy_data_assets.py first (P0-3A).")
        raise SystemExit(1)

    required_csvs = [
        "missing_source_id.csv",
        "missing_review_status.csv",
        "metadata_incomplete.csv",
        "candidate_only_assets.csv",
    ]
    for fname in required_csvs:
        if not (audit_dir / fname).exists():
            print(f"ERROR: required audit file not found: {audit_dir / fname}")
            raise SystemExit(1)

    # ── Load audit results ─────────────────────────────────────────────────────
    print(f"Loading audit results from {audit_dir} ...")
    missing_sid_rows  = _read_csv(audit_dir / "missing_source_id.csv")
    missing_rev_rows  = _read_csv(audit_dir / "missing_review_status.csv")
    meta_rows         = _read_csv(audit_dir / "metadata_incomplete.csv")
    candidate_rows    = _read_csv(audit_dir / "candidate_only_assets.csv")

    print(f"  missing_source_id={len(missing_sid_rows)}, "
          f"missing_review_status={len(missing_rev_rows)}, "
          f"metadata_incomplete={len(meta_rows)}, "
          f"candidate_only={len(candidate_rows)}")

    # ── Load source evidence ───────────────────────────────────────────────────
    print(f"Loading source evidence from {root} ...")
    evidence = SourceEvidence(root)
    print(f"  pending_to_official mappings: {len(evidence.pending_to_official)}")
    print(f"  norm_fname index entries: {len(evidence._by_norm_fname)}")
    print(f"  norm_title index entries: {len(evidence._by_norm_title)}")

    # ── Build plans ────────────────────────────────────────────────────────────
    print("Building backfill and layer plans ...")
    backfill_plan, layer_plan, mapping_candidates, manual_required = build_backfill_plan(
        missing_sid_rows, missing_rev_rows, meta_rows, candidate_rows, evidence
    )

    summary = compute_summary(backfill_plan, layer_plan, mapping_candidates, manual_required)

    # ── Safety check ──────────────────────────────────────────────────────────
    violations = []
    for r in backfill_plan:
        if _str(r.get("proposed_source_id")).upper().startswith("SRC-PENDING"):
            violations.append(f"proposed_source_id is a pending placeholder: {r['file_path']}")
    for r in layer_plan:
        if r.get("proposed_layer") == "verified_ready":
            # Double-check: verified_ready must have source_id present
            if r.get("source_id_status") != "present":
                violations.append(
                    f"verified_ready but source_id_status={r['source_id_status']}: {r['file_path']}"
                )

    if violations:
        print(f"\nSAFETY VIOLATIONS ({len(violations)}):")
        for v in violations:
            print(f"  {v}")
        raise SystemExit(2)
    else:
        print("  Safety check: no violations.")

    # ── Write outputs ──────────────────────────────────────────────────────────
    out_dir.mkdir(parents=True, exist_ok=True)

    _write_csv(out_dir / "source_id_backfill_plan.csv",    backfill_plan,      BACKFILL_FIELDS)
    _write_csv(out_dir / "verified_candidate_layer_plan.csv", layer_plan,       LAYER_FIELDS)
    _write_csv(out_dir / "source_mapping_candidates.csv",  mapping_candidates, BACKFILL_FIELDS)
    _write_csv(out_dir / "manual_mapping_required.csv",    manual_required,    BACKFILL_FIELDS)

    summary_path = out_dir / "backfill_summary.json"
    summary_path.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # ── Print summary ──────────────────────────────────────────────────────────
    print(f"\nBackfill plan summary:")
    print(f"  backfill_candidate (proposed, needs human confirm): "
          f"{summary['backfill_candidate_count']}")
    print(f"  needs_manual_mapping:  {summary['needs_manual_mapping_count']}")
    print(f"  no_source_available:   {summary['no_source_available_count']}")
    print(f"  already_has_source_id: {summary['already_has_source_id_count']}")

    print(f"\nLayer plan summary:")
    print(f"  verified_ready:           {summary['verified_ready_count']}")
    print(f"  candidate_staging:        {summary['candidate_staging_count']}")
    print(f"  source_backfill_required: {summary['source_backfill_required_count']}")
    print(f"  review_required:          {summary['review_required_count']}")
    print(f"  metadata_fix_required:    {summary['metadata_fix_required_count']}")
    print(f"  prescription_blocked:     {summary['prescription_blocked_count']}")

    print(f"\nOutputs written to {out_dir}")
    print("  source_id_backfill_plan.csv")
    print("  verified_candidate_layer_plan.csv")
    print("  source_mapping_candidates.csv")
    print("  manual_mapping_required.csv")
    print("  backfill_summary.json")


if __name__ == "__main__":
    main()
