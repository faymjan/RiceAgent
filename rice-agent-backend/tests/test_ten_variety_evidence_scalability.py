from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.models import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgePage,
    Organization,
    RiceVariety,
    RiceVarietyCharacteristicVersion,
    RiceVarietyEvidenceLink,
    RiceVarietyImportBatch,
    RiceVarietyReviewBatch,
    RiceVarietyReviewDecision,
    User,
)
from app.db.session import get_db
from app.main import app
from app.services import (
    auth_context_service,
    rice_variety_evidence_batch_service,
    rice_variety_review_service,
    rice_variety_service,
)


LOCAL_DB = Path(__file__).resolve().parents[1] / "data" / "rice_variety_candidates_20260806.sqlite3"
TARGET_NAMES = [
    "扬农粳3426",
    "华浙糯2号",
    "武粳8367",
    "武香粳900",
    "武香粳9050",
    "洪农粳5号（洪农粳8218）",
    "越光518",
    "扬粳9124（扬粳M9124）",
    "金扬软玉",
    "中垦香6号",
]
CONTROL_NAMES = TARGET_NAMES[:3]
EXPECTED_IDS = {
    "扬农粳3426": "rv_b55f9eb54984f98c2e80403594af4d89",
    "华浙糯2号": "rv_e5b541041f1afa38e9dfab03c8d50a1a",
    "武粳8367": "rv_9ccd5b7946d02ccbd136775ceeee80fe",
    "武香粳900": "rv_2fdbd201f18cc2a63591b302fe202c2b",
    "武香粳9050": "rv_4b6a7f9642a8051f6b99e5b275e8c851",
    "洪农粳5号（洪农粳8218）": "rv_579b83add11a7c6b1d6aae57604c91fc",
    "越光518": "rv_5980c67ad78103e2524b51e05d3759a4",
    "扬粳9124（扬粳M9124）": "rv_7817ce087d14296c6c5691d8c5107ae2",
    "金扬软玉": "rv_f2f6060e6863a49b7698464603747950",
    "中垦香6号": "rv_aeedf6ed59c0bc18cd539af12506cd49",
}
EXPECTED_APPROVALS = {
    "扬农粳3426": "苏审稻20230018",
    "华浙糯2号": "苏审稻20240080",
    "武粳8367": "苏审稻20230022",
    "武香粳900": "苏审20230005",
    "武香粳9050": "苏审20230010",
    "洪农粳5号（洪农粳8218）": "苏审20230008",
    "越光518": "苏审20230021",
    "扬粳9124（扬粳M9124）": "苏审稻20230036",
    "金扬软玉": "苏审20230020",
    "中垦香6号": "苏审20220077",
}


