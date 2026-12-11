from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import fitz
import pytest

from scripts import run_page_aware_rag_50_pdf_pilot as pilot


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_pdf(path: Path, pages: list[list[str]]) -> None:
    document = fitz.open()
    try:
        for lines in pages:
            page = document.new_page()
            y = 72
            for line in lines:
                page.insert_text((72, y), line)
                y += 24
        document.save(path)
    finally:
        document.close()


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, object]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_legacy_40_stability_compares_real_ordered_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.services import search_service

    rows = [
        {
            "case_id": f"case-{index:02d}",
            "query": f"query-{index:02d}",
            "hits": [{"knowledge_id": f"kid-case-{index:02d}", "score": 0.5}],
        }
        for index in range(40)
    ]
    pre = tmp_path / "legacy-pre.json"
    pre.write_text(
        json.dumps({"case_count": 40, "rows": rows}, ensure_ascii=False),
        encoding="utf-8",
    )

    def fake_search(*, request_id: str, query: str, top_k: int):
        del query, top_k
        case_id = request_id.removeprefix("legacy40-post-")
        return SimpleNamespace(results=[SimpleNamespace(knowledge_id=f"kid-{case_id}", score=0.5)])

    monkeypatch.setattr(search_service, "search", fake_search)
    result = pilot._run_legacy_40_stability(pre, output_dir=tmp_path)

    assert result["status"] == "PASS"
    assert result["ordered_id_mismatch_count"] == 0
    assert result["score_mismatch_count"] == 0
    assert (tmp_path / "legacy_40_post.json").is_file()
    assert (tmp_path / "LEGACY_40_STABILITY_COMPARISON.json").is_file()


def test_query_anchors_preserve_english_word_boundaries() -> None:
    anchors = [value for value, _start, _end in pilot._anchor_candidates("rice growth model")]

    assert {"rice", "growth", "model"} <= set(anchors)
    assert all("ricegrow" not in anchor.casefold() for anchor in anchors)


def _candidate(
    *,
    path: Path,
    relative: str,
    topic: str,
    page_count: int,
    legacy_source: str,
    legacy_title: str,
) -> pilot.PilotCandidate:
    return pilot.PilotCandidate(
        original_filename=path.name,
        relative_source_path=relative,
        sha256=_sha(path),
        page_count=page_count,
        file_size=path.stat().st_size,
        topic_group=topic,
        page_band=pilot._page_band(page_count),
        title=f"Pilot {path.stem}",
        authors=None,
        publication_year=2026,
        publisher_or_organization=None,
        standard_number=None,
        document_type="GUIDE",
        region=None,
        text_layer_status="NATIVE_TEXT_AVAILABLE",
        duplicate_status="UNIQUE_SHA256",
        legacy_source_files=(legacy_source,),
        legacy_source_title=legacy_title,
    )


def _selected(index: int, candidate: pilot.PilotCandidate, corpus_root: Path) -> pilot.SelectedPilotPdf:
    verification = pilot.verify_candidate_file(candidate, corpus_root)
    assert verification.valid, verification
    return pilot.SelectedPilotPdf(
        pilot_index=index,
        candidate=candidate,
        verification=verification,
        selection_rank=index,
        selection_key_sha256=pilot._selection_key(candidate, pilot.SELECTION_SEED),
    )


