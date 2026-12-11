from __future__ import annotations

import json
from pathlib import Path

import fitz
import pytest
from sqlalchemy.orm import Session

from app.db.models import Organization
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.services import rag_service
from scripts import provision_minimal_governed_page_aware_store as provisioner


def _manifest_row(sha256: str, relative: str) -> dict[str, object]:
    return {
        "pilot_index": 1,
        "legacy_source_title": "Verified pilot title",
        "topic_group": "test topic",
        "original_filename": "verified.pdf",
        "relative_source_path": relative,
        "sha256": sha256,
        "page_count": 1,
        "file_size": 0,
        "duplicate_status": "UNIQUE_SHA256",
        "native_text_status": "NATIVE_TEXT_VERIFIED",
        "ocr_required": False,
        "traceability_status": "EXACT_ORIGINAL_FILENAME",
    }


def test_load_selection_rejects_non_pilot_manifest(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    queryset = tmp_path / "queries.json"
    manifest.write_text(json.dumps({"pilot_id": "wrong", "documents": []}), encoding="utf-8")
    queryset.write_text(json.dumps({"queries": []}), encoding="utf-8")
    with pytest.raises(provisioner.ProvisioningError, match="unexpected_pilot_manifest"):
        provisioner.load_selection(manifest, queryset)


def test_source_verification_rejects_sha_or_page_mismatch(tmp_path: Path) -> None:
    pdf_path = tmp_path / "doc.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "native text that is long enough for the configured threshold")
    pdf.save(pdf_path)
    pdf.close()
    actual_sha = provisioner._sha256_file(pdf_path)
    document = provisioner.SelectedDocument(
        pilot_index=1,
        title="test",
        topic="test",
        original_filename="doc.pdf",
        relative_source_path="doc.pdf",
        sha256=actual_sha,
        page_count=2,
        file_size=pdf_path.stat().st_size,
        query_id=None,
        query=None,
        gold_page=None,
    )
    assert provisioner.verify_source(document, tmp_path).status == "MISMATCH"


def test_batch_manifest_tracks_only_batch_rows(tmp_path: Path) -> None:
    # The database fixture contains no knowledge rows; an empty batch is a safe
    # rollback dry-run and must never reach outside its exact batch marker.
    configure_database_for_tests(f"sqlite:///{(tmp_path / 'knowledge.sqlite3').as_posix()}")
    db: Session = get_session_factory()()
    try:
        db.add(Organization(id="org_test", name="Test Org"))
        db.commit()
        manifest = provisioner.batch_manifest(db, batch_id="missing-batch", org_id="org_test")
        assert manifest["document_ids"] == []
        assert provisioner.rollback_batch(db, batch_id="missing-batch", org_id="org_test") == manifest
    finally:
        db.close()
        reset_engine()


def test_page_required_prompt_never_tells_model_page_metadata_is_unavailable() -> None:
    messages = rag_service._build_messages(
        "哪一页？",
        [],
        [],
        citation_requirement="PAGE_LEVEL_REQUIRED",
    )
    assert "已由服务端验证并可解析为真实文档页码" in messages[0]["content"]
    assert "不得声称页码不可用" in messages[0]["content"]