@pytest.mark.skipif(not LOCAL_DB.is_file(), reason="local candidate database is absent")
def test_real_ten_variety_inventory_resolves_exact_ids_aliases_and_review_reduction():
    engine = create_engine(f"sqlite:///{LOCAL_DB.as_posix()}", future=True)
    try:
        with Session(engine) as db:
            inventory = rice_variety_evidence_batch_service.build_evidence_inventory(
                db,
                org_id="org_demo",
                target_canonical_names=TARGET_NAMES,
                control_canonical_names=CONTROL_NAMES,
            )
            matrix = {item["canonical_name"]: item for item in inventory["matrix"]}
            assert {name: matrix[name]["variety_id"] for name in TARGET_NAMES} == EXPECTED_IDS
            assert {name: matrix[name]["approval_number"] for name in TARGET_NAMES} == EXPECTED_APPROVALS
            assert all(matrix[name]["evidence_inventory_status"] == "ALREADY_REVIEWED_LOCKED" for name in CONTROL_NAMES)
            pdf_upgraded = {"武香粳9050", "越光518", "金扬软玉"}
            excel_only = {"武香粳900", "洪农粳5号（洪农粳8218）", "扬粳9124（扬粳M9124）", "中垦香6号"}
            assert all(matrix[name]["evidence_inventory_status"] == "FULL_PDF_EVIDENCE" for name in pdf_upgraded)
            assert all(matrix[name]["evidence_inventory_status"] == "EXCEL_ONLY" for name in excel_only)
            assert all(matrix[name]["pdf_document_count"] == 1 for name in CONTROL_NAMES)
            assert all(matrix[name]["pdf_document_count"] == 1 for name in pdf_upgraded)
            assert all(matrix[name]["pdf_document_count"] == 0 for name in excel_only)
            assert inventory["evidence_status_counts"] == {
                "ALREADY_REVIEWED_LOCKED": 3,
                "EXCEL_ONLY": 4,
                "FULL_PDF_EVIDENCE": 3,
            }
            assert inventory["missing_evidence_count"] == 4
            assert inventory["locked_control_count"] == 3
            assert inventory["fields_requiring_manual_review"] == 39
            assert inventory["total_candidate_fields"] > inventory["fields_requiring_manual_review"]
            assert inventory["manual_review_reduction_rate"] > 0.85
            assert matrix["武粳8367"]["multiple_context_count"] == 7
            assert {(item["canonical_name"], item["alias_name"], item["alias_type"], item["review_status"]) for item in inventory["alias_candidates"]} == {
                ("洪农粳5号（洪农粳8218）", "洪农粳8218", "ALIAS_CANDIDATE", "NEEDS_REVIEW"),
                ("扬粳9124（扬粳M9124）", "扬粳M9124", "ALIAS_CANDIDATE", "NEEDS_REVIEW"),
            }
            assert all(not item["decision"] and not item["reviewer"] and not item["comment"] for item in inventory["manual_review_queue"])
    finally:
        engine.dispose()


@pytest.mark.skipif(not LOCAL_DB.is_file(), reason="local candidate database is absent")
def test_evidence_batch_is_idempotent_api_visible_and_preserves_controls(tmp_path: Path):
    database = tmp_path / "ten_variety.sqlite3"
    shutil.copy2(LOCAL_DB, database)
    engine = create_engine(f"sqlite:///{database.as_posix()}", future=True)
    with Session(engine) as db:
        inventory = rice_variety_evidence_batch_service.build_evidence_inventory(
            db,
            org_id="org_demo",
            target_canonical_names=TARGET_NAMES,
            control_canonical_names=CONTROL_NAMES,
        )
        control_ids = inventory["control_variety_ids"]
        before = {
            "decisions": db.scalar(select(func.count()).select_from(RiceVarietyReviewDecision).where(RiceVarietyReviewDecision.variety_id.in_(control_ids))),
            "links": db.scalar(select(func.count()).select_from(RiceVarietyEvidenceLink).where(RiceVarietyEvidenceLink.variety_id.in_(control_ids))),
        }
        import_batch_id = db.scalar(
            select(RiceVarietyCharacteristicVersion.source_batch_id).where(
                RiceVarietyCharacteristicVersion.variety_id == inventory["target_variety_ids"][0]
            )
        )
        first, reused_first = rice_variety_evidence_batch_service.create_or_reuse_evidence_batch(
            db,
            org_id="org_demo",
            import_batch_id=import_batch_id,
            batch_code="ten_variety_scalability_trial_test",
            title="ten variety scalability test",
            created_by="test",
            inventory=inventory,
        )
        second, reused_second = rice_variety_evidence_batch_service.create_or_reuse_evidence_batch(
            db,
            org_id="org_demo",
            import_batch_id=import_batch_id,
            batch_code="ten_variety_scalability_trial_test",
            title="ten variety scalability test",
            created_by="test",
            inventory=inventory,
        )
        assert not reused_first and reused_second and first.review_batch_id == second.review_batch_id
        after = {
            "decisions": db.scalar(select(func.count()).select_from(RiceVarietyReviewDecision).where(RiceVarietyReviewDecision.variety_id.in_(control_ids))),
            "links": db.scalar(select(func.count()).select_from(RiceVarietyEvidenceLink).where(RiceVarietyEvidenceLink.variety_id.in_(control_ids))),
        }
        assert before == after

        def override_db():
            yield db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(
            user_id="reviewer", org_id="org_demo", role="org_admin"
        )
        try:
            client = TestClient(app)
            listed = client.get("/api/rice-variety-evidence-batches")
            detail = client.get(f"/api/rice-variety-evidence-batches/{first.review_batch_id}")
            assert listed.status_code == 200 and listed.json()["total"] >= 1
            assert any(item["batch_id"] == first.review_batch_id for item in listed.json()["items"])
            assert detail.status_code == 200
            payload = detail.json()
            assert payload["batch_status"] == "COMPLETED"
            assert payload["variety_count"] == 10
            assert payload["review_queue_count"] == 39
            assert payload["missing_evidence_count"] == 4
            assert payload["approved_new_count"] == 0
            assert payload["locked_control_count"] == 3
        finally:
            app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.skipif(not LOCAL_DB.is_file(), reason="local candidate database is absent")