def test_load_pool_joins_technical_truth_and_real_legacy_title(tmp_path: Path) -> None:
    audit_root = tmp_path / "audit"
    corpus_root = tmp_path / "corpus"
    audit_root.mkdir()
    corpus_root.mkdir()
    first = corpus_root / "topic" / "first.pdf"
    duplicate = corpus_root / "topic" / "duplicate.pdf"
    second = corpus_root / "topic" / "second.pdf"
    first.parent.mkdir()
    _write_pdf(first, [["FIRST UNIQUE ALPHA TOKEN", "FIRST SECONDARY BETA TOKEN"]])
    duplicate.write_bytes(first.read_bytes())
    _write_pdf(second, [["SECOND UNIQUE GAMMA TOKEN", "SECOND SECONDARY DELTA TOKEN"]])

    technical_fields = sorted(pilot.REQUIRED_TECHNICAL_COLUMNS | {"title", "document_type"})
    technical_rows = []
    for path, relative, topic, title in (
        (first, "topic/first.pdf", pilot.TOPIC_BASIC, "Physical First"),
        (duplicate, "topic/duplicate.pdf", pilot.TOPIC_BASIC, "Physical Duplicate"),
        (second, "topic/second.pdf", pilot.TOPIC_SMART, "Physical Second"),
    ):
        technical_rows.append(
            {
                "file_name": path.name,
                "relative_path": relative,
                "topic": topic,
                "file_size": path.stat().st_size,
                "sha256": _sha(path),
                "page_count": 1,
                "readable": True,
                "native_text_available": True,
                "ocr_required": False,
                "text_layer_status": "NATIVE_TEXT_AVAILABLE",
                "title": title,
                "document_type": "GUIDE",
            }
        )
    _write_csv(audit_root / "pdf_technical_status.csv", technical_fields, technical_rows)

    trace_fields = sorted(pilot.REQUIRED_TRACE_COLUMNS)
    trace_rows = [
        {
            "source_file": "legacy/first.md",
            "source_mapping_status": pilot.TRACEABILITY_STATUS,
            "matched_pdf_relative_path": "topic/first.pdf",
            "matched_pdf_sha256": _sha(first),
        },
        {
            "source_file": "legacy/duplicate.md",
            "source_mapping_status": pilot.TRACEABILITY_STATUS,
            "matched_pdf_relative_path": "topic/duplicate.pdf",
            "matched_pdf_sha256": _sha(duplicate),
        },
        {
            "source_file": "legacy/second.md",
            "source_mapping_status": pilot.TRACEABILITY_STATUS,
            "matched_pdf_relative_path": "topic/second.pdf",
            "matched_pdf_sha256": _sha(second),
        },
    ]
    _write_csv(audit_root / "source_traceability.csv", trace_fields, trace_rows)
    _write_csv(
        audit_root / "legacy_entry_audit.csv",
        ["source_file", "source_title"],
        [
            {"source_file": "legacy/first.md", "source_title": "Audited First Title"},
            {"source_file": "legacy/first.md", "source_title": "Audited First Title"},
            {"source_file": "legacy/duplicate.md", "source_title": "Audited Duplicate Title"},
            {"source_file": "legacy/second.md", "source_title": "Audited Second Title"},
        ],
    )

    pool = pilot.load_eligible_pool(audit_root)

    assert pool.physical_eligible_count == 3
    assert pool.unique_eligible_count == 2
    assert len({item.sha256 for item in pool.candidates}) == 2
    first_candidate = next(item for item in pool.candidates if item.sha256 == _sha(first))
    assert first_candidate.relative_source_path == "topic/duplicate.pdf"
    assert first_candidate.legacy_source_title == "Audited Duplicate Title"
    assert set(first_candidate.legacy_source_files) == {"legacy/first.md", "legacy/duplicate.md"}
    manifest = pilot.manifest_rows(
        [
            pilot.SelectedPilotPdf(
                1,
                first_candidate,
                pilot.FileVerification(
                    True,
                    "PASS",
                    pre_sha256=first_candidate.sha256,
                    actual_page_count=1,
                    actual_file_size=first_candidate.file_size,
                    native_text_pages=1,
                    native_text_status="NATIVE_TEXT_VERIFIED",
                ),
                1,
                pilot._selection_key(first_candidate, pilot.SELECTION_SEED),
            )
        ]
    )[0]
    assert manifest["source_id"] is None
    assert manifest["legacy_source_title"] == "Audited Duplicate Title"
    assert not any(str(tmp_path) in str(value) for value in manifest.values())

    trace_rows[0]["matched_pdf_sha256"] = "f" * 64
    _write_csv(audit_root / "source_traceability.csv", trace_fields, trace_rows)
    with pytest.raises(pilot.PilotError, match="trace_and_technical_pdf_sha256_mismatch"):
        pilot.load_eligible_pool(audit_root)


