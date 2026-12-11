from __future__ import annotations

import hashlib
import json
from io import BytesIO
from pathlib import Path

import fitz
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "fixtures" / "knowledge_base_engineering"
PDF_DIR = OUTPUT / "pdfs"
MARKERS = [
    "ENGINEERING_KB_FIXTURE",
    "NOT_PRODUCTION_KNOWLEDGE",
    "NOT_FINAL_THESIS_DATASET",
    "NO_AGRONOMIC_AUTHORITY",
]


def _fixture_font() -> str:
    font_path = Path("C:/Windows/Fonts/msyh.ttc")
    if font_path.is_file():
        pdfmetrics.registerFont(TTFont("KBFixtureFont", str(font_path), subfontIndex=0))
        return "KBFixtureFont"
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    return "STSong-Light"


def _native_pdf(path: Path, title: str, pages: list[list[str] | None]) -> None:
    font_name = _fixture_font()
    pdf = canvas.Canvas(str(path), pagesize=A4)
    width, height = A4
    for page_number, lines in enumerate(pages, 1):
        if lines is None:
            pdf.showPage()
            continue
        pdf.setFillColor(colors.HexColor("#174A3A"))
        pdf.rect(0, height - 70, width, 70, fill=1, stroke=0)
        pdf.setFillColor(colors.white)
        pdf.setFont(font_name, 16)
        pdf.drawString(44, height - 43, title)
        pdf.setFillColor(colors.black)
        pdf.setFont(font_name, 9)
        y = height - 92
        for marker in MARKERS:
            pdf.drawString(44, y, marker)
            y -= 14
        y -= 10
        pdf.setFont(font_name, 12)
        for line in lines:
            pdf.drawString(44, y, line)
            y -= 24
        pdf.setFont(font_name, 9)
        pdf.drawRightString(width - 44, 28, f"ENGINEERING PAGE {page_number}")
        pdf.showPage()
    pdf.save()


def _rasterize(source: Path, target: Path) -> None:
    source_pdf = fitz.open(source)
    target_pdf = fitz.open()
    try:
        for page in source_pdf:
            pix = page.get_pixmap(matrix=fitz.Matrix(1.0, 1.0), alpha=False)
            output_page = target_pdf.new_page(width=page.rect.width, height=page.rect.height)
            output_page.insert_image(output_page.rect, stream=pix.tobytes("jpeg", jpg_quality=75))
        target_pdf.save(target)
    finally:
        source_pdf.close()
        target_pdf.close()


def _write_eval(catalog: dict[str, dict]) -> None:
    cases = []
    case_no = 1
    for fixture_key, spec in catalog.items():
        if spec.get("duplicate_of") or spec.get("scanned"):
            continue
        for page_number, tokens in spec["tokens"].items():
            for token in tokens:
                cases.append(
                    {
                        "case_id": f"KB-EVAL-{case_no:03d}",
                        "query": token,
                        "expected_document_id": f"RESOLVE_FILE_SHA256:{spec['file_name']}",
                        "expected_page_start": page_number,
                        "expected_page_end": page_number,
                        "expected_chunk_ids": [f"RESOLVE_PAGE:{page_number}"],
                        "expected_filters": spec.get("filters", {}),
                        "expected_no_result": False,
                        "notes": "ENGINEERING GATE ONLY - NOT FINAL THESIS DATASET",
                    }
                )
                case_no += 1
    while len(cases) < 40:
        number = len(cases) + 1
        cases.append(
            {
                "case_id": f"KB-EVAL-{number:03d}",
                "query": f"KB-NO-RESULT-{number:03d}",
                "expected_document_id": None,
                "expected_page_start": None,
                "expected_page_end": None,
                "expected_chunk_ids": [],
                "expected_filters": {},
                "expected_no_result": True,
                "notes": "ENGINEERING GATE ONLY - NOT FINAL THESIS DATASET",
            }
        )
    with (OUTPUT / "retrieval_eval.jsonl").open("w", encoding="utf-8") as stream:
        for case in cases[:40]:
            stream.write(json.dumps(case, ensure_ascii=False, sort_keys=True) + "\n")


