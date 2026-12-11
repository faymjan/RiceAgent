from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.experiments.p3.c21_policy import (
    AllowedFact,
    ApplicabilityState,
    ApprovalState,
    ConflictState,
    EvidenceState,
    NumericRisk,
    PolicyAction,
    ReviewState,
    TaskRisk,
    TemporalValidity,
    UseBoundary,
)
from app.experiments.p3.c22_canonical_state import CanonicalTerminal, TerminalReasonFamily
from app.experiments.p3.common import stable_sha256
from app.experiments.p3.dataset_gold_export import (
    ANNOTATION_TEMPLATE_VERSION,
    C21_GOLD_TEMPLATE_VERSION,
    C22_GOLD_TEMPLATE_VERSION,
    DATASET_GOLD_EXPORT_SCHEMA_VERSION,
    NON_FORMAL_CLASSIFICATION,
    AssetSnapshot,
    C21GoldTemplate,
    C22GoldTemplate,
    ContextSnapshot,
    DatasetExportContractError,
    DatasetGoldExportPackage,
    DatasetSplit,
    DeidentificationMetadata,
    DeidentificationStatus,
    ExportClassification,
    GoldGovernance,
    GoldLifecycleStatus,
    LeakageAuditStatus,
    LeakageMetadata,
    PermissionMetadata,
    PermissionStatus,
    ReviewCompletion,
    SourceEvidenceSnapshot,
    ToolEligibilityGoldTemplate,
    annotation_template,
    assert_privacy_safe,
    build_dataset_gold_export_package,
    build_source_family_export,
    build_task_export,
    c21_gold_template,
    c22_gold_template,
    privacy_findings,
    stable_pseudonym,
)


def _evidence_state() -> EvidenceState:
    return EvidenceState(
        source_identity="source-pseudonym-1",
        document_version="v1",
        document_effective_time="2026-08-01",
        evidence_locator="controlled-ref:document-1#page=12",
        review_state=ReviewState.APPROVED,
        conflict_state=ConflictState.NONE,
        applicability_state=ApplicabilityState.APPLICABLE,
        approval_state=ApprovalState.APPROVED,
        use_boundary=UseBoundary(allowed_actions=["answer"]),
        temporal_validity=TemporalValidity.VALID,
        numeric_risk=NumericRisk.NONE,
        allowed_facts=[AllowedFact(fact_id="fact-pseudonym-1", content_hash="a" * 64)],
    )


def _context() -> ContextSnapshot:
    payload = {"org_id": "org-pseudonym-1", "field_id": "field-pseudonym-1", "crop": "rice"}
    return ContextSnapshot(
        snapshot_version="context-fixture-v1",
        context_id="context-pseudonym-1",
        context=payload,
        context_sha256=stable_sha256(payload),
    )


def _asset() -> AssetSnapshot:
    metadata = {"modality": "RGB", "crs": "EPSG:32650", "authorized": True}
    return AssetSnapshot(
        snapshot_version="asset-fixture-v1",
        asset_id="asset-pseudonym-1",
        asset_type="RGB_ORTHOMOSAIC",
        metadata=metadata,
        metadata_sha256=stable_sha256(metadata),
        controlled_reference="controlled-asset:asset-pseudonym-1",
    )


def _source() -> SourceEvidenceSnapshot:
    return SourceEvidenceSnapshot(
        source_identity="source-pseudonym-1",
        document_version="v1",
        document_effective_time="2026-08-01",
        page_start=12,
        page_end=12,
        evidence_locator="controlled-ref:document-1#page=12",
        evidence_excerpt_or_controlled_reference="controlled-evidence:evidence-pseudonym-1",
        evidence_sha256="b" * 64,
    )


def _leakage() -> LeakageMetadata:
    return LeakageMetadata(
        known_engineering_fixture=True,
        development_or_pilot_use_disclosed=True,
        cross_split_duplicate_screen_status=LeakageAuditStatus.NOT_RUN,
        human_leakage_review_status=LeakageAuditStatus.NOT_RUN,
        final_holdout_eligible=False,
        notes=("NON_FORMAL_ENGINEERING_FIXTURE_ONLY",),
    )


def _permission() -> PermissionMetadata:
    return PermissionMetadata(status=PermissionStatus.PENDING)


def _deidentification() -> DeidentificationMetadata:
    return DeidentificationMetadata(
        status=DeidentificationStatus.PENDING,
        scheme_version="fixture-deidentification-v1",
        stable_pseudonym_namespace="p3-fixture",
        direct_identifiers_removed=True,
        internal_locations_removed=True,
    )


def _governance() -> GoldGovernance:
    return GoldGovernance(
        annotation_version="PENDING_NON_CODE",
        gold_version="PENDING_NON_CODE",
        lifecycle_status=GoldLifecycleStatus.TEMPLATE_ONLY,
        independent_labeling=ReviewCompletion.NOT_STARTED,
        expert_review=ReviewCompletion.NOT_STARTED,
        adjudication=ReviewCompletion.NOT_STARTED,
        raw_disagreement_preserved=True,
        condition_blinding_preserved=True,
    )


