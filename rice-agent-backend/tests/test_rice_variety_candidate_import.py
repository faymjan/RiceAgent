from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.adapters.algorithm_adapters import CultivationAdapter
from app.db.base import Base
from app.db.models import (
    AgronomicRule,
    AgronomicRuleVersion,
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentVersion,
    KnowledgePage,
    Organization,
    RiceVariety,
    RiceVarietyCharacteristicVersion,
    RiceVarietyCultivationParameterVersion,
    RiceVarietyImportBatch,
    RiceVarietyRawRow,
    RiceVarietyReviewBatch,
    RiceVarietyReviewDecision,
    User,
)
from app.db.session import get_db
from app.main import app
from app.schemas.algorithms import AlgorithmGatewayRequest
from app.schemas.rice_variety_review import RiceVarietyReviewDecisionCreate
from app.services import auth_context_service, rice_variety_review_service, rice_variety_service
from app.services.algorithm_service import start_cultivation_gateway
from app.services.rice_variety_import_service import (
    CULTIVATION_ROLE,
    _row_values,
    build_candidate_bundle,
    import_candidate_bundle,
    normalize_variety_name,
    normalize_year,
    parse_value,
)
from app.services.rice_variety_review_workflow_service import build_high_value_shortlist, persist_review_batch
from app.services.variety_parameter_service import normalize_variety_name as answer_normalize_name
from scripts import migrate_rice_variety_scoped_review, migrate_rice_variety_structured_data


BATCH_ROOT = Path(r"E:\A-PL\rice-knowledge-assets\structured\batch_20260806")
REVIEW_WORKBOOK = BATCH_ROOT / "reports" / "candidate_import" / "variety_candidate_review.xlsx"


@pytest.fixture(scope="module")
def bundle():
    assert BATCH_ROOT.exists(), "the read-only structured-data batch is required for this acceptance suite"
    return build_candidate_bundle(BATCH_ROOT)


@pytest.fixture(scope="module")
def imported_db(bundle, tmp_path_factory):
    database_path = tmp_path_factory.mktemp("rice_variety_candidate") / "candidate.sqlite3"
    engine = create_engine(f"sqlite:///{database_path.as_posix()}", future=True)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        first = import_candidate_bundle(db, bundle, org_id="org_demo")
        second = import_candidate_bundle(db, bundle, org_id="org_demo")
        assert first["created"] is True
        assert second["idempotent"] is True
    yield engine
    engine.dispose()


def test_manifest_sha_sheet_header_and_all_raw_rows(bundle):
    files = {item["file_role"]: item for item in bundle.files}
    assert files["VARIETY_CHARACTERISTICS"]["file_sha256"] == "bf0d55823dc34a35e947713e1ab4219951ecc3b13d51c9b0b41a24e4488ca85e"
    assert files["CULTIVATION_PARAMETERS"]["file_sha256"] == "bba07b815d64600084cb1c02bfabe3df40da9d1d8637ef8cfdfdbed9fdd8660f"
    assert (files["VARIETY_CHARACTERISTICS"]["sheet_name"], files["VARIETY_CHARACTERISTICS"]["row_count"], files["VARIETY_CHARACTERISTICS"]["column_count"]) == ("品种特征特性", 336, 16)
    assert (files["CULTIVATION_PARAMETERS"]["sheet_name"], files["CULTIVATION_PARAMETERS"]["row_count"], files["CULTIVATION_PARAMETERS"]["column_count"]) == ("Sheet1", 353, 28)
    assert len(bundle.raw_rows) == 689
    assert len({row["raw_row_hash"] for row in bundle.raw_rows}) == 689
    assert all(not item["stored_reference"].startswith(("E:\\", "C:\\", "/")) for item in bundle.files)


