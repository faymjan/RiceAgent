"""
Extract knowledge, cultivation-param, and case candidates from high-yield
creation source documents.

Usage:
  python extract_high_yield_candidates.py \
    --input-dir  data/raw/source_documents/high_yield_creation \
    --output-dir output/candidates/high_yield_creation \
    --report-dir reports/high_yield_creation \
    --max-samples 100
"""

import argparse
import json
import re
import zipfile
from pathlib import Path

import docx
import olefile
import pdfplumber
import pptx
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# ── Constants ─────────────────────────────────────────────────────────────────

GOVERNANCE = {
    "data_status": "raw",
    "review_status": "pending",
    "need_manual_review": True,
    "can_be_used_for_prescription": False,
}

BATCH_ID = "BATCH-HY-2026-0001"

# Stable per-file source_id placeholder: SRC-PENDING-HY-{seq:06d}
# Sequence is determined by sorted file order at runtime.
# Replace with real source_id once Source registry assigns one.

FERTILIZER_KW = ["施肥", "氮肥", "磷肥", "钾肥", "尿素", "复合肥", "基肥", "追肥",
                  "纯氮", "N:", "N：", "kg/亩", "公斤/亩", "千克/亩"]
PESTICIDE_KW = ["农药", "杀虫", "杀菌", "除草剂", "喷施", "防治", "ml/亩", "克/亩",
                "毫升", "农药用量", "施药"]
YIELD_KW = ["亩产", "公斤", "千克", "kg", "产量指标", "目标产量"]
DENSITY_KW = ["穴数", "株距", "行距", "基本苗", "每亩穗", "万穗", "密度"]
WATER_KW = ["灌水", "排水", "晒田", "水分管理", "灌溉", "搁田"]

# Noise pattern for OLE2 binary preamble
NOISE_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
SPACE_RE = re.compile(r"[ \t]+")
NEWLINE_RE = re.compile(r"\n{3,}")

# Common Chinese function words — used to detect real text vs binary noise
REAL_TEXT_RE = re.compile(r"[的地得了是在有和以为这那个中大小上下一二三四五六七八九十]")

# ── File metadata ──────────────────────────────────────────────────────────────

FILE_META = {
    "水稻高产创建.doc": {
        "source_title": "水稻高产创建技术规范模式图",
        "author_or_org": "农业部种植业管理司/农业部水稻专家指导组",
        "publish_year": "2011",
        "main_crop": "水稻",
        "main_region": "全国各亚区",
        "main_topic": "高产创建技术规范模式图",
        "priority": 1,
        "likely_data_layers": ["knowledge_candidate", "cultivation_params_candidate", "case_items_candidate"],
        "risk_tags": ["historical_reference", "fertilization_candidate", "pesticide_advice_candidate"],
    },
    "淮北地区宁粳4号机插亩产700公斤效精确定量.doc": {
        "source_title": "淮北地区超级粳稻宁粳4号机插亩产700公斤丰产高效精确定量栽培技术模式图",
        "author_or_org": "未知",
        "publish_year": "未知",
        "main_crop": "水稻（宁粳4号）",
        "main_region": "江苏淮北",
        "main_topic": "机插精确定量栽培技术模式图",
        "priority": 1,
        "likely_data_layers": ["cultivation_params_candidate", "variety_params_candidate", "case_items_candidate"],
        "risk_tags": ["historical_reference", "fertilization_candidate", "region_specific"],
    },
    "江西早晚稻-5.pdf": {
        "source_title": "江西双季机插稻丰产高效栽培技术模式图",
        "author_or_org": "未知",
        "publish_year": "未知",
        "main_crop": "水稻（双季稻）",
        "main_region": "江西",
        "main_topic": "双季机插稻丰产高效栽培技术模式图",
        "priority": 1,
        "likely_data_layers": ["knowledge_candidate", "case_items_candidate"],
        "risk_tags": ["historical_reference", "region_specific", "not_prescription_ready"],
    },
    "模式构建（苏中稻麦）.pptx": {
        "source_title": "苏中稻麦周年区域技术模式构建",
        "author_or_org": "未知",
        "publish_year": "未知",
        "main_crop": "稻麦",
        "main_region": "江苏苏中",
        "main_topic": "稻麦周年区域技术模式构建",
        "priority": 2,
        "likely_data_layers": ["knowledge_candidate", "case_items_candidate"],
        "risk_tags": ["historical_reference", "fertilization_candidate"],
    },
    "沿江及江南地区模式构建.pptx": {
        "source_title": "沿江及江南地区稻麦周年区域技术模式构建",
        "author_or_org": "未知",
        "publish_year": "未知",
        "main_crop": "稻麦",
        "main_region": "江苏沿江及江南",
        "main_topic": "稻麦周年区域技术模式构建",
        "priority": 2,
        "likely_data_layers": ["knowledge_candidate", "case_items_candidate"],
        "risk_tags": ["historical_reference", "fertilization_candidate"],
    },
    "2010-2011小麦高产创建技术规范模式图.doc": {
        "source_title": "2010-2011小麦高产创建技术规范模式图",
        "author_or_org": "未知",
        "publish_year": "2010-2011",
        "main_crop": "小麦",
        "main_region": "全国",
        "main_topic": "小麦高产创建技术规范模式图",
        "priority": 3,
        "likely_data_layers": ["wheat_knowledge_candidate"],
        "risk_tags": ["historical_reference", "fertilization_candidate", "pesticide_advice_candidate"],
    },
    "摘录王龙俊PPT-小麦施肥.docx": {
        "source_title": "摘录王龙俊PPT-小麦施肥",
        "author_or_org": "王龙俊",
        "publish_year": "未知",
        "main_crop": "小麦",
        "main_region": "江苏",
        "main_topic": "小麦施肥技术",
        "priority": 3,
        "likely_data_layers": ["wheat_knowledge_candidate", "manual_review_required"],
        "risk_tags": ["historical_reference", "fertilization_candidate", "manual_review_required"],
    },
}

