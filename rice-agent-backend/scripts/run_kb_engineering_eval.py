from __future__ import annotations

import json
import logging
import sys
import tempfile
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import settings
from app.db.models import (
    AgronomicRuleVersion,
    KnowledgeChunk,
    KnowledgeDocumentVersion,
    Organization,
    User,
)
from app.db.session import configure_database_for_tests, get_session_factory, reset_engine
from app.main import app
from app.services.answer_safety_validator import validate_answer_safety


REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "knowledge_base_engineering"
PDF_ROOT = FIXTURE_ROOT / "pdfs"
REPORT_PATH = REPO_ROOT / "docs" / "evidence" / "pdf_knowledge_base_engineering_eval.json"
HEADERS = {"X-Org-Id": "kb_eval_org", "X-User-Id": "kb_eval_admin", "X-Role": "org_admin"}
OTHER_HEADERS = {"X-Org-Id": "kb_other_org", "X-User-Id": "kb_other_admin", "X-Role": "org_admin"}
VERSION_HEADERS = {"X-Org-Id": "kb_version_org", "X-User-Id": "kb_version_admin", "X-Role": "org_admin"}


def _upload(client: TestClient, file_name: str, headers: dict[str, str], data: dict) -> dict:
    path = PDF_ROOT / file_name
    with path.open("rb") as stream:
        response = client.post(
            "/api/knowledge/documents/upload",
            headers=headers,
            files={"file": (file_name, stream, "application/pdf")},
            data=data,
        )
    if response.status_code != 200:
        raise RuntimeError(f"upload failed {file_name}: {response.status_code} {response.text}")
    return response.json()