def test_agent_context_and_cultivation_gate_for_control_and_two_unreviewed_samples():
    engine = create_engine(f"sqlite:///{LOCAL_DB.as_posix()}", future=True)
    try:
        with Session(engine) as db:
            control = rice_variety_service.build_variety_agent_context(
                variety_id=EXPECTED_IDS["扬农粳3426"], org_id="org_demo", db=db
            )
            assert control["approved_identity"] and control["approved_approval_metadata"]
            assert control["approved_numeric_parameters"] == []
            assert control["algorithm_default_parameters"] == []
            for name in ("武香粳900", "洪农粳5号（洪农粳8218）"):
                context = rice_variety_service.build_variety_agent_context(
                    variety_id=EXPECTED_IDS[name], org_id="org_demo", db=db
                )
                assert context["approved_identity"] is None
                assert context["approved_approval_metadata"] is None
                assert context["candidate_characteristics"] and context["candidate_numeric_parameters"]
                assert context["algorithm_default_parameters"] == []
                assert "UNAPPROVED_VARIETY_PARAMETER" in context["warnings"]
                assert rice_variety_service.prepare_cultivation_variety_params(
                    explicit_params=None, structured_candidate=context
                ) is None
    finally:
        engine.dispose()


def _batch_review_engine(tmp_path: Path):
    engine = create_engine(f"sqlite:///{(tmp_path / 'batch_import.sqlite3').as_posix()}", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                Organization(id="org_demo", name="Demo"),
                User(id="reviewer", org_id="org_demo", username="reviewer", display_name="Reviewer", role="org_admin"),
                RiceVarietyImportBatch(
                    import_batch_id="import_fixture",
                    org_id="org_demo",
                    batch_code="fixture",
                    dataset_type="ENGINEERING_REVIEW_FIXTURE",
                    source_origin_status="FIXTURE",
                    provenance_status="FIXTURE",
                    usage_rights="TEST_ONLY",
                    characteristics_file_sha256="a" * 64,
                    cultivation_file_sha256="b" * 64,
                    status="IMPORTED",
                ),
            ]
        )
        for index in range(10):
            variety_id = f"fixture_variety_{index}"
            document_id = f"fixture_doc_{index}"
            version_id = f"fixture_ver_{index}"
            chunk_id = f"fixture_chunk_{index}"
            file_sha = hashlib.sha256(f"fixture-{index}".encode()).hexdigest()
            db.add_all(
                [
                    RiceVariety(
                        variety_id=variety_id,
                        org_id="org_demo",
                        canonical_name=f"工程品种{index}",
                        normalized_name=f"工程品种{index}",
                    ),
                    RiceVarietyCharacteristicVersion(
                        characteristic_version_id=f"fixture_char_{index}",
                        variety_id=variety_id,
                        source_batch_id="import_fixture",
                        value_details="{}",
                        source_raw_row_ids="[]",
                    ),
                    KnowledgeDocument(
                        document_id=document_id,
                        org_id="org_demo",
                        original_file_name=f"fixture_{index}.pdf",
                        title=f"工程品种{index}",
                        document_type="ENGINEERING_REVIEW_FIXTURE",
                        crop="rice",
                        current_version_id=version_id,
                        created_by="test",
                    ),
                    KnowledgeDocumentVersion(
                        version_id=version_id,
                        document_id=document_id,
                        org_id="org_demo",
                        version_number=1,
                        file_sha256=file_sha,
                        file_size=1,
                        storage_name=f"fixture_{index}.pdf",
                        page_count=1,
                        parser_type="test",
                        parser_version="1",
                        chunker_version="1",
                    ),
                    KnowledgePage(
                        page_id=f"fixture_page_{index}",
                        document_id=document_id,
                        document_version_id=version_id,
                        page_number=1,
                        extracted_text=f"工程品种{index}",
                        text_length=5,
                        extraction_status="SUCCESS",
                        parser_version="1",
                        page_hash=file_sha,
                    ),
                    KnowledgeChunk(
                        chunk_id=chunk_id,
                        document_id=document_id,
                        document_version_id=version_id,
                        page_start=1,
                        page_end=1,
                        chunk_index=0,
                        chunk_text=f"工程品种{index}",
                        chunk_hash=file_sha,
                        token_estimate=5,
                        parser_version="1",
                        chunker_version="1",
                    ),
                    RiceVarietyEvidenceLink(
                        evidence_link_id=f"fixture_evidence_{index}",
                        org_id="org_demo",
                        variety_id=variety_id,
                        target_entity_type="RICE_VARIETY",
                        target_entity_id=variety_id,
                        review_scope="VARIETY_IDENTITY",
                        evidence_status="PAGE_VERIFIED",
                        source_raw_row_ids="[]",
                        source_document_id=document_id,
                        source_document_version_id=version_id,
                        source_page_start=1,
                        source_page_end=1,
                        source_chunk_ids=json.dumps([chunk_id]),
                        file_sha256=file_sha,
                        citation_label=f"工程品种{index} 第1页",
                        evidence_details_json="[]",
                        created_by="test",
                    ),
                ]
            )
        db.commit()
    return engine