def test_raw_cell_snapshots_preserve_display_type_dash_and_null(bundle):
    cells = [cell for row in bundle.raw_rows for cell in row["cells"]]
    assert all({"raw_value", "display_value", "data_type", "number_format"} <= set(cell) for cell in cells)
    assert any(cell["is_dash_marker"] and not cell["is_blank_null"] for cell in cells)
    assert any(cell["is_blank_null"] and not cell["is_dash_marker"] for cell in cells)
    assert any(isinstance(cell["display_value"], str) and "%" in cell["display_value"] for cell in cells)


def test_auditable_numeric_unit_percent_range_and_missing_parsing():
    day = parse_value("149.1天", field_name="全生育期", expected_unit="day")
    percent = parse_value("91.8%", field_name="结实率", expected_unit="ratio")
    decimal = parse_value(0.918, field_name="结实率", expected_unit="ratio")
    points = parse_value(91.8, field_name="结实率", expected_unit="ratio")
    range_value = parse_value("18-20公斤", field_name="亩施纯氮", expected_unit="kg N/亩")
    dash = parse_value("—", field_name="亩施纯氮", expected_unit="kg N/亩")
    missing = parse_value(None, field_name="亩施纯氮", expected_unit="kg N/亩")
    placeholder = parse_value("34%", field_name="结实率", expected_unit="ratio")
    assert (day["normalized_value"], day["unit"], day["parse_status"]) == (149.1, "day", "PARSED_WITH_UNIT")
    assert percent["normalized_value"] == pytest.approx(0.918)
    assert decimal["normalized_value"] == pytest.approx(0.918)
    assert points["normalized_value"] == pytest.approx(0.918)
    assert points["conversion_formula"]
    assert (range_value["min_value"], range_value["max_value"], range_value["unit"]) == (18.0, 20.0, "kg N/亩")
    assert dash["parse_status"] == "NOT_REPORTED" and dash["normalized_value"] is None
    assert missing["parse_status"] == "MISSING" and missing["normalized_value"] is None
    assert placeholder["parse_status"] == "PLACEHOLDER_34_UNRESOLVED" and placeholder["normalized_value"] is None


def test_year_normalization_missingness_and_distribution(bundle):
    assert normalize_year(2019)[0] == 2019
    assert normalize_year("2019年")[0] == 2019
    assert normalize_year(None)[0] is None
    assert bundle.summary["year_missing_count"] == 3
    assert bundle.summary["year_distribution"] == {
        "2019": 11, "2020": 90, "2021": 83, "2022": 114,
        "2023": 42, "2024": 10, "unknown": 3,
    }
    missing_versions = [item for item in bundle.cultivation_parameters if item["production_trial_year"] is None]
    assert missing_versions and all(item["review_status"] == "NEEDS_REVIEW" for item in missing_versions)


def test_duplicates_conflicts_and_special_records_are_recomputed_and_preserved(bundle):
    assert bundle.summary["exact_full_row_duplicate_group_count"] == 0
    assert bundle.summary["duplicate_excluding_business_sequence_group_count"] == 67
    assert bundle.summary["duplicate_excluding_business_sequence_row_count"] == 134
    assert bundle.summary["conflict_group_count"] == 71
    assert bundle.summary["conflict_row_count"] == 142
    special_raw = [
        row for row in bundle.raw_rows
        if row["role"] == CULTIVATION_ROLE
        and _row_values(row).get("品种名称") == "中科盐10号"
        and row["source_row_number"] in {180, 184}
    ]
    assert {row["source_row_number"] for row in special_raw} == {180, 184}
    special_ids = {row["raw_row_id"] for row in special_raw}
    versions = [item for item in bundle.cultivation_parameters if special_ids & set(item["source_raw_row_ids"])]
    assert len(versions) == 2
    assert all(item["review_status"] == "NEEDS_REVIEW" for item in versions)