# ── Text extraction ────────────────────────────────────────────────────────────

def _clean(raw: str) -> str:
    text = NOISE_RE.sub("", raw)
    text = SPACE_RE.sub(" ", text)
    text = NEWLINE_RE.sub("\n\n", text)
    return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def _is_real_text(para: str) -> bool:
    if len(para) < 10:
        return False
    hits = len(REAL_TEXT_RE.findall(para))
    return hits >= 2


def _split_paragraphs(text: str, min_len: int = 25) -> list[str]:
    paras = re.split(r"\n{2,}|(?<=[。！？])\s+", text)
    return [p.strip() for p in paras if len(p.strip()) >= min_len and _is_real_text(p.strip())]


def extract_ole(path):
    try:
        ole = olefile.OleFileIO(str(path))
        if not ole.exists("WordDocument"):
            return "", "no WordDocument stream"
        data = ole.openstream("WordDocument").read()
        raw = data.decode("utf-16-le", errors="replace")
        text = _clean(raw)
        m = re.search(r"[一-鿿]{5,}[，。、：；！？]", text)
        if m:
            text = text[m.start():]
        return text, None
    except Exception as e:
        return "", str(e)


def extract_docx_file(path):
    try:
        d = docx.Document(str(path))
        paras = [p.text.strip() for p in d.paragraphs if p.text.strip()]
        return "\n".join(paras), None
    except Exception as e:
        return "", str(e)


def extract_pptx_file(path):
    try:
        p = pptx.Presentation(str(path))
        texts = []
        for sl in p.slides:
            for shape in sl.shapes:
                if shape.has_text_frame:
                    for para in shape.text_frame.paragraphs:
                        t = para.text.strip()
                        if t:
                            texts.append(t)
        return "\n".join(texts), None
    except Exception as e:
        return "", str(e)


def extract_pdf_file(path):
    try:
        with pdfplumber.open(str(path)) as pdf:
            texts, table_count = [], 0
            for pg in pdf.pages:
                t = pg.extract_text() or ""
                texts.append(t)
                tbls = pg.extract_tables()
                table_count += len(tbls) if tbls else 0
            return _clean("\n".join(texts)), table_count, None
    except Exception as e:
        return "", 0, str(e)


def _magic(path):
    with open(str(path), "rb") as f:
        return f.read(4).hex()


def _is_zip_theme_only(path):
    try:
        with zipfile.ZipFile(str(path)) as z:
            return "word/document.xml" not in z.namelist()
    except Exception:
        return False