def test_deterministic_selection_replaces_failed_candidate_in_same_stratum(tmp_path: Path) -> None:
    corpus_root = tmp_path / "corpus"
    corpus_root.mkdir()
    candidates: list[pilot.PilotCandidate] = []
    for number in range(4):
        path = corpus_root / f"candidate-{number}.pdf"
        _write_pdf(path, [[f"CANDIDATE {number} ALPHAANCHOR", f"SECONDARY {number} BETAANCHOR"]])
        candidates.append(
            _candidate(
                path=path,
                relative=path.name,
                topic=pilot.TOPIC_BASIC,
                page_count=1,
                legacy_source=f"legacy/candidate-{number}.md",
                legacy_title=f"Candidate {number}",
            )
        )
    ordered = sorted(candidates, key=lambda item: pilot._selection_key(item, pilot.SELECTION_SEED))
    rejected_sha = ordered[0].sha256

    def verifier(candidate: pilot.PilotCandidate, root: Path) -> pilot.FileVerification:
        if candidate.sha256 == rejected_sha:
            return pilot.FileVerification(False, "SYNTHETIC_PREFLIGHT_FAILURE")
        return pilot.verify_candidate_file(candidate, root)

    quotas = {pilot.TOPIC_BASIC: {"SHORT": 2, "MEDIUM": 0, "LONG": 0}}
    first, exclusions = pilot.deterministic_select(
        candidates,
        corpus_root=corpus_root,
        quotas=quotas,
        verifier=verifier,
    )
    second, _ = pilot.deterministic_select(
        candidates,
        corpus_root=corpus_root,
        quotas=quotas,
        verifier=verifier,
    )

    assert [item.candidate.sha256 for item in first] == [item.candidate.sha256 for item in second]
    assert rejected_sha not in {item.candidate.sha256 for item in first}
    assert len(first) == 2
    assert exclusions[0]["reason"] == "SYNTHETIC_PREFLIGHT_FAILURE"
    assert all(item.candidate.topic_group == pilot.TOPIC_BASIC for item in first)
    assert all(item.candidate.page_band == "SHORT" for item in first)


def test_runtime_output_guard_and_current_hybrid_merge() -> None:
    with pytest.raises(pilot.PilotError, match="output_dir_must_be_below_dot_runtime"):
        pilot.ensure_runtime_output(Path("not-runtime-output"))
    with pytest.raises(pilot.PilotError, match="absolute_path_in_report"):
        pilot._assert_report_safe("/private/runtime/path")
    with pytest.raises(pilot.PilotError, match="private_absolute_path_in_report"):
        pilot._assert_report_safe("embedded path C:\\private\\runtime")
    with pytest.raises(pilot.PilotError, match="private_absolute_path_in_report"):
        pilot._assert_report_safe("\\private\\drive-relative")
    with pytest.raises(pilot.PilotError, match="private_absolute_path_in_report"):
        pilot._assert_report_safe("C:drive-relative")
    with pytest.raises(pilot.PilotError, match="private_absolute_path_in_report"):
        pilot._assert_report_safe("\\\\private-server\\share")
    pilot._assert_report_safe('{"source_reference": "专题一\\\\relative.md"}')
    marked_excerpt = pilot._report_pdf_text_excerpt("/ denotes a ratio in extracted PDF text")
    assert marked_excerpt.startswith("[PDF_TEXT]/")
    pilot._assert_report_safe(marked_excerpt)

    merged = pilot.merge_hybrid_hits(
        [
            {"knowledge_id": "legacy-1", "score": 0.99},
            {"knowledge_id": "legacy-2", "score": 0.98},
            {"knowledge_id": "duplicate", "score": 0.97},
        ],
        [
            {
                "knowledge_id": "page-1",
                "chunk_id": "page-1",
                "score": 0.01,
                "page_start": 1,
                "page_end": 1,
            },
            {
                "knowledge_id": "duplicate",
                "chunk_id": "duplicate",
                "score": 0.005,
                "page_start": 2,
                "page_end": 2,
            },
        ],
        top_k=5,
    )
    assert [row["knowledge_id"] for row in merged] == [
        "page-1",
        "legacy-1",
        "duplicate",
        "legacy-2",
    ]
    assert merged[2]["retrieval_origin"] == "PAGE_AWARE"
    assert merged[2]["page_start"] == 2
    assert {row["retrieval_origin"] for row in merged} == {"PAGE_AWARE", "LEGACY"}