def test_placeholder_abnormal_same_name_approvals_and_alias_candidates(bundle):
    assert bundle.summary["placeholder_34_count"] == 3
    assert bundle.summary["abnormal_issue_count"] == 587
    same_name = [item for item in bundle.issues if item["issue_type"] == "SAME_NAME_MULTIPLE_APPROVAL_NUMBERS"]
    assert len(same_name) == 1
    assert any(item["alias_type"] == "ALIAS_CANDIDATE" and item["review_status"] == "NEEDS_REVIEW" for item in bundle.aliases)
    assert bundle.summary["alias_candidate_source_observation_count"] == 297


def test_name_normalization_is_conservative_and_fuzzy_links_are_not_formal(bundle):
    assert normalize_variety_name("  南粳（46）  ") == "南粳(46)"
    assert normalize_variety_name("南梗46") == "南梗46"
    assert answer_normalize_name("南梗46") == "南梗46"
    fuzzy = [item for item in bundle.record_links if item["match_type"] in {"AMBIGUOUS_MATCH", "ALIAS_CANDIDATE_MATCH"}]
    assert fuzzy
    assert all(item["variety_id"] is None and item["review_status"] == "NEEDS_REVIEW" for item in fuzzy)
    assert bundle.summary["name_matching"]["exact_match_count"] == 264


def test_versions_keep_raw_and_normalized_values_and_zero_approved(bundle):
    assert len(bundle.characteristics) == 336
    assert len(bundle.cultivation_parameters) == 286
    details = [detail for item in bundle.characteristics for detail in item["value_details"].values()]
    assert all("raw_value" in detail and "normalized_value" in detail and "parse_status" in detail for detail in details)
    assert bundle.summary["approved_count"] == 0
    assert set(bundle.summary["review_status_counts"]) <= {"NORMALIZED", "NEEDS_REVIEW"}


def test_idempotent_database_counts_and_approved_zero(bundle, imported_db):
    with Session(imported_db) as db:
        assert db.scalar(select(func.count()).select_from(RiceVarietyRawRow)) == 689
        assert db.scalar(select(func.count()).select_from(RiceVariety)) == 351
        assert db.scalar(select(func.count()).select_from(RiceVarietyCharacteristicVersion)) == 336
        assert db.scalar(select(func.count()).select_from(RiceVarietyCultivationParameterVersion)) == 286
        assert db.scalar(select(func.count()).select_from(RiceVarietyImportBatch)) == 1
        approved = db.scalar(
            select(func.count()).select_from(RiceVarietyCultivationParameterVersion).where(
                RiceVarietyCultivationParameterVersion.review_status == "APPROVED"
            )
        )
        assert approved == 0


def test_query_api_permissions_filters_and_value_boundaries(imported_db):
    session = Session(imported_db)

    def override_db():
        yield session

    def current_user():
        return auth_context_service.CurrentUserContext(
            user_id="reviewer", org_id="org_demo", role="org_admin", source="dev_header"
        )

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[auth_context_service.get_current_user_context] = current_user
    try:
        client = TestClient(app)
        listed = client.get("/api/rice-varieties", params={"raw_name": "中科盐10号", "production_trial_year": 2021})
        assert listed.status_code == 200 and listed.json()["total"] >= 1
        variety_id = listed.json()["items"][0]["variety_id"]
        response = client.get(f"/api/rice-varieties/{variety_id}/cultivation-parameters")
        assert response.status_code == 200
        item = response.json()["items"][0]
        assert item["candidate_values"] and item["raw_values"]
        assert item["approved_values"] == {}
        assert "UNAPPROVED_VARIETY_PARAMETER" in item["warnings"]
        batch = client.get("/api/rice-variety-import-batches/jiangsu_rice_varieties_20260806_001")
        assert batch.status_code == 200
        assert all(not source["stored_reference"].startswith(("E:\\", "C:\\")) for source in batch.json()["source_files"])
        app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(
            user_id="other", org_id="org_other", role="org_admin", source="dev_header"
        )
        assert client.get(f"/api/rice-varieties/{variety_id}").status_code == 404
    finally:
        app.dependency_overrides.clear()
        session.close()