def extract_text(path):
    ext = path.suffix.lower()
    magic = _magic(path)
    is_ole = magic.startswith("d0cf11e0")
    is_zip = magic.startswith("504b")

    if ext in (".doc", ".docx"):
        if is_ole:
            text, err = extract_ole(path)
        elif is_zip and _is_zip_theme_only(path):
            return "", 0, True, "ZIP/themeManager only"
        else:
            text, err = extract_docx_file(path)
        return text, 0, len(text) < 100, err
    elif ext == ".pptx":
        text, err = extract_pptx_file(path)
        return text, 0, len(text) < 100, err
    elif ext == ".pdf":
        text, tc, err = extract_pdf_file(path)
        return text, tc, len(text) < 200, err
    return "", 0, True, f"unsupported: {ext}"


# ── Profiling ──────────────────────────────────────────────────────────────────

def _has(text: str, kws: list) -> bool:
    return any(kw in text for kw in kws)


def _extract_kws(text: str) -> list:
    found = []
    for kw_list in [FERTILIZER_KW, PESTICIDE_KW, YIELD_KW, DENSITY_KW, WATER_KW]:
        for kw in kw_list:
            if kw in text and kw not in found:
                found.append(kw)
    return found[:8]


def _infer_content_type(text: str, meta: dict) -> str:
    if _has(text, FERTILIZER_KW) or _has(text, PESTICIDE_KW):
        return "cultivation_technique"
    if _has(text, YIELD_KW) and _has(text, DENSITY_KW):
        return "yield_target_params"
    if _has(text, WATER_KW):
        return "water_management"
    return "general_knowledge"


def _risk_tags_for_para(text: str, meta: dict) -> list:
    tags = list(meta.get("risk_tags", []))
    if _has(text, FERTILIZER_KW) and "fertilization_candidate" not in tags:
        tags.append("fertilization_candidate")
    if _has(text, PESTICIDE_KW) and "pesticide_advice_candidate" not in tags:
        tags.append("pesticide_advice_candidate")
    return tags


def profile_file(path: Path) -> dict:
    fname = path.name
    meta = FILE_META.get(fname, {})
    text, table_count, image_only, err = extract_text(path)
    paras = _split_paragraphs(text) if text else []
    return {
        "file_name": fname,
        "file_size_kb": round(path.stat().st_size / 1024, 1),
        "source_title": meta.get("source_title", fname),
        "author_or_org": meta.get("author_or_org", "未知"),
        "publish_year": meta.get("publish_year", "未知"),
        "main_crop": meta.get("main_crop", "未知"),
        "main_region": meta.get("main_region", "未知"),
        "main_topic": meta.get("main_topic", "未知"),
        "priority": meta.get("priority", 9),
        "likely_data_layers": meta.get("likely_data_layers", []),
        "risk_tags": meta.get("risk_tags", []),
        "char_count": len(text),
        "para_count": len(paras),
        "table_count": table_count,
        "image_only_suspected": image_only,
        "extraction_error": err,
        "kw_fertilizer": sum(1 for p in paras if _has(p, FERTILIZER_KW)),
        "kw_pesticide": sum(1 for p in paras if _has(p, PESTICIDE_KW)),
        "kw_yield": sum(1 for p in paras if _has(p, YIELD_KW)),
        "kw_density": sum(1 for p in paras if _has(p, DENSITY_KW)),
        "kw_water": sum(1 for p in paras if _has(p, WATER_KW)),
        "_text": text,
        "_paras": paras,
    }


# ── Candidate extractors ───────────────────────────────────────────────────────

def extract_knowledge_candidates(fname: str, text: str, meta: dict,
                                  source_id: str, max_per_file: int = 15,
                                  global_seq_start: int = 1) -> list:
    paras = _split_paragraphs(text)
    rows = []
    for i, para in enumerate(paras[:max_per_file], 0):
        seq = global_seq_start + i
        rows.append({
            "candidate_id": f"KC-HY-{seq:06d}",
            "source_id_pending": source_id,
            "source_file": fname,
            "source_title": meta.get("source_title", fname),
            "main_crop": meta.get("main_crop", "未知"),
            "main_region": meta.get("main_region", "未知"),
            "publish_year": meta.get("publish_year", "未知"),
            "content_type": _infer_content_type(para, meta),
            "chunk_index": i,
            "text_excerpt": para[:300],
            "keyword_hits": ", ".join(_extract_kws(para)),
            "risk_tags": "; ".join(_risk_tags_for_para(para, meta)),
            "batch_id": BATCH_ID,
            **GOVERNANCE,
        })
    return rows