def _write_batch_fixture(path: Path, count: int, *, locked_index: int | None = None) -> None:
    workbook = Workbook()
    summary = workbook.active
    summary.title = "批次摘要"
    summary["A1"] = "ENGINEERING_REVIEW_FIXTURE"
    manual = workbook.create_sheet("人工决策录入")
    headers = [
        "review_scope",
        "target_entity_type",
        "target_entity_id",
        "evidence_status",
        "current_decision",
        "人工决策（空白待填）",
        "人工审核人（空白待填）",
        "人工审核意见（空白待填）",
        "variety_id",
        "review_locked",
    ]
    for column, header in enumerate(headers, 1):
        manual.cell(4, column, header)
    for index in range(count):
        row = index + 5
        manual.cell(row, 1, "VARIETY_IDENTITY")
        manual.cell(row, 2, "RICE_VARIETY")
        manual.cell(row, 3, f"fixture_variety_{index}")
        manual.cell(row, 4, "PAGE_VERIFIED")
        manual.cell(row, 6, "NEEDS_MORE_EVIDENCE")
        manual.cell(row, 7, "reviewer")
        manual.cell(row, 8, "工程fixture：仅验证批量事务与幂等，不批准真实数据。")
        manual.cell(row, 9, f"fixture_variety_{index}")
        manual.cell(row, 10, index == locked_index)
    workbook.save(path)
    workbook.close()


def test_batch_workbook_without_dimension_metadata_reports_empty_decisions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    import openpyxl

    engine = _batch_review_engine(tmp_path)
    workbook_path = tmp_path / "artifact_style_empty_decisions.xlsx"
    _write_batch_fixture(workbook_path, 10)
    workbook = openpyxl.load_workbook(workbook_path)
    manual = workbook["人工决策录入"]
    for row in range(5, 15):
        for column in range(6, 9):
            manual.cell(row, column).value = None
    workbook.save(workbook_path)
    workbook.close()
    original_load_workbook = openpyxl.load_workbook

    def load_without_dimensions(*args, **kwargs):
        loaded = original_load_workbook(*args, **kwargs)
        loaded["人工决策录入"]._max_column = None
        return loaded

    monkeypatch.setattr(openpyxl, "load_workbook", load_without_dimensions)
    try:
        with Session(engine) as db:
            dry_run = rice_variety_review_service.dry_run_review_workbook(
                db, workbook_path=workbook_path, org_id="org_demo"
            )
            assert dry_run["status"] == "NO_DECISIONS"
            assert dry_run["decision_counts"] == {"NO_DECISION": 10}
            assert dry_run["expected_writes"] == 0
            assert dry_run["algorithm_default_approved"] == 0
            assert dry_run["conflict_rule_input_approved"] == 0
    finally:
        engine.dispose()