def test_agent_context_warnings_and_explicit_input_precedence(imported_db):
    with Session(imported_db) as db:
        variety_id = db.scalar(select(RiceVariety.variety_id).limit(1))
        context = rice_variety_service.build_variety_agent_context(
            variety_id=variety_id, org_id="org_demo", db=db
        )
    assert context["candidate_characteristics"] or context["candidate_cultivation_parameters"]
    assert context["warnings"] == [
        "UNAPPROVED_VARIETY_PARAMETER",
        "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION",
    ]
    explicit = {"SP": 80, "GR": 30, "ER": 40, "GW": 26}
    candidate = {"review_status": "NEEDS_REVIEW", "approved_values": {"SP": 1}}
    assert rice_variety_service.prepare_cultivation_variety_params(
        explicit_params=explicit, structured_candidate=candidate
    ) == explicit
    assert rice_variety_service.prepare_cultivation_variety_params(
        explicit_params=None, structured_candidate=candidate
    ) is None


def test_unapproved_parameters_cannot_reach_real_cultivation_call(monkeypatch):
    payload = {
        "location": "江苏南京",
        "plantingVariety": "候选品种",
        "targetYield": 650,
        "actualSowingDate": "2026-05-20",
        "varietyParameterReviewStatus": "NEEDS_REVIEW",
        "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25},
    }
    assert "unapproved structured variety parameters" in " ".join(CultivationAdapter().validate_request(payload))
    called = False

    def forbidden_call(_payload):
        nonlocal called
        called = True
        raise AssertionError("real cultivation client must not be called")

    monkeypatch.setattr("app.services.algorithm_service.algorithm_client.start_cultivation_plan", forbidden_call)
    response = start_cultivation_gateway("gate-test", AlgorithmGatewayRequest(**payload), org_id="org_demo")
    assert response.status == "input_incomplete"
    assert called is False
    assert "UNAPPROVED_VARIETY_PARAMETER" in response.warnings


def test_review_workbook_has_required_sheets_and_blank_decisions():
    workbook = load_workbook(REVIEW_WORKBOOK, read_only=True, data_only=False)
    required = {
        "批次摘要", "品种主实体候选", "名称观察", "别名候选", "审定记录", "特征版本",
        "栽培参数版本", "重复记录", "冲突记录", "异常值", "34占位候选", "年份缺失",
        "未匹配记录", "字段缺失率", "人工复核队列",
    }
    assert required <= set(workbook.sheetnames)
    for sheet in workbook.worksheets[1:]:
        headers = [cell.value for cell in sheet[4]]
        assert "review_decision" in headers
        decision_column = headers.index("review_decision") + 1
        decisions = sheet.iter_rows(
            min_row=5,
            min_col=decision_column,
            max_col=decision_column,
            values_only=True,
        )
        assert all(row[0] in (None, "") for row in decisions)
    workbook.close()


SCOPED_REVIEW_WORKBOOK = BATCH_ROOT / "reports" / "scoped_review" / "high_value_variety_review.xlsx"
FIXTURE_MARKERS = ["ENGINEERING_REVIEW_FIXTURE", "NOT_REAL_VARIETY_APPROVAL", "NOT_PRODUCTION_DATA"]


def _scoped_targets(db: Session):
    batch_id = db.scalar(select(RiceVarietyImportBatch.import_batch_id))
    shortlist = build_high_value_shortlist(db, org_id="org_demo", import_batch_id=batch_id)
    item = shortlist["group_a"][0]
    return (
        shortlist,
        db.get(RiceVariety, item["variety_id"]),
        db.get(RiceVarietyCharacteristicVersion, item["characteristic_version_ids"][0]),
        db.get(RiceVarietyCultivationParameterVersion, item["cultivation_parameter_version_ids"][0]),
    )