def extract_cultivation_params(fname: str, text: str, meta: dict,
                                source_id: str, global_seq: int = 1) -> list:

    def _find(pattern, default=""):
        m = re.search(pattern, text)
        return m.group(0) if m else default

    yield_val = _find(r"亩产\s*\d+[\d.]*\s*(?:公斤|千克|kg)")
    density_val = _find(r"(?:每亩|万穗|穗数)[^\n。]{0,30}")
    fert_val = _find(r"(?:纯氮|施氮量|总施氮)[^\n。]{0,40}")
    transplant_val = _find(r"(?:移栽|插秧|播种)[^\n。]{0,30}")
    water_val = _find(r"(?:灌水|晒田|搁田)[^\n。]{0,30}")
    pest_val = _find(r"(?:防治|喷施|农药)[^\n。]{0,30}")

    if not any([yield_val, density_val, fert_val]):
        return []

    return [{
        "record_id": f"CP-HY-{global_seq:06d}",
        "source_id_pending": source_id,
        "source_file": fname,
        "source_title": meta.get("source_title", fname),
        "main_crop": meta.get("main_crop", "未知"),
        "main_region": meta.get("main_region", "未知"),
        "publish_year": meta.get("publish_year", "未知"),
        "yield_target": yield_val,
        "planting_density": density_val,
        "fertilizer_note": fert_val,
        "transplant_note": transplant_val,
        "water_mgmt_note": water_val,
        "pest_mgmt_note": pest_val,
        "risk_tags": "; ".join(meta.get("risk_tags", [])),
        "batch_id": BATCH_ID,
        **GOVERNANCE,
    }]


def extract_case_items(fname: str, text: str, meta: dict,
                        source_id: str, global_seq_start: int = 1) -> list:
    paras = _split_paragraphs(text)
    rows = []
    para_idx = 0
    for para in paras:
        if not (_has(para, YIELD_KW) or _has(para, DENSITY_KW) or _has(para, FERTILIZER_KW)):
            para_idx += 1
            continue
        seq = global_seq_start + len(rows)
        rows.append({
            "case_id": f"CASE-HY-{seq:06d}",
            "source_id_pending": source_id,
            "source_file": fname,
            "source_title": meta.get("source_title", fname),
            "main_crop": meta.get("main_crop", "未知"),
            "main_region": meta.get("main_region", "未知"),
            "publish_year": meta.get("publish_year", "未知"),
            "case_excerpt": para[:400],
            "chunk_index": para_idx,
            "keyword_hits": ", ".join(_extract_kws(para)),
            "risk_tags": "; ".join(_risk_tags_for_para(para, meta)),
            "batch_id": BATCH_ID,
            **GOVERNANCE,
        })
        para_idx += 1
        if len(rows) >= 10:
            break
    return rows


# ── Output writers ─────────────────────────────────────────────────────────────

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
ALT_FILL = PatternFill("solid", fgColor="D6E4F0")


def write_excel(rows: list, out_path: Path):
    if not rows:
        return
    wb = Workbook()
    ws = wb.active
    cols = list(rows[0].keys())
    for ci, col in enumerate(cols, 1):
        cell = ws.cell(1, ci, col)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(wrap_text=True)
    for ri, row in enumerate(rows, 2):
        fill = ALT_FILL if ri % 2 == 0 else None
        for ci, col in enumerate(cols, 1):
            cell = ws.cell(ri, ci, str(row.get(col, "")))
            cell.alignment = Alignment(wrap_text=True)
            if fill:
                cell.fill = fill
    for ci, col in enumerate(cols, 1):
        max_len = max((len(str(r.get(col, ""))) for r in rows), default=0)
        ws.column_dimensions[get_column_letter(ci)].width = min(max(len(col) * 2, max_len // 3 + 4), 50)
    ws.freeze_panes = "A2"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))


def write_source_registry(profiles: list, out_path: Path):
    rows = []
    for i, p in enumerate(profiles, 1):
        rows.append({
            "source_id_pending": f"SRC-PENDING-HY-{i:06d}",
            "file_name": p["file_name"],
            "source_title": p["source_title"],
            "author_or_org": p["author_or_org"],
            "publish_year": p["publish_year"],
            "main_crop": p["main_crop"],
            "main_region": p["main_region"],
            "main_topic": p["main_topic"],
            "priority": p["priority"],
            "likely_data_layers": "; ".join(p.get("likely_data_layers", [])),
            "risk_tags": "; ".join(p.get("risk_tags", [])),
            "char_count": p["char_count"],
            "para_count": p["para_count"],
            "table_count": p["table_count"],
            "image_only_suspected": p["image_only_suspected"],
            "extraction_error": p.get("extraction_error") or "",
            "batch_id": BATCH_ID,
            "data_status": "raw",
            "review_status": "pending",
            "need_manual_review": True,
            "can_be_used_for_prescription": False,
        })
    write_excel(rows, out_path)