def test_queryset_and_citation_sampling_ignore_random_database_ids(tmp_path: Path) -> None:
    pdf_path = tmp_path / "stable.pdf"
    _write_pdf(pdf_path, [["stable deterministic pilot fixture"]])
    candidate = _candidate(
        path=pdf_path,
        relative=pdf_path.name,
        topic=pilot.TOPIC_BASIC,
        page_count=1,
        legacy_source="legacy/stable.md",
        legacy_title="Stable",
    )
    selected = [
        pilot.SelectedPilotPdf(
            pilot_index=1,
            candidate=candidate,
            verification=pilot.FileVerification(True, "PASS", pre_sha256=candidate.sha256),
            selection_rank=1,
            selection_key_sha256=pilot._selection_key(candidate, pilot.SELECTION_SEED),
        )
    ]

    def chunks(run: str) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(
                chunk_id=f"{run}-chunk-{index}",
                chunk_hash=f"{run}-random-hash-{index}",
                chunk_index=index,
                page_start=index,
                page_end=index,
                chunk_text=(
                    f"DOCUMENT SECTION {index} ALPHAANCHOR{index} DISTINCTTOKEN{index} "
                    f"NONCONTIGUOUS SECONDARYTOKEN{index} WATERMANAGEMENT{index}"
                ),
            )
            for index in range(1, 6)
        ]

    first_chunks = chunks("first")
    second_chunks = chunks("second")
    first_queries = pilot._build_queryset(
        selected,
        {candidate.sha256: first_chunks},
        {candidate.sha256: "first-random-document-id"},
    )
    second_queries = pilot._build_queryset(
        selected,
        {candidate.sha256: second_chunks},
        {candidate.sha256: "second-random-document-id"},
    )
    stable_fields = (
        "query",
        "anchors",
        "gold_document_sha",
        "gold_page",
        "gold_evidence",
        "topic_group",
        "generation_method",
        "legacy_source_available",
    )
    assert [{key: row[key] for key in stable_fields} for row in first_queries] == [
        {key: row[key] for key in stable_fields} for row in second_queries
    ]

    first_sample = pilot._citation_sample({candidate.sha256: first_chunks}, 3)
    second_sample = pilot._citation_sample({candidate.sha256: second_chunks}, 3)
    assert [(sha, chunk.chunk_index) for sha, chunk in first_sample] == [
        (sha, chunk.chunk_index) for sha, chunk in second_sample
    ]