def _engineering_review(**changes):
    values = {
        "target_entity_type": "RICE_VARIETY", "target_entity_id": "fixture",
        "review_scope": "VARIETY_IDENTITY", "decision": "APPROVED", "evidence_status": "EXCEL_ONLY",
        "actor_type": "HUMAN", "is_engineering_fixture": True,
        "engineering_fixture_markers": FIXTURE_MARKERS,
    }
    values.update(changes)
    return RiceVarietyReviewDecisionCreate(**values)


def test_scoped_review_shortlist_is_deterministic_and_excludes_zhongkeyan10(imported_db):
    with Session(imported_db) as db:
        first, _, _, _ = _scoped_targets(db)
        second, _, _, _ = _scoped_targets(db)
        assert [x["variety_id"] for x in first["group_a"] + first["group_b"]] == [x["variety_id"] for x in second["group_a"] + second["group_b"]]
        assert len(first["group_a"]) == len(first["group_b"]) == 10
        assert len(first["excluded_high_risk"]) == 166
        assert [x["canonical_name"] for x in first["group_a"]] == [
            "缘两优968", "明两优896", "连糯105", "中科盐170", "天隆优585", "武运粳145（泰粳8145）",
            "泰香粳999", "镇籼优39087", "上农粳219（中垦稻219）", "常优粳1818（连优18-18）",
        ]
        assert [x["canonical_name"] for x in first["group_b"]] == [
            "华浙糯2号", "扬农粳3426", "武粳8367", "武香粳900", "武香粳9050", "洪农粳5号（洪农粳8218）",
            "越光518", "扬粳9124（扬粳M9124）", "金扬软玉", "中垦香6号",
        ]
        zky = [x for x in first["excluded_high_risk"] if x["canonical_name"] == "中科盐10号"]
        assert zky and zky[0]["conflict_count"] == 1 and "CONFLICTING_SOURCE_ROWS" in zky[0]["blocking_reasons"]
        batch1, created1 = persist_review_batch(db, shortlist=first, org_id="org_demo", created_by="ENGINEERING_REVIEW_FIXTURE")
        batch2, created2 = persist_review_batch(db, shortlist=second, org_id="org_demo", created_by="ENGINEERING_REVIEW_FIXTURE")
        assert created1 is True and created2 is False and batch1.review_batch_id == batch2.review_batch_id


def test_scoped_identity_and_descriptive_fixture_do_not_approve_numeric(imported_db):
    with Session(imported_db) as db:
        _, variety, characteristic, cultivation = _scoped_targets(db)
        rice_variety_review_service.create_review_decision(
            db, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(target_entity_id=variety.variety_id),
        )
        rice_variety_review_service.create_review_decision(
            db, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(target_entity_type="RICE_VARIETY_CHARACTERISTIC_VERSION", target_entity_id=characteristic.characteristic_version_id, review_scope="DESCRIPTIVE_CHARACTERISTICS"),
        )
        context = rice_variety_service.build_variety_agent_context(variety_id=variety.variety_id, org_id="org_demo", db=db)
        assert context["approved_identity"] is None
        assert context["approved_descriptive_data"] == []
        assert context["approved_numeric_parameters"] == [] and context["algorithm_default_parameters"] == []
        assert cultivation.review_status != "APPROVED" and characteristic.review_status != "APPROVED"
        assert "NOT_FOR_AUTOMATIC_NUMERIC_RECOMMENDATION" in context["review_warnings"]