def write_profile_json(profiles: list, out_path: Path):
    import datetime
    clean = [{k: v for k, v in p.items() if not k.startswith("_")} for p in profiles]
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")


def write_profile_md(profiles: list, out_path: Path):
    import datetime
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        "# 高产创建源文档档案\n\n",
        f"生成时间：{now}\n\n",
        f"文档总数：{len(profiles)}\n\n---\n\n",
    ]
    for p in profiles:
        lines.append(f"## {p['source_title']}\n\n")
        lines.append(f"- **文件名**：{p['file_name']}\n")
        lines.append(f"- **作者/机构**：{p['author_or_org']}\n")
        lines.append(f"- **发布年份**：{p['publish_year']}\n")
        lines.append(f"- **主要作物**：{p['main_crop']}\n")
        lines.append(f"- **主要地区**：{p['main_region']}\n")
        lines.append(f"- **主题**：{p['main_topic']}\n")
        lines.append(f"- **优先级**：{p['priority']}\n")
        lines.append(f"- **数据层**：{'; '.join(p.get('likely_data_layers', []))}\n")
        lines.append(f"- **风险标签**：{'; '.join(p.get('risk_tags', []))}\n")
        lines.append(f"- **字符数**：{p['char_count']}，段落数：{p['para_count']}，表格数：{p['table_count']}\n")
        if p.get("image_only_suspected"):
            lines.append("- **注意**：疑似纯图片文档，需人工审核\n")
        if p.get("extraction_error"):
            lines.append(f"- **提取错误**：{p['extraction_error']}\n")
        lines.append("\n")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("".join(lines), encoding="utf-8")


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Extract high-yield creation candidates")
    ap.add_argument("--input-dir", default="data/raw/source_documents/high_yield_creation")
    ap.add_argument("--output-dir", default="output/candidates/high_yield_creation")
    ap.add_argument("--report-dir", default="reports/high_yield_creation")
    ap.add_argument("--max-samples", type=int, default=100)
    args = ap.parse_args()

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    report_dir = Path(args.report_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    exts = {".doc", ".docx", ".pdf", ".pptx"}
    files = sorted([f for f in input_dir.iterdir() if f.suffix.lower() in exts])
    print(f"Found {len(files)} source files in {input_dir}")

    profiles, all_knowledge, all_params, all_cases = [], [], [], []
    kc_seq, cp_seq, case_seq = 1, 1, 1

    for file_seq, path in enumerate(files, 1):
        print(f"  Profiling: {path.name}")
        prof = profile_file(path)
        profiles.append(prof)
        text = prof["_text"]
        meta = FILE_META.get(path.name, {})
        source_id = f"SRC-PENDING-HY-{file_seq:06d}"

        kc = extract_knowledge_candidates(path.name, text, meta, source_id,
                                          args.max_samples, global_seq_start=kc_seq)
        cp = extract_cultivation_params(path.name, text, meta, source_id,
                                        global_seq=cp_seq)
        ci = extract_case_items(path.name, text, meta, source_id,
                                global_seq_start=case_seq)
        all_knowledge.extend(kc)
        all_params.extend(cp)
        all_cases.extend(ci)
        kc_seq += len(kc)
        cp_seq += len(cp)
        case_seq += len(ci)
        print(f"    knowledge={len(kc)}, params={len(cp)}, cases={len(ci)}")

    write_source_registry(profiles, output_dir / "source_registry_candidate.xlsx")
    write_excel(all_knowledge, output_dir / "knowledge_candidates.xlsx")
    write_excel(all_params, output_dir / "cultivation_params_candidates.xlsx")
    write_excel(all_cases, output_dir / "case_items_candidates.xlsx")
    write_profile_json(profiles, report_dir / "source_document_profile.json")
    write_profile_md(profiles, report_dir / "source_document_profile.md")

    print(f"\nOutputs written to {output_dir}")
    print(f"Reports written to {report_dir}")
    print(f"Total: knowledge={len(all_knowledge)}, params={len(all_params)}, cases={len(all_cases)}")


if __name__ == "__main__":
    main()