def main() -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    catalog = {
        "native_v1": {
            "file_name": "engineering_native_v1.pdf",
            "filters": {"crop": "rice", "region": "江苏", "document_type": "GUIDE", "year": 2026},
            "tokens": {1: ["KBV1-P1-ALPHA", "KBV1-P1-BETA", "KBV1-P1-GAMMA"], 2: ["KBV1-P2-DELTA", "KBV1-P2-EPSILON", "KBV1-P2-ZETA"], 3: ["KBV1-P3-ETA", "KBV1-P3-THETA", "KBV1-P3-IOTA", "KBV1-P3-KAPPA"]},
        },
        "native_v2": {
            "file_name": "engineering_native_v2.pdf",
            "filters": {"crop": "rice", "region": "江苏", "document_type": "GUIDE", "year": 2026},
            "tokens": {1: ["KBV2-P1-ALPHA", "KBV2-P1-BETA", "KBV2-P1-GAMMA"], 2: ["KBV2-P2-DELTA", "KBV2-P2-EPSILON", "KBV2-P2-ZETA"], 3: ["KBV2-P3-ETA", "KBV2-P3-THETA", "KBV2-P3-IOTA", "KBV2-P3-KAPPA"]},
        },
        "blank_page": {
            "file_name": "engineering_blank_page.pdf",
            "filters": {"crop": "rice", "document_type": "TEST_CASE"},
            "tokens": {1: ["KBBLANK-P1-A", "KBBLANK-P1-B", "KBBLANK-P1-C", "KBBLANK-P1-D", "KBBLANK-P1-E"], 3: ["KBBLANK-P3-A", "KBBLANK-P3-B", "KBBLANK-P3-C", "KBBLANK-P3-D", "KBBLANK-P3-E"]},
        },
        "duplicate_original": {
            "file_name": "engineering_duplicate_original.pdf",
            "filters": {"crop": "rice", "document_type": "TEST_CASE"},
            "tokens": {1: ["KBDUP-P1-A", "KBDUP-P1-B", "KBDUP-P1-C", "KBDUP-P1-D", "KBDUP-P1-E"], 2: ["KBDUP-P2-A", "KBDUP-P2-B", "KBDUP-P2-C", "KBDUP-P2-D", "KBDUP-P2-E"]},
        },
        "duplicate_renamed": {"file_name": "engineering_duplicate_renamed.pdf", "duplicate_of": "duplicate_original"},
        "scanned": {"file_name": "engineering_scanned.pdf", "scanned": True},
    }
    _native_pdf(
        PDF_DIR / catalog["native_v1"]["file_name"],
        "工程水稻知识夹具 V1",
        [["第一章 分蘖期工程说明", *catalog["native_v1"]["tokens"][1]], ["第二章 工程表格文本", *catalog["native_v1"]["tokens"][2], "指标  低  中  高", "样例  1   2   3"], ["第三章 引用解析", *catalog["native_v1"]["tokens"][3]]],
    )
    _native_pdf(
        PDF_DIR / catalog["native_v2"]["file_name"],
        "工程水稻知识夹具 V2",
        [["第一章 版本更新", *catalog["native_v2"]["tokens"][1]], ["第二章 版本表格", *catalog["native_v2"]["tokens"][2], "项目  V1  V2", "样例  A   B"], ["第三章 版本追溯", *catalog["native_v2"]["tokens"][3]]],
    )
    _native_pdf(
        PDF_DIR / catalog["blank_page"]["file_name"],
        "工程空白页检测夹具",
        [["第一页有效文本", *catalog["blank_page"]["tokens"][1]], None, ["第三页有效文本", *catalog["blank_page"]["tokens"][3]]],
    )
    duplicate_path = PDF_DIR / catalog["duplicate_original"]["file_name"]
    _native_pdf(
        duplicate_path,
        "工程重复文件检测夹具",
        [["第一页重复检测", *catalog["duplicate_original"]["tokens"][1]], ["第二页重复检测", *catalog["duplicate_original"]["tokens"][2]]],
    )
    duplicate_bytes = duplicate_path.read_bytes()
    (PDF_DIR / catalog["duplicate_renamed"]["file_name"]).write_bytes(duplicate_bytes)
    _rasterize(duplicate_path, PDF_DIR / catalog["scanned"]["file_name"])
    for spec in catalog.values():
        path = PDF_DIR / spec["file_name"]
        spec["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        spec["size_bytes"] = path.stat().st_size
    (OUTPUT / "fixture_catalog.json").write_text(
        json.dumps({"markers": MARKERS, "fixtures": catalog}, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    _write_eval(catalog)


if __name__ == "__main__":
    main()
