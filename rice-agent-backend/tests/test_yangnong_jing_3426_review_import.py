from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.models import (
    RiceVarietyApproval,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyDataIssue,
    RiceVarietyEvidenceLink,
    RiceVarietyRawRow,
    RiceVarietyReviewBatch,
    RiceVarietyReviewDecision,
)
from app.db.session import get_db
from app.main import app
from app.services import auth_context_service, rice_variety_review_service, rice_variety_service


WORKSPACE_PARENT = Path(__file__).resolve().parents[3]
WORKBOOK = (
    WORKSPACE_PARENT
    / "rice-knowledge-assets"
    / "real_pdfs"
    / "variety_evidence_batch_20260807"
    / "yangnong_jing_3426"
    / "reports"
    / "yangnong_jing_3426_evidence_review.xlsx"
)
SOURCE_DB = Path(__file__).resolve().parents[1] / "data" / "rice_variety_candidates_20260806.sqlite3"
VARIETY_ID = "rv_b55f9eb54984f98c2e80403594af4d89"
ORIGINAL_APPROVAL_ID = "rv_approval_416598cd04e63030288930a204ff75ee"
CHARACTERISTIC_ID = "rv_char_7367d5d2f5c554d174845f1fb80821ed"
PARAMETER_ID = "rv_cult_2fe00e5c163a63ab7fee5dffb5377398"
ORIGINAL_EVIDENCE_IDS = {
    "rv_evidence_218917792b1246a1daa624f2dbd423a8",
    "rv_evidence_59c8baf3272691714d061056d1348685",
    "rv_evidence_96f2da1a1baa29cc659bb088052a9496",
    "rv_evidence_a0d392c118772b35f3acd0d1dc43cab3",
}