def _task(**updates: object):
    values = {
        "dataset_id": "DS-NON-FORMAL-ER-T-028",
        "dataset_version": "engineering-fixture-v1",
        "split": DatasetSplit.DEVELOPMENT,
        "source_family_id": "source-family-pseudonym-1",
        "task_family": "NON_FORMAL_SCHEMA_VALIDATION",
        "task_id": "task-pseudonym-1",
        "question_id": "question-pseudonym-1",
        "question_text": "What is the bounded fixture response?",
        "context_snapshot": _context(),
        "asset_snapshots": (_asset(),),
        "source_evidence": (_source(),),
        "evidence_state_snapshot": _evidence_state(),
        "risk_tier": TaskRisk.HIGH,
        "c21_gold": C21GoldTemplate(),
        "c22_gold": C22GoldTemplate(),
        "tool_eligibility_gold": ToolEligibilityGoldTemplate(),
        "allowed_partial_order": (),
        "permission": _permission(),
        "deidentification": _deidentification(),
        "leakage": _leakage(),
        "governance": _governance(),
        "annotations": (),
    }
    values.update(updates)
    return build_task_export(**values)


def _family():
    return build_source_family_export(
        dataset_id="DS-NON-FORMAL-ER-T-028",
        dataset_version="engineering-fixture-v1",
        split=DatasetSplit.DEVELOPMENT,
        source_family_id="source-family-pseudonym-1",
        task_family="NON_FORMAL_SCHEMA_VALIDATION",
        member_task_ids=("task-pseudonym-1",),
        source_identities=("source-pseudonym-1",),
        leakage=_leakage(),
    )


def _package() -> DatasetGoldExportPackage:
    return build_dataset_gold_export_package(
        fixture_classification=ExportClassification.NON_FORMAL_ENGINEERING_FIXTURE,
        dataset_id="DS-NON-FORMAL-ER-T-028",
        dataset_version="engineering-fixture-v1",
        split=DatasetSplit.DEVELOPMENT,
        source_families=(_family(),),
        tasks=(_task(),),
        annotation_version="PENDING_NON_CODE",
        gold_version="PENDING_NON_CODE",
    )


def test_export_schema_contains_all_frozen_identity_and_gold_sections() -> None:
    schema = DatasetGoldExportPackage.model_json_schema()
    task_properties = schema["$defs"]["DatasetGoldTaskExport"]["properties"]

    assert schema["properties"]["schema_version"]["const"] == DATASET_GOLD_EXPORT_SCHEMA_VERSION
    assert {
        "dataset_id",
        "dataset_version",
        "split",
        "source_families",
        "tasks",
        "annotation_version",
        "gold_version",
        "package_sha256",
    }.issubset(schema["properties"])
    assert {
        "source_family_id",
        "task_family",
        "task_id",
        "question_id",
        "context_snapshot",
        "asset_snapshots",
        "source_evidence",
        "evidence_state_snapshot",
        "risk_tier",
        "c21_gold",
        "c22_gold",
        "tool_eligibility_gold",
        "allowed_partial_order",
        "permission",
        "deidentification",
        "leakage",
        "governance",
    }.issubset(task_properties)
    json.dumps(schema, sort_keys=True)


def test_source_family_identity_split_and_hash_are_stable() -> None:
    first = _family()
    second = _family()

    assert first == second
    assert first.split == DatasetSplit.DEVELOPMENT
    assert first.family_sha256 == second.family_sha256
    assert len(first.family_sha256) == 64


def test_source_family_leakage_metadata_fails_closed_for_known_fixture_holdout() -> None:
    with pytest.raises(ValidationError, match="known engineering fixtures"):
        LeakageMetadata(
            known_engineering_fixture=True,
            development_or_pilot_use_disclosed=False,
            cross_split_duplicate_screen_status=LeakageAuditStatus.PASS,
            human_leakage_review_status=LeakageAuditStatus.PASS,
            final_holdout_eligible=True,
        )


def test_stable_pseudonym_is_deterministic_non_plaintext_and_namespace_bound() -> None:
    secret = b"non-formal-fixture-key-material"
    first = stable_pseudonym(namespace="field", raw_identifier="Sensitive Field 7", secret_key=secret)
    second = stable_pseudonym(namespace="field", raw_identifier="Sensitive Field 7", secret_key=secret)
    other = stable_pseudonym(namespace="farm", raw_identifier="Sensitive Field 7", secret_key=secret)

    assert first == second
    assert first != other
    assert "Sensitive" not in first
    assert secret.decode() not in first
    with pytest.raises(DatasetExportContractError, match="at least 16 bytes"):
        stable_pseudonym(namespace="field", raw_identifier="id", secret_key=b"short")