def test_disposable_phase_a_ingestion_reports_idempotency_and_cleanup(tmp_path: Path) -> None:
    corpus_root = tmp_path / "corpus"
    output_dir = tmp_path / ".runtime" / "pilot"
    corpus_root.mkdir()
    output_dir.mkdir(parents=True)

    candidates: list[pilot.PilotCandidate] = []
    for number in (1, 2):
        path = corpus_root / f"real-{number}.pdf"
        _write_pdf(
            path,
            [
                [
                    f"DOCUMENT{number} FIRSTPAGE ALPHAANCHOR{number} DISTINCTONE{number}",
                    f"NONCONTIGUOUS SECONDARYTOKEN{number} WATERMANAGEMENT{number}",
                ],
                [
                    f"DOCUMENT{number} SECONDPAGE GAMMAANCHOR{number} DISTINCTTWO{number}",
                    f"FARTHER TOKEN DELTAANCHOR{number} CULTIVATIONNOTE{number}",
                ],
            ],
        )
        candidates.append(
            _candidate(
                path=path,
                relative=path.name,
                topic=pilot.TOPIC_BASIC if number == 1 else pilot.TOPIC_SMART,
                page_count=2,
                legacy_source=f"legacy/source-{number}.md",
                legacy_title=f"Audited Source {number}",
            )
        )
    selected = [_selected(index, candidate, corpus_root) for index, candidate in enumerate(candidates, 1)]
    source_index = {
        pilot._normalized_legacy_source(candidate.legacy_source_files[0]): candidate.sha256
        for candidate in candidates
    }
    callback_contexts: list[dict[str, object]] = []

    def legacy_callback(**context):
        callback_contexts.append(context)
        gold_sha = context["query_case"]["gold_document_sha"]
        source_file = next(source for source, sha in context["legacy_source_index"].items() if sha == gold_sha)
        return [
            {
                "knowledge_id": f"legacy-{gold_sha[:12]}",
                "source_file": source_file,
                "score": 0.55,
            }
        ]

    before_hashes = {candidate.relative_source_path: candidate.sha256 for candidate in candidates}
    result = pilot.run_phase_a(
        selected=selected,
        corpus_root=corpus_root,
        output_dir=output_dir,
        legacy_source_to_sha=source_index,
        citation_minimum=4,
        legacy_callback=legacy_callback,
    )
    summary = pilot.write_phase_reports(output_dir, selected, result)

    assert result.cleanup_verified is True
    assert result.source_immutability == {"checked": 2, "unchanged": 2, "status": "PASS"}
    assert result.failures["FAILED_INGESTIONS"] == []
    assert result.idempotency["status"] == "PASS", (result.idempotency, dict(result.failures))
    assert result.idempotency["same_sha_reused"] == 2
    assert result.provenance["coverage"] == 1.0
    assert result.chunk_metrics["chunks_per_pdf"]["pdf_count"] == 2
    assert set(result.chunk_metrics["chunks_per_pdf"]["by_sha256"]) == {
        candidate.sha256 for candidate in candidates
    }
    assert result.page_integrity["empty_page_classification_basis"].startswith(
        "PARSER_EMPTY_WITHOUT_PARSE_EXCEPTION"
    )
    assert result.citation_metrics["sample_size"] >= 4
    assert result.citation_metrics["page_evidence_text_verification_rate"] == 1.0
    assert len(result.queryset) == 2
    assert all(len(anchor) <= 8 for query in result.queryset for anchor in query["anchors"])
    assert all(
        pilot._normalize_evidence_text(query["query"]) not in pilot._normalize_evidence_text(query["gold_evidence"])
        and pilot._normalize_evidence_text(query["gold_evidence"])
        not in pilot._normalize_evidence_text(query["query"])
        for query in result.queryset
    )
    assert result.ingestion_metrics["knowledge_table_counts_after_ingestion_before_idempotency_rerun"] == {
        "documents": 2,
        "versions": 2,
        "pages": 4,
        "chunks": 4,
        "tasks": 2,
    }
    assert len(result.record_identity["page_ids"]) == 4
    assert len(result.record_identity["chunk_ids"]) == 4
    assert callback_contexts
    assert {"db", "org_id", "selected_records", "query_case", "trace_rows", "legacy_source_index"} <= set(
        callback_contexts[0]
    )
    assert result.hybrid["execution_status"] == "EXECUTED"
    assert result.hybrid["status"] == "PARTIAL"
    assert result.legacy["pilot_query_metrics"]["page_hit_at_5"] == "N/A"
    assert summary["page_aware_rag_50_pdf_pilot_status"] == "PARTIAL"
    assert summary["hard_gates"]["legacy_40_stability_pass"] is False
    assert summary["hard_gates"]["real_hybrid_executed"] is True
    assert all((corpus_root / relative).is_file() for relative in before_hashes)
    assert all(_sha(corpus_root / relative) == sha for relative, sha in before_hashes.items())
    selection_stage_reports = {
        pilot.REPORT_FILENAMES["manifest_csv"],
        pilot.REPORT_FILENAMES["manifest_json"],
    }
    phase_a_reports = set(pilot.REPORT_FILENAMES.values()) - selection_stage_reports
    assert phase_a_reports <= {path.name for path in output_dir.iterdir()}

    serialized = "\n".join(path.read_text(encoding="utf-8-sig") for path in output_dir.iterdir() if path.is_file())
    assert str(tmp_path) not in serialized
    summary_payload = json.loads((output_dir / pilot.REPORT_FILENAMES["summary_json"]).read_text(encoding="utf-8"))
    assert summary_payload["production_postgres_writes"] == 0
    assert summary_payload["milvus_writes"] == 0
    assert summary_payload["live_llm_used"] is False