def _stable_hash(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


@pytest.fixture()
def review_engine(tmp_path: Path):
    database = tmp_path / "review.sqlite3"
    shutil.copy2(SOURCE_DB, database)
    connection = sqlite3.connect(database)
    try:
        user_columns = {row[1] for row in connection.execute("pragma table_info(users)")}
        if "password_hash" not in user_columns:
            # The mounted review evidence is an immutable pre-0012 snapshot.
            # Upgrade only this disposable copy so current ORM reads remain valid.
            connection.execute("alter table users add column password_hash varchar(512)")
        connection.execute(
            "delete from rice_variety_review_decision where variety_id=? and is_engineering_fixture=0",
            (VARIETY_ID,),
        )
        placeholders = ",".join("?" for _ in ORIGINAL_EVIDENCE_IDS)
        connection.execute(
            f"delete from rice_variety_evidence_link where variety_id=? and evidence_link_id not in ({placeholders})",
            (VARIETY_ID, *sorted(ORIGINAL_EVIDENCE_IDS)),
        )
        connection.execute(
            "delete from rice_variety_data_issue where variety_id=? and field_name='湿润育秧每亩播量'",
            (VARIETY_ID,),
        )
        connection.execute(
            "delete from rice_variety_approval where variety_id=? and approval_id<>? and approval_number='苏审稻20230018'",
            (VARIETY_ID, ORIGINAL_APPROVAL_ID),
        )
        connection.execute(
            "delete from rice_variety_review_batch where batch_code like 'rice_variety_review_import_%' "
            "or batch_code like 'yangnong_jing_3426_review_import_%'"
        )
        connection.commit()
    finally:
        connection.close()
    engine = create_engine(f"sqlite:///{database.as_posix()}", future=True)
    try:
        yield engine
    finally:
        engine.dispose()


def _snapshots(db: Session) -> dict[str, str]:
    raw_records = list(db.scalars(select(RiceVarietyRawRow).order_by(RiceVarietyRawRow.raw_row_id)))
    raw_rows = [
        {column.name: getattr(item, column.name) for column in item.__table__.columns}
        for item in raw_records
    ]
    characteristic = db.get(RiceVarietyCharacteristicVersion, CHARACTERISTIC_ID)
    cultivation = db.get(RiceVarietyCultivationParameterVersion, PARAMETER_ID)
    return {
        "raw_rows": _stable_hash(raw_rows),
        "characteristic": _stable_hash({column.name: getattr(characteristic, column.name) for column in characteristic.__table__.columns}),
        "cultivation": _stable_hash({column.name: getattr(cultivation, column.name) for column in cultivation.__table__.columns}),
    }


@pytest.mark.skipif(not WORKBOOK.is_file() or not SOURCE_DB.is_file(), reason="real review assets are not mounted")
def test_corrected_workbook_dry_run_is_strict_and_ready(review_engine):
    with Session(review_engine) as db:
        before_decisions = db.query(RiceVarietyReviewDecision).count()
        result = rice_variety_review_service.dry_run_review_workbook(
            db, workbook_path=WORKBOOK, org_id="org_demo"
        )
        assert result["status"] == "READY"
        assert result["workbook_sha256"] == hashlib.sha256(WORKBOOK.read_bytes()).hexdigest()
        assert result["reviewer"] == "费梦婕"
        assert result["reviewer_resolution"] == "WORKBOOK_ATTESTED_EXTERNAL_REVIEWER"
        assert result["non_empty_decision_count"] == 2
        assert result["valid_decision_count"] == 2
        assert result["blocked_decision_count"] == 0
        assert result["scope_counts"] == {"APPROVAL_METADATA": 1, "VARIETY_IDENTITY": 1}
        assert result["decision_counts"] == {"APPROVED": 2, "NO_DECISION": 4}
        assert result["original_value"] == "苏审20230018"
        assert result["proposed_corrected_value"] == "苏审稻20230018"
        assert result["expected_review_decision_writes"] == 2
        assert result["expected_new_versions"] == 1
        assert result["raw_rows_overwritten"] == 0
        assert result["candidate_values_overwritten"] == 0
        assert result["algorithm_default_approved"] == 0
        assert result["conflict_rule_input_approved"] == 0
        assert result["wet_seedbed_seed_rate_conflict"]["status"] == "NEEDS_MORE_EVIDENCE"
        assert db.query(RiceVarietyReviewDecision).count() == before_decisions


@pytest.mark.skipif(not WORKBOOK.is_file() or not SOURCE_DB.is_file(), reason="real review assets are not mounted")
def test_import_versions_correction_is_idempotent_and_preserves_safety_layers(review_engine):
    with Session(review_engine) as db:
        before = _snapshots(db)
        original = db.get(RiceVarietyApproval, ORIGINAL_APPROVAL_ID)
        original_snapshot = {column.name: getattr(original, column.name) for column in original.__table__.columns}
        first = rice_variety_review_service.import_review_workbook(
            db, workbook_path=WORKBOOK, org_id="org_demo"
        )
        second = rice_variety_review_service.import_review_workbook(
            db, workbook_path=WORKBOOK, org_id="org_demo"
        )
        assert first["idempotent"] is False and first["review_decision_writes"] == 2
        assert second["idempotent"] is True and second["review_decision_writes"] == 0
        assert first["review_decision_ids"] == second["review_decision_ids"]
        assert first["approved_identity_count"] == 1
        assert first["approved_approval_metadata_count"] == 1
        assert first["approved_descriptive_field_count"] == 0
        assert first["approved_numeric_query_field_count"] == 0
        assert first["algorithm_default_approved_count"] == 0
        assert first["conflict_rule_input_approved_count"] == 0
        assert db.query(RiceVarietyReviewDecision).filter_by(variety_id=VARIETY_ID).count() == 2
        assert db.query(RiceVarietyEvidenceLink).filter_by(variety_id=VARIETY_ID).count() == 5
        assert db.query(RiceVarietyReviewBatch).filter(
            RiceVarietyReviewBatch.batch_code.like("rice_variety_review_import_%")
        ).count() == 1

        original_after = db.get(RiceVarietyApproval, ORIGINAL_APPROVAL_ID)
        assert {column.name: getattr(original_after, column.name) for column in original_after.__table__.columns} == original_snapshot
        corrected = db.scalar(
            select(RiceVarietyApproval).where(
                RiceVarietyApproval.variety_id == VARIETY_ID,
                RiceVarietyApproval.approval_number == "苏审稻20230018",
            )
        )
        assert corrected is not None and corrected.approval_id != ORIGINAL_APPROVAL_ID
        approval_decision = db.scalar(
            select(RiceVarietyReviewDecision).where(
                RiceVarietyReviewDecision.variety_id == VARIETY_ID,
                RiceVarietyReviewDecision.review_scope == "APPROVAL_METADATA",
            )
        )
        assert json.loads(approval_decision.original_value_json)["approval_number"] == "苏审20230018"
        assert json.loads(approval_decision.revised_value_json)["approval_number"] == "苏审稻20230018"
        assert json.loads(approval_decision.review_metadata_json)["workbook_sha256"] == first["workbook_sha256"]
        issue = db.scalar(
            select(RiceVarietyDataIssue).where(
                RiceVarietyDataIssue.variety_id == VARIETY_ID,
                RiceVarietyDataIssue.field_name == "湿润育秧每亩播量",
            )
        )
        assert issue is not None and issue.status == "OPEN"
        assert {item["value"] for item in json.loads(issue.raw_values)} == {"20~25公斤"}
        after = _snapshots(db)
        assert after == before

        context = rice_variety_service.build_variety_agent_context(
            variety_id=VARIETY_ID, org_id="org_demo", db=db
        )
        assert context["approved_identity"]["canonical_name"] == "扬农粳3426"
        assert context["approval_number"] == "苏审稻20230018"
        assert context["approved_approval_metadata"]["approval_number"] == "苏审稻20230018"
        assert context["approved_descriptive_data"] == []
        assert context["approved_numeric_parameters"] == []
        assert context["algorithm_default_parameters"] == []
        assert context["candidate_numeric_parameters"]
        assert "UNAPPROVED_VARIETY_PARAMETER" in context["review_warnings"]
        assert "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION" in context["review_warnings"]
        assert rice_variety_service.prepare_cultivation_variety_params(
            explicit_params=None,
            structured_candidate={"review_status": "NORMALIZED", "approved_values": {"pure_nitrogen": 20}},
        ) is None
        assert rice_variety_service.prepare_cultivation_variety_params(
            explicit_params={"pure_nitrogen": 18}, structured_candidate=context
        ) == {"pure_nitrogen": 18}

        def override_db():
            yield db

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(
            user_id="offline_verifier", org_id="org_demo", role="org_admin"
        )
        try:
            client = TestClient(app)
            status = client.get(f"/api/rice-varieties/{VARIETY_ID}/review-status")
            evidence = client.get(f"/api/rice-varieties/{VARIETY_ID}/evidence")
            assert status.status_code == 200 and evidence.status_code == 200
            payload = status.json()
            assert payload["approved_identity"]["canonical_name"] == "扬农粳3426"
            assert payload["approved_approval_metadata"]["approval_number"] == "苏审稻20230018"
            assert payload["approved_descriptive_fields"] == []
            assert payload["approved_numeric_fields"] == []
            assert payload["algorithm_default_parameters"] == []
            assert payload["candidate_fields"]["numeric"]
            assert payload["conflicting_fields"][0]["field_name"] == "湿润育秧每亩播量"
            assert payload["needs_more_evidence"] == [
                {"field_name": "湿润育秧每亩播量", "status": "NEEDS_MORE_EVIDENCE"}
            ]
            assert evidence.json()["total"] == 5

            app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(
                user_id="ordinary", org_id="org_demo", role="user"
            )
            post_body = {
                "target_entity_type": "RICE_VARIETY",
                "target_entity_id": VARIETY_ID,
                "review_scope": "VARIETY_IDENTITY",
                "decision": "APPROVED",
            }
            assert client.post(f"/api/rice-varieties/{VARIETY_ID}/review-decisions", json=post_body).status_code == 403
        finally:
            app.dependency_overrides.clear()


@pytest.mark.skipif(not WORKBOOK.is_file() or not SOURCE_DB.is_file(), reason="real review assets are not mounted")
def test_manual_template_rejects_forbidden_scope_approval_without_modifying_source(review_engine, tmp_path: Path):
    modified = tmp_path / "forbidden.xlsx"
    shutil.copy2(WORKBOOK, modified)
    workbook = load_workbook(modified)
    workbook["人工决策录入"]["F9"] = "APPROVED"
    workbook["人工决策录入"]["G9"] = "费梦婕"
    workbook["人工决策录入"]["H9"] = "尝试批准算法默认参数"
    workbook.save(modified)
    with Session(review_engine) as db:
        before = db.query(RiceVarietyReviewDecision).count()
        result = rice_variety_review_service.dry_run_review_workbook(
            db, workbook_path=modified, org_id="org_demo"
        )
        assert result["status"] == "READY_WITH_BLOCKED"
        assert result["algorithm_default_attempt_count"] == 1
        assert result["expected_review_decision_writes"] == 2
        assert any(error["row"] == 9 and error["issue"] == "SCOPE_NOT_ALLOWED_THIS_RUN" for error in result["errors"])
        assert db.query(RiceVarietyReviewDecision).count() == before