def test_excel_only_and_conflict_block_scoped_numeric_approval(imported_db):
    with Session(imported_db) as db:
        _, variety, _, cultivation = _scoped_targets(db)
        with pytest.raises(Exception, match="Excel-only"):
            rice_variety_review_service.create_review_decision(
                db, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
                payload=_engineering_review(
                    target_entity_type="RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", target_entity_id=cultivation.parameter_version_id,
                    review_scope="CULTIVATION_ALGORITHM_DEFAULT",
                    review_metadata={"unit": "kg/亩", "rate_basis": "per_mu", "planting_mode": "machine_transplanting"},
                ),
            )
        zky = db.scalar(select(RiceVariety).where(RiceVariety.canonical_name == "中科盐10号"))
        zky_param = db.scalar(select(RiceVarietyCultivationParameterVersion).where(RiceVarietyCultivationParameterVersion.variety_id == zky.variety_id))
        with pytest.raises(Exception, match="block numeric approval"):
            rice_variety_review_service.create_review_decision(
                db, variety_id=zky.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
                payload=_engineering_review(
                    target_entity_type="RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", target_entity_id=zky_param.parameter_version_id,
                    review_scope="AGRONOMIC_NUMERIC_QUERY", review_metadata={"unit": "kg/亩"},
                ),
            )