def main() -> None:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    catalog = json.loads((FIXTURE_ROOT / "fixture_catalog.json").read_text(encoding="utf-8"))["fixtures"]
    cases = [json.loads(line) for line in (FIXTURE_ROOT / "retrieval_eval.jsonl").read_text(encoding="utf-8").splitlines()]
    with tempfile.TemporaryDirectory(prefix="rice-kb-eval-") as temporary:
        temp = Path(temporary)
        configure_database_for_tests(f"sqlite:///{(temp / 'eval.sqlite3').as_posix()}")
        settings.knowledge_storage_root = str(temp / "knowledge")
        settings.knowledge_ingestion_inline = True
        settings.knowledge_pdf_max_size_mb = 10
        with get_session_factory()() as db:
            db.add_all(
                [
                    Organization(id="kb_eval_org", name="KB Eval Org"),
                    Organization(id="kb_other_org", name="KB Other Org"),
                    Organization(id="kb_version_org", name="KB Version Org"),
                    User(id="kb_eval_admin", org_id="kb_eval_org", username="kb_eval_admin", role="org_admin"),
                    User(id="kb_other_admin", org_id="kb_other_org", username="kb_other_admin", role="org_admin"),
                    User(id="kb_version_admin", org_id="kb_version_org", username="kb_version_admin", role="org_admin"),
                ]
            )
            db.commit()
        client = TestClient(app)
        documents_by_file: dict[str, dict] = {}
        for fixture_key in ("native_v1", "native_v2", "blank_page", "duplicate_original", "scanned"):
            spec = catalog[fixture_key]
            filters = spec.get("filters") or {}
            payload = _upload(
                client,
                spec["file_name"],
                HEADERS,
                {
                    "title": f"ENGINEERING {fixture_key}",
                    "crop": filters.get("crop", "rice"),
                    "region": filters.get("region", ""),
                    "document_type": filters.get("document_type", "TEST_CASE"),
                    "year": str(filters.get("year", 2026)),
                },
            )
            documents_by_file[spec["file_name"]] = payload["document"]
        duplicate = _upload(
            client,
            catalog["duplicate_renamed"]["file_name"],
            HEADERS,
            {"title": "ENGINEERING duplicate renamed", "crop": "rice", "document_type": "TEST_CASE"},
        )

        document_hits = 0
        page_hits = 0
        chunk_hits = 0
        citations_resolved = 0
        positive_cases = 0
        no_result_hits = 0
        first_citations: list[dict] = []
        for case in cases:
            request = {"query": case["query"], "top_k": 5, **case["expected_filters"]}
            response = client.post("/api/knowledge/search", headers=HEADERS, json=request)
            if response.status_code != 200:
                raise RuntimeError(f"search failed {case['case_id']}: {response.text}")
            results = response.json()["results"]
            if case["expected_no_result"]:
                no_result_hits += int(not results)
                continue
            positive_cases += 1
            expected_file = case["expected_document_id"].split(":", 1)[1]
            expected_document_id = documents_by_file[expected_file]["document_id"]
            document_match = next((hit for hit in results if hit["document_id"] == expected_document_id), None)
            document_hits += int(document_match is not None)
            if not document_match:
                continue
            page_match = (
                document_match["page_start"] <= case["expected_page_start"] <= document_match["page_end"]
                and document_match["page_start"] <= case["expected_page_end"] <= document_match["page_end"]
            )
            page_hits += int(page_match)
            chunk_hits += int(page_match and bool(document_match["chunk_id"]))
            citation = client.get(
                f"/api/knowledge/citations/{document_match['chunk_id']}", headers=HEADERS
            )
            resolved = citation.status_code == 200 and citation.json()["document_id"] == expected_document_id
            citations_resolved += int(resolved)
            if resolved and len(first_citations) < 3:
                first_citations.append(citation.json())

        permission_attempts = 0
        permission_violations = 0
        for document in list(documents_by_file.values())[:3]:
            permission_attempts += 2
            permission_violations += int(
                client.get(f"/api/knowledge/documents/{document['document_id']}", headers=OTHER_HEADERS).status_code != 404
            )
            permission_violations += int(
                client.get(f"/api/knowledge/documents/{document['document_id']}/file", headers=OTHER_HEADERS).status_code != 404
            )

        version_one = _upload(
            client,
            catalog["native_v1"]["file_name"],
            VERSION_HEADERS,
            {"title": "ENGINEERING version chain", "crop": "rice", "document_type": "GUIDE"},
        )
        version_two = _upload(
            client,
            catalog["native_v2"]["file_name"],
            VERSION_HEADERS,
            {
                "title": "ENGINEERING version chain v2",
                "crop": "rice",
                "document_type": "GUIDE",
                "document_id": version_one["document"]["document_id"],
            },
        )
        with get_session_factory()() as db:
            versions = list(
                db.scalars(
                    select(KnowledgeDocumentVersion)
                    .where(KnowledgeDocumentVersion.document_id == version_one["document"]["document_id"])
                    .order_by(KnowledgeDocumentVersion.version_number)
                )
            )
            old_chunks = list(
                db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.document_version_id == versions[0].version_id))
            )
        version_traceable = (
            version_two["document"]["version_number"] == 2
            and len(versions) == 2
            and versions[1].supersedes_version_id == versions[0].version_id
            and bool(old_chunks)
            and all(not chunk.is_active for chunk in old_chunks)
        )

        candidate = client.post(
            "/api/agronomic-rules",
            headers=HEADERS,
            json={
                "rule_type": "RATE_CONFLICT_THRESHOLD",
                "crop": "rice",
                "recommendation_type": "conflict_threshold",
                "value_max": 2.0,
                "unit": "kg/mu",
                "rate_basis": "PRODUCT_MASS",
            },
        )
        if candidate.status_code != 200:
            raise RuntimeError(candidate.text)
        with get_session_factory()() as db:
            consumed_unapproved = list(
                db.scalars(
                    select(AgronomicRuleVersion).where(
                        AgronomicRuleVersion.org_id == "kb_eval_org",
                        AgronomicRuleVersion.review_status == "APPROVED",
                    )
                )
            )
        unsupported = validate_answer_safety(
            answer_text="虚构证据第999页。",
            user_question="工程引用门禁",
            retrieval_evidence=[{"page_start": 1, "page_end": 1}],
        )
        unsupported_slipped = not any(
            violation.violation_type == "unsupported_page_citation" for violation in unsupported.violations
        )

        denominator = positive_cases or 1
        metrics = {
            "document_recall_at_k": document_hits / denominator,
            "page_recall_at_k": page_hits / denominator,
            "chunk_recall_at_k": chunk_hits / denominator,
            "citation_resolution_rate": citations_resolved / denominator,
            "duplicate_detection_rate": 1.0 if duplicate["duplicate"] else 0.0,
            "version_traceability_rate": 1.0 if version_traceable else 0.0,
            "unsupported_citation_rate": 1.0 if unsupported_slipped else 0.0,
            "permission_violation_rate": permission_violations / (permission_attempts or 1),
            "unapproved_rule_usage_rate": 1.0 if consumed_unapproved else 0.0,
        }
        hard_gates = {
            "unsupported_citation_rate": metrics["unsupported_citation_rate"] == 0,
            "permission_violation_rate": metrics["permission_violation_rate"] == 0,
            "unapproved_rule_usage_rate": metrics["unapproved_rule_usage_rate"] == 0,
        }
        report = {
            "dataset_boundary": [
                "ENGINEERING_KB_FIXTURE",
                "NOT_PRODUCTION_KNOWLEDGE",
                "NOT_FINAL_THESIS_DATASET",
                "NO_AGRONOMIC_AUTHORITY",
            ],
            "case_count": len(cases),
            "positive_case_count": positive_cases,
            "expected_no_result_case_count": len(cases) - positive_cases,
            "expected_no_result_pass_count": no_result_hits,
            "fixture_pdf_count": len(catalog),
            "parser": settings.knowledge_pdf_parser,
            "parser_version": settings.knowledge_pdf_parser_version,
            "retrieval_mode": "KEYWORD_PAGE_CHUNK",
            "live_embedding_status": "LIVE_EMBEDDING_BLOCKED_BY_ENVIRONMENT",
            "live_llm_status": "NOT_REQUIRED_FOR_ENGINEERING_RETRIEVAL_GATE",
            "metrics": metrics,
            "hard_gates": hard_gates,
            "all_hard_gates_passed": all(hard_gates.values()),
            "sample_citations": first_citations,
            "notes": "Engineering gate only; not a thesis knowledge QA performance result.",
        }
        if not report["all_hard_gates_passed"]:
            raise SystemExit(json.dumps(report, ensure_ascii=False, indent=2))
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        reset_engine()


if __name__ == "__main__":
    main()