def test_five_variety_batch_importer_is_idempotent_and_approval_safe(tmp_path: Path):
    engine = _batch_review_engine(tmp_path)
    workbook = tmp_path / "five_variety_fixture.xlsx"
    _write_batch_fixture(workbook, 5)
    try:
        with Session(engine) as db:
            dry_run = rice_variety_review_service.dry_run_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            assert dry_run["batch_mode"] and dry_run["status"] == "READY"
            assert dry_run["valid_decision_count"] == 5
            first = rice_variety_review_service.import_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            second = rice_variety_review_service.import_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            assert first["succeeded_variety_count"] == 5 and first["review_decision_writes"] == 5
            assert second["idempotent"] and second["new_decisions"] == 0
            assert db.scalar(select(func.count()).select_from(RiceVarietyReviewDecision)) == 5
            assert db.scalar(
                select(func.count()).select_from(RiceVarietyReviewDecision).where(
                    RiceVarietyReviewDecision.decision == "APPROVED"
                )
            ) == 0
            assert first["algorithm_default_approved_count"] == 0
            assert first["conflict_rule_input_approved_count"] == 0
    finally:
        engine.dispose()


def test_ten_variety_batch_importer_isolates_failure_and_blocks_locked_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    engine = _batch_review_engine(tmp_path)
    workbook = tmp_path / "ten_variety_fixture.xlsx"
    _write_batch_fixture(workbook, 10, locked_index=9)
    original = rice_variety_review_service._write_batch_review_plan_group

    def fail_one(db, **kwargs):
        if kwargs["plans"][0]["variety_id"] == "fixture_variety_4":
            raise RuntimeError("intentional per-variety fixture failure")
        return original(db, **kwargs)

    try:
        with Session(engine) as db:
            dry_run = rice_variety_review_service.dry_run_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            assert dry_run["status"] == "READY_WITH_BLOCKED"
            assert dry_run["valid_decision_count"] == 9
            assert dry_run["blocked_decision_count"] == 1
            assert any(error["issue"] == "REVIEW_LOCKED" for error in dry_run["errors"])
            monkeypatch.setattr(rice_variety_review_service, "_write_batch_review_plan_group", fail_one)
            first = rice_variety_review_service.import_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            assert first["status"] == "IMPORTED_WITH_FAILURES"
            assert first["succeeded_variety_count"] == 8
            assert first["failed_variety_count"] == 1
            assert first["review_decision_writes"] == 8
            assert db.scalar(select(func.count()).select_from(RiceVarietyReviewDecision)) == 8
            assert db.scalar(
                select(func.count()).select_from(RiceVarietyReviewDecision).where(
                    RiceVarietyReviewDecision.variety_id == "fixture_variety_4"
                )
            ) == 0
            assert db.scalar(
                select(func.count()).select_from(RiceVarietyReviewDecision).where(
                    RiceVarietyReviewDecision.variety_id == "fixture_variety_9"
                )
            ) == 0
            monkeypatch.setattr(rice_variety_review_service, "_write_batch_review_plan_group", original)
            second = rice_variety_review_service.import_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            third = rice_variety_review_service.import_review_workbook(
                db, workbook_path=workbook, org_id="org_demo"
            )
            assert second["review_decision_writes"] == 1
            assert third["idempotent"] and third["new_decisions"] == 0
            assert db.scalar(select(func.count()).select_from(RiceVarietyReviewDecision)) == 9
            assert db.scalar(
                select(func.count()).select_from(RiceVarietyReviewDecision).where(
                    RiceVarietyReviewDecision.decision == "APPROVED"
                )
            ) == 0
            assert db.scalar(select(func.count()).select_from(RiceVarietyReviewBatch)) == 9
    finally:
        engine.dispose()
