import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = ROOT / "fixtures" / "knowledge_base_engineering"
REQUIRED_MARKERS = {
    "ENGINEERING_KB_FIXTURE",
    "NOT_PRODUCTION_KNOWLEDGE",
    "NOT_FINAL_THESIS_DATASET",
    "NO_AGRONOMIC_AUTHORITY",
}


def test_engineering_pdf_catalog_and_eval_dataset_are_complete():
    catalog = json.loads((FIXTURE_ROOT / "fixture_catalog.json").read_text(encoding="utf-8"))
    assert set(catalog["markers"]) == REQUIRED_MARKERS
    assert 5 <= len(catalog["fixtures"]) <= 10
    for spec in catalog["fixtures"].values():
        path = FIXTURE_ROOT / "pdfs" / spec["file_name"]
        assert path.is_file()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == spec["sha256"]
    cases = [
        json.loads(line)
        for line in (FIXTURE_ROOT / "retrieval_eval.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert 30 <= len(cases) <= 50
    required_fields = {
        "case_id",
        "query",
        "expected_document_id",
        "expected_page_start",
        "expected_page_end",
        "expected_chunk_ids",
        "expected_filters",
        "expected_no_result",
        "notes",
    }
    assert all(required_fields <= set(case) for case in cases)
    assert len({case["case_id"] for case in cases}) == len(cases)


def test_duplicate_fixture_has_identical_bytes_and_scanned_fixture_has_no_text_layer():
    catalog = json.loads((FIXTURE_ROOT / "fixture_catalog.json").read_text(encoding="utf-8"))["fixtures"]
    assert catalog["duplicate_original"]["sha256"] == catalog["duplicate_renamed"]["sha256"]
    import fitz

    scanned = fitz.open(FIXTURE_ROOT / "pdfs" / catalog["scanned"]["file_name"])
    try:
        assert scanned.page_count >= 2
        assert all(not page.get_text("text").strip() for page in scanned)
        assert all(page.get_images(full=True) for page in scanned)
    finally:
        scanned.close()