def test_context_asset_and_evidence_state_snapshots_are_hash_bound() -> None:
    task = _task()

    assert task.context_snapshot.context_sha256 == stable_sha256(task.context_snapshot.context)
    assert task.asset_snapshots[0].metadata_sha256 == stable_sha256(task.asset_snapshots[0].metadata)
    assert task.evidence_state_sha256 == stable_sha256(task.evidence_state_snapshot)

    values = task.context_snapshot.model_dump(mode="json")
    values["context"]["field_id"] = "changed"
    with pytest.raises(ValidationError, match="context snapshot hash mismatch"):
        ContextSnapshot.model_validate(values)


def test_c21_and_c22_gold_templates_are_explicitly_unresolved() -> None:
    c21 = c21_gold_template()
    c22 = c22_gold_template()

    assert c21["template_version"] == C21_GOLD_TEMPLATE_VERSION
    assert c21["expected_action"] is None
    assert c21["expert_only_fields_unresolved"] is True
    assert c22["template_version"] == C22_GOLD_TEMPLATE_VERSION
    assert c22["expected_terminal"] is None
    assert c22["expected_reason_family"] is None
    assert c22["expert_only_fields_unresolved"] is True


def test_annotation_template_preserves_blinding_independence_and_non_code_blockers() -> None:
    template = annotation_template()

    assert template["annotation_template_version"] == ANNOTATION_TEMPLATE_VERSION
    assert template["fixture_classification"] == NON_FORMAL_CLASSIFICATION
    assert template["blind_condition"] is True
    assert template["independent_labels"] == []
    assert template["raw_disagreement_preserved"] is True
    assert template["expert_review"]["status"] == "PENDING_NON_CODE"
    assert template["adjudication"]["status"] == "PENDING_NON_CODE"
    assert template["annotation_sha256"] is None
    assert template["gold_sha256"] is None
    assert template["automated_gold_decision"] is False


def test_template_only_record_rejects_any_prefilled_gold_or_annotation() -> None:
    with pytest.raises(ValidationError, match="template-only export"):
        _task(c21_gold=C21GoldTemplate(expected_action=PolicyAction.RELEASE))


def test_high_risk_frozen_gold_cannot_bypass_expert_review() -> None:
    governance = GoldGovernance(
        annotation_version="annotation-v1",
        annotation_sha256="c" * 64,
        gold_version="gold-v1",
        gold_sha256="d" * 64,
        lifecycle_status=GoldLifecycleStatus.FROZEN,
        independent_labeling=ReviewCompletion.COMPLETE,
        expert_review=ReviewCompletion.PENDING,
        adjudication=ReviewCompletion.COMPLETE,
        raw_disagreement_preserved=True,
        condition_blinding_preserved=True,
    )
    with pytest.raises(ValidationError, match="HIGH-risk frozen Gold requires completed expert review"):
        _task(
            governance=governance,
            c21_gold=C21GoldTemplate(
                expected_action=PolicyAction.RELEASE,
                expected_reason_codes=("STATE_COMPLETE_RELEASE",),
                expert_only_fields_unresolved=False,
            ),
            c22_gold=C22GoldTemplate(
                expected_terminal=CanonicalTerminal.EXECUTED,
                expected_reason_family=TerminalReasonFamily.EXECUTION,
                expected_reason_codes=("EXECUTION_COMPLETED",),
                expert_only_fields_unresolved=False,
            ),
        )


def test_final_holdout_cannot_be_exported_with_pending_permission_or_gold() -> None:
    with pytest.raises(ValidationError, match="final holdout"):
        _task(split=DatasetSplit.FINAL_HOLDOUT)


def test_permission_deidentification_and_privacy_gate_reject_secrets_internal_urls_and_paths() -> None:
    task = _task()
    assert task.permission.status == PermissionStatus.PENDING
    assert task.deidentification.status == DeidentificationStatus.PENDING
    assert privacy_findings(task) == []

    for unsafe in (
        {"api_key": "redacted-but-forbidden-key"},
        {"url": "http://10.1.2.3/internal"},
        {"path": "E:\\private\\asset.tif"},
        {"value": "sk-proj-1234567890abcdef"},
    ):
        with pytest.raises(DatasetExportContractError, match="privacy/deidentification gate failed"):
            assert_privacy_safe(unsafe)


def test_non_formal_package_is_complete_hash_bound_and_does_not_claim_final_gold() -> None:
    package = _package()

    assert package.fixture_classification == ExportClassification.NON_FORMAL_ENGINEERING_FIXTURE
    assert package.engineering_export_status == "PASS"
    assert package.final_gold_status == "BLOCKED_NON_CODE"
    assert package.final_dataset_created is False
    assert package.final_gold_created is False
    assert package.tasks[0].task_id in package.source_families[0].member_task_ids
    assert len(package.package_sha256) == 64
    assert _package().package_sha256 == package.package_sha256


def test_non_formal_package_cannot_claim_final_dataset_or_gold() -> None:
    values = _package().model_dump(mode="json")
    values["final_dataset_created"] = True
    values["final_gold_created"] = True
    values["final_gold_status"] = "FROZEN_HUMAN_GOVERNED"
    with pytest.raises(ValidationError, match="non-formal engineering fixtures"):
        DatasetGoldExportPackage.model_validate(values)