def test_scoped_review_workbook_blank_dry_run_and_real_approved_zero(imported_db):
    workbook = load_workbook(SCOPED_REVIEW_WORKBOOK, read_only=True, data_only=False)
    assert set(workbook.sheetnames) == {
        "审核说明", "A组身份审核候选", "B组来源补充候选", "品种原始行", "审定编号", "特征字段对照",
        "栽培参数年度对照", "单位与解析结果", "数据质量问题", "冲突和异常", "证据缺口", "PDF来源待关联",
        "审核决策录入", "高风险排除清单",
    }
    sheet = workbook["审核决策录入"]
    headers = [cell.value for cell in sheet[4]]
    for name in ("identity_decision", "approval_metadata_decision", "descriptive_characteristics_decision", "numeric_query_decision", "algorithm_default_decision", "review_comment", "corrected_canonical_name", "corrected_value", "corrected_unit", "source_document_note", "expert_name_or_role"):
        col = headers.index(name) + 1
        assert all(sheet.cell(row, col).value in (None, "") for row in range(5, 25))
    assert not any(isinstance(cell.value, str) and any(e in cell.value for e in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A")) for ws in workbook.worksheets for row in ws.iter_rows() for cell in row)
    workbook.close()
    with Session(imported_db) as db:
        result = rice_variety_review_service.dry_run_review_workbook(db, workbook_path=SCOPED_REVIEW_WORKBOOK, org_id="org_demo")
        assert result["status"] == "NO_DECISIONS" and result["expected_writes"] == 0 and result["raw_rows_overwritten"] == 0
        assert rice_variety_review_service.review_statistics(db, org_id="org_demo")["algorithm_default_approved"] == 0
        assert list(db.scalars(select(RiceVarietyReviewDecision).where(RiceVarietyReviewDecision.is_engineering_fixture.is_(False)))) == []


def test_review_api_permissions_llm_bulk_and_append_only_versions(imported_db):
    session = Session(imported_db)
    shortlist, variety, _, _ = _scoped_targets(session)
    batch, _ = persist_review_batch(session, shortlist=shortlist, org_id="org_demo", created_by="ENGINEERING_REVIEW_FIXTURE")

    def override_db():
        yield session

    app.dependency_overrides[get_db] = override_db
    try:
        client = TestClient(app)
        assert client.get("/api/rice-variety-review-batches").status_code == 200
        assert client.get(f"/api/rice-variety-review-batches/{batch.review_batch_id}").status_code == 200
        assert client.get(f"/api/rice-varieties/{variety.variety_id}/review-status").status_code == 200
        assert client.get(f"/api/rice-varieties/{variety.variety_id}/evidence").status_code == 200
        body = _engineering_review(target_entity_id=variety.variety_id).model_dump(mode="json")
        app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(user_id="ordinary", org_id="org_demo", role="user")
        assert client.post(f"/api/rice-varieties/{variety.variety_id}/review-decisions", json=body).status_code == 403
        assert client.post(f"/api/rice-varieties/{variety.variety_id}/review-decisions", json=[body, body]).status_code == 422
        app.dependency_overrides[auth_context_service.get_current_user_context] = lambda: auth_context_service.CurrentUserContext(user_id="llm-reviewer", org_id="org_demo", role="org_admin")
        assert client.post(f"/api/rice-varieties/{variety.variety_id}/review-decisions", json=body).status_code == 403
        first = rice_variety_review_service.create_review_decision(
            session, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(target_entity_id=variety.variety_id, original_value={"canonical_name": variety.canonical_name}, revised_value={"canonical_name": "fixture-name"}),
        )
        second = rice_variety_review_service.create_review_decision(
            session, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(target_entity_id=variety.variety_id, decision="NEEDS_MORE_EVIDENCE"),
        )
        assert second["supersedes_review_decision_id"] == first["review_decision_id"]
        assert variety.canonical_name != "fixture-name"
    finally:
        app.dependency_overrides.clear()
        session.close()


def test_page_verified_engineering_fixture_gate_and_real_gateway_block(imported_db, monkeypatch):
    with Session(imported_db) as db:
        _, variety, _, cultivation = _scoped_targets(db)
        document = KnowledgeDocument(
            document_id="engineering_fixture_doc", org_id="org_demo", original_file_name="fixture.pdf", title="ENGINEERING_REVIEW_FIXTURE",
            document_type="TECHNICAL_GUIDE", crop="rice", knowledge_status="APPROVED", ingestion_status="READY",
            current_version_id="engineering_fixture_doc_v1", created_by="fixture_reviewer",
        )
        version = KnowledgeDocumentVersion(
            version_id="engineering_fixture_doc_v1", document_id=document.document_id, org_id="org_demo", version_number=1,
            file_sha256="a" * 64, file_size=100, mime_type="application/pdf", storage_name="fixture.pdf", page_count=1,
            parser_type="fixture", parser_version="fixture", chunker_version="fixture",
        )
        page = KnowledgePage(
            page_id="engineering_fixture_page", document_id=document.document_id, document_version_id=version.version_id,
            page_number=1, extracted_text="NOT_PRODUCTION_DATA", text_length=19, extraction_status="EXTRACTED",
            parser_version="fixture", page_hash="b" * 64,
        )
        chunk = KnowledgeChunk(
            chunk_id="engineering_fixture_chunk", document_id=document.document_id, document_version_id=version.version_id,
            page_start=1, page_end=1, chunk_index=0, chunk_text="NOT_PRODUCTION_DATA", chunk_hash="c" * 64,
            token_estimate=3, parser_version="fixture", chunker_version="fixture",
        )
        rule = AgronomicRule(rule_id="engineering_fixture_rule", org_id="org_demo", rule_type="fixture", crop="rice", current_version_id="engineering_fixture_rule_v1", created_by="fixture_reviewer")
        rule_version = AgronomicRuleVersion(
            rule_version_id="engineering_fixture_rule_v1", rule_id=rule.rule_id, org_id="org_demo", rule_version=1,
            rule_type="fixture", crop="rice", region=cultivation.region_raw, planting_mode="machine_transplanting",
            condition_expression="{}", recommendation_type="fixture", unit="kg/亩", rate_basis="per_mu",
            source_document_id=document.document_id, source_document_version_id=version.version_id, source_page_start=1, source_page_end=1,
            source_chunk_ids_json='["engineering_fixture_chunk"]', review_status="APPROVED", reviewed_by="fixture_reviewer",
        )
        db.add_all([document, version, page, chunk, rule, rule_version])
        db.commit()
        rice_variety_review_service.create_review_decision(
            db, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(
                target_entity_type="RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", target_entity_id=cultivation.parameter_version_id,
                review_scope="AGRONOMIC_NUMERIC_QUERY", review_metadata={"unit": "kg/亩"},
            ),
        )
        approved = rice_variety_review_service.create_review_decision(
            db, variety_id=variety.variety_id, org_id="org_demo", reviewer_id="fixture_reviewer", reviewer_role="org_admin",
            payload=_engineering_review(
                target_entity_type="RICE_VARIETY_CULTIVATION_PARAMETER_VERSION", target_entity_id=cultivation.parameter_version_id,
                review_scope="CULTIVATION_ALGORITHM_DEFAULT", evidence_status="PAGE_VERIFIED",
                source_document_id=document.document_id, source_document_version_id=version.version_id, source_page_start=1,
                source_page_end=1, source_chunk_ids=[chunk.chunk_id], file_sha256="a" * 64,
                review_metadata={"unit": "kg/亩", "rate_basis": "per_mu", "planting_mode": "machine_transplanting", "agronomic_rule_version_id": rule_version.rule_version_id},
            ),
        )
        assert approved["decision"] == "APPROVED"
        assert not rice_variety_review_service.validate_persisted_algorithm_default(db, org_id="org_demo", decision_id=approved["review_decision_id"])
        attestation = {
            "review_scope": "CULTIVATION_ALGORITHM_DEFAULT", "decision": "APPROVED", "evidence_status": "PAGE_VERIFIED",
            "review_decision_id": approved["review_decision_id"], "unresolved_conflict_count": 0,
            "production_trial_year": cultivation.production_trial_year, "region": cultivation.region_raw,
            "unit": "kg/亩", "rate_basis": "per_mu", "planting_mode": "machine_transplanting",
        }
        fixture_variety_name = variety.canonical_name
    called = False
    def forbidden(_):
        nonlocal called
        called = True
        raise AssertionError("engineering fixture must never reach the real algorithm")
    monkeypatch.setattr("app.services.algorithm_service.algorithm_client.start_cultivation_plan", forbidden)
    monkeypatch.setattr("app.db.session.get_session_factory", lambda: (lambda: Session(imported_db)))
    response = start_cultivation_gateway("fixture-gate", AlgorithmGatewayRequest(**{
        "location": "江苏", "plantingVariety": fixture_variety_name, "targetYield": 650,
        "actualSowingDate": "2026-05-20", "varietyParameterReviewStatus": "APPROVED",
        "varietyParams": {"SP": 75, "GR": 35, "ER": 40, "GW": 25, "review_attestation": attestation},
    }), org_id="org_demo")
    assert response.status == "input_incomplete" and "VARIETY_REVIEW_ATTESTATION_INVALID" in response.risk_tags
    assert called is False


def test_migration_is_repeatable_and_has_explicit_downgrade(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'migration.sqlite3').as_posix()}", future=True)
    monkeypatch.setattr(migrate_rice_variety_structured_data, "get_engine", lambda: engine)
    migrate_rice_variety_structured_data.upgrade()
    migrate_rice_variety_structured_data.upgrade()
    assert all(name in Base.metadata.tables for name in migrate_rice_variety_structured_data.TABLE_NAMES)
    with pytest.raises(SystemExit):
        migrate_rice_variety_structured_data.downgrade(confirmed=False)
    migrate_rice_variety_structured_data.downgrade(confirmed=True)
    engine.dispose()


def test_scoped_review_migration_is_repeatable_sqlite_and_has_downgrade(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{(tmp_path / 'scoped_review_migration.sqlite3').as_posix()}", future=True)
    monkeypatch.setattr(migrate_rice_variety_scoped_review, "get_engine", lambda: engine)
    migrate_rice_variety_scoped_review.upgrade()
    migrate_rice_variety_scoped_review.upgrade()
    assert all(name in Base.metadata.tables for name in migrate_rice_variety_scoped_review.TABLE_NAMES)
    with pytest.raises(SystemExit):
        migrate_rice_variety_scoped_review.downgrade(confirmed=False)
    migrate_rice_variety_scoped_review.downgrade(confirmed=True)
    engine.dispose()
