"""Controlled submission boundary; no storage, threads, polling or fake fallback.

Non-cultivation modes need an authoritative resolver and a durable request ledger
before production wiring (Slice 1B). Tests inject only these I/O boundaries.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from fastapi import HTTPException
from app.schemas.algorithm_submission import SubmissionEnvelope, SubmissionOutcome, mode_lifecycle


def reject_untrusted_facts(value: Any) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            name = str(key).lower()
            if name in {'org_id', 'user_id', 'role', 'mapping_verified', 'eligibility_passed', 'algorithm_version', 'mapping_confirmed'} or any(x in name for x in ('url', 'path')):
                raise HTTPException(422, 'client authority or file locator is not accepted')
            reject_untrusted_facts(nested)
    elif isinstance(value, list):
        for nested in value:
            reject_untrusted_facts(nested)
    elif isinstance(value, str) and re.search(r'https?://|[A-Za-z]:[\\/]|^/|\.\.[\\/]', value):
        raise HTTPException(422, 'client file locator is not accepted')


def input_blockers(envelope: SubmissionEnvelope) -> list[str]:
    """Shape checks only. Passing these never establishes authorization."""
    reject_untrusted_facts(envelope.parameters)
    reasons: list[str] = []
    roles = {asset.role for asset in envelope.assets}
    required = {'rgb_single': {'image'}, 'rgb_bands': {'red', 'green', 'blue'},
                'm3m_multiband': {'image'}, 'm3m_bands': {'red', 'green', 'rededge', 'nir'},
                'satellite_upload': {'image'}}.get(envelope.mode, set())
    reasons.extend('FILE_ROLE_MISSING:' + role for role in sorted(required - roles))
    if envelope.mode in {'rgb_bands', 'm3m_bands'} and not envelope.asset_group_ref:
        reasons.append('AUTHORITATIVE_ASSET_GROUP_REQUIRED')
    if envelope.tool == 'satellite_fertilization':
        geometry = envelope.scope.geometry
        if not envelope.scope.aoi_ref and not (isinstance(geometry, dict) and geometry.get('type') in {'Polygon', 'MultiPolygon'} and geometry.get('coordinates')):
            reasons.append('AOI_GEOMETRY_REQUIRED')
        if envelope.mode == 'satellite_auto_stac':
            for name in ('date_start', 'date_end'):
                if not envelope.parameters.get(name):
                    reasons.append('INPUT_MISSING:' + name)
    if envelope.tool == 'phenology':
        if envelope.parameters or envelope.assets or envelope.asset_group_ref:
            reasons.append('PHENOLOGY_SERVER_AUTHORITY_REQUIRED')
        if not envelope.scope.farm_id or not envelope.scope.season_id or len(envelope.scope.fields) != 1:
            reasons.append('PHENOLOGY_GOVERNED_SCOPE_REQUIRED')
    if envelope.tool == 'cultivation':
        if not envelope.scope.farm_id or not envelope.scope.season_id or not envelope.scope.fields or not envelope.cultivation_inputs:
            reasons.append('CULTIVATION_GOVERNED_INPUT_REQUIRED')
        if envelope.mode == 'cultivation_single' and len(envelope.scope.fields) != 1:
            reasons.append('SINGLE_FIELD_REQUIRED')
    if envelope.upstream_result_ids:
        reasons.append('FIELD_LEVEL_CHAIN_CONTRACT_UNAVAILABLE')
    return reasons


@dataclass(frozen=True)
class AuthorizedInputs:
    """Server-only resolved facts. Never deserialize this from an HTTP request."""
    org_id: str
    user_id: str
    tool: str
    mode: str
    algorithm_version: str | None
    # Ordered assets include roles, dataset versions, mapping versions and source.
    assets: list[dict[str, Any]]
    scope: dict[str, Any]
    parameters: dict[str, Any]
    source_versions: dict[str, Any]
    native_inputs: dict[str, Any]
    blockers: list[str] = field(default_factory=list)
    executable: bool = False


def input_fingerprint(facts: AuthorizedInputs) -> str | None:
    def unknown(value):
        if isinstance(value, dict): return not value or any(unknown(v) for v in value.values())
        if isinstance(value, list): return not value or any(unknown(v) for v in value)
        return value in (None, '', 'UNKNOWN', 'UNVERIFIED', 'NEEDS_CONFIRMATION')
    if unknown(facts.algorithm_version) or unknown(facts.source_versions):
        return None
    if any(unknown(a.get('version')) or unknown(a.get('source')) for a in facts.assets):
        return None
    scope = dict(facts.scope)
    if isinstance(scope.get('field_ids'), list):
        scope['field_ids'] = sorted(scope['field_ids'])
    payload = dict(org_id=facts.org_id, tool=facts.tool, mode=facts.mode,
                   algorithm_version=facts.algorithm_version, assets=facts.assets, scope=scope,
                   parameters=facts.parameters, source_versions=facts.source_versions,
                   native_inputs=facts.native_inputs)
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def reuse_reason(facts: AuthorizedInputs, result: dict[str, Any] | None, *, fresh: bool) -> str:
    if fresh:
        return 'FRESH_EXECUTION_REQUEST'
    fingerprint = input_fingerprint(facts)
    if fingerprint is None:
        return 'AUTHORITATIVE_FINGERPRINT_UNAVAILABLE'
    if not result or result.get('org_id') != facts.org_id or result.get('authorized_user_id') != facts.user_id:
        return 'NO_AUTHORIZED_MATCH'
    if result.get('input_fingerprint') != fingerprint or result.get('purpose') != facts.mode:
        return 'INPUT_OR_PURPOSE_CHANGED'
    if result.get('status') != 'success' or result.get('artifact_readable') is not True:
        return 'RESULT_UNREADABLE_OR_NOT_SUCCESSFUL'
    return 'MATCH'


class SubmissionPorts(Protocol):
    def resolve(self, envelope: SubmissionEnvelope, current_user: Any) -> AuthorizedInputs: ...
    def find_result(self, facts: AuthorizedInputs) -> dict[str, Any] | None: ...
    def lookup(self, org_id: str, user_id: str, key: str, fingerprint: str) -> SubmissionOutcome | None: ...
    def commit_once(self, envelope: SubmissionEnvelope, facts: AuthorizedInputs, fingerprint: str, dispatch: Any) -> SubmissionOutcome: ...


def dispatch_authorized(envelope: SubmissionEnvelope, facts: AuthorizedInputs, current_user: Any) -> SubmissionOutcome:
    # Cultivation must never enter the generic single-input adapter route.
    if envelope.tool == 'cultivation':
        return _submit_cultivation(envelope, current_user, facts=facts)
    if envelope.mode in {'rgb_bands', 'm3m_bands', 'satellite_background'}:
        return _blocked(envelope, ['MODE_TRANSLATOR_NOT_CONNECTED'])
    from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
    from app.services import algorithm_execution_service
    request = UnifiedAlgorithmTaskRequest(
        algorithm_key=envelope.tool, farm_id=facts.scope.get('farm_id'),
        field_id=facts.scope.get('field_id'), season_id=facts.scope.get('season_id'),
        asset_id=next((a['asset_id'] for a in facts.assets if a.get('role') == 'image'), None),
        boundary_asset_id=next((a['asset_id'] for a in facts.assets if a.get('role') == 'boundary'), None),
        source_mode='auto_stac' if envelope.mode == 'satellite_auto_stac' else 'uploaded_asset',
        execution_mode='real', inputs=facts.native_inputs,
    )
    dispatch_options = {'required_execution_type': mode_lifecycle(envelope.mode).execution_type}
    if envelope.tool == 'phenology':
        dispatch_options['provenance_snapshot'] = {'source_versions': facts.source_versions}
    result = algorithm_execution_service.create_and_dispatch_task(request, current_user=current_user, **dispatch_options)
    lifecycle = mode_lifecycle(envelope.mode, result.status)
    if lifecycle.execution_type == 'synchronous' and result.external_task_id:
        raise HTTPException(502, 'synchronous mode returned an asynchronous identity')
    status = result.status if result.status in {'success', 'failed'} or (result.status == 'running' and result.external_task_id and (result.raw_response or {}).get('adapter_submission_status') != 'queued') else 'accepted' if result.status in {'queued', 'running', 'waiting_for_algorithm'} and result.external_task_id else 'failed' if result.status in {'error', 'service_unavailable', 'validation_failed', 'not_applicable'} else 'outcome_unconfirmed'
    if not result.external_task_id and result.status in {'failed','error','service_unavailable'}:
        status = 'failed' if envelope.mode in {'satellite_auto_stac','satellite_upload'} and (result.raw_response or {}).get('synchronous_response_confirmed') else 'outcome_unconfirmed'
    return SubmissionOutcome(request_id=envelope.request_id, status=status, submitted=True,
        task_id=result.task_id, external_task_id=result.external_task_id, result_id=result.result_id, lifecycle=lifecycle)


def _submit_cultivation(envelope: SubmissionEnvelope, current_user: Any, *, facts: AuthorizedInputs | None = None) -> SubmissionOutcome:
    from app.services import cultivation_contract_service as governed
    preflight = governed.preflight_cultivation(farm_id=envelope.scope.farm_id,
        season_id=envelope.scope.season_id, selected_fields=envelope.scope.fields,
        cultivation_inputs=envelope.cultivation_inputs, current_user=current_user)
    if not preflight.can_submit:
        return _blocked(envelope, [code for item in preflight.fields for code in item.blocker_codes])
    # Only a durable, server-resolved planting authority authorizes this route.
    if facts is None or not facts.source_versions.get('planting_system_mapping'):
        return _blocked(envelope, ['PLANTING_SYSTEM_MAPPING_UNRESOLVED'])
    # Never infer from a season label or let a wire field approve it. Compare the full preflight
    # snapshot, then let the existing governed service re-resolve every field.
    expected = facts.native_inputs.get('field_payloads')
    actual = {item.field_id: item.algorithm_input_snapshot for item in preflight.fields}
    if expected != actual:
        return _blocked(envelope, ['INPUT_CHANGED_RECONFIRM'])
    batch = governed.create_cultivation_batch(farm_id=envelope.scope.farm_id,
        season_id=envelope.scope.season_id, preflight=preflight,
        cultivation_inputs=envelope.cultivation_inputs, idempotency_key=envelope.idempotency_key,
        current_user=current_user)
    status = 'partial_success' if batch.status == 'partial_success' else 'failed' if batch.status == 'failed' else 'success' if batch.status in {'finished', 'success', 'result_ingested'} else 'accepted'
    return SubmissionOutcome(request_id=envelope.request_id, status=status, submitted=True,
        task_id=batch.parent_task_id, lifecycle=mode_lifecycle(envelope.mode, batch.status),
        child_tasks=[item.model_dump(mode='json') for item in batch.child_tasks])


def _blocked(envelope: SubmissionEnvelope, reasons: list[str]) -> SubmissionOutcome:
    return SubmissionOutcome(request_id=envelope.request_id, status='blocked',
        reason_codes=reasons, lifecycle=mode_lifecycle(envelope.mode))


def submit(envelope: SubmissionEnvelope, *, current_user: Any, ports: SubmissionPorts | None = None) -> SubmissionOutcome:
    from app.services.agent_algorithm_tool_service import _ensure_private_algorithm_role
    _ensure_private_algorithm_role(current_user)
    blockers = input_blockers(envelope)
    if blockers:
        return _blocked(envelope, blockers)
    if ports is None:
        if envelope.tool == 'cultivation':
            return _submit_cultivation(envelope, current_user)
        return _blocked(envelope, ['AUTHORITATIVE_MODE_RESOLVER_UNAVAILABLE', 'DURABLE_IDEMPOTENCY_REQUIRED'])
    # Resolve on every attempt, including replay. No client hash authorizes work.
    facts = ports.resolve(envelope, current_user)
    if (facts.org_id, facts.user_id, facts.tool, facts.mode) != (current_user.org_id, current_user.user_id, envelope.tool, envelope.mode):
        raise HTTPException(403, 'resolved inputs outside authorized submission scope')
    if facts.blockers or not facts.executable:
        return _blocked(envelope, facts.blockers or ['INPUT_NOT_AUTHORIZED'])
    fingerprint = input_fingerprint(facts)
    if fingerprint is None:
        return _blocked(envelope, ['AUTHORITATIVE_FINGERPRINT_UNAVAILABLE'])
    if envelope.expected_input_fingerprint and envelope.expected_input_fingerprint != fingerprint:
        return _blocked(envelope, ['INPUT_CHANGED_RECONFIRM'])
    replay = ports.lookup(facts.org_id, facts.user_id, envelope.idempotency_key, fingerprint)
    if replay is not None:
        return replay
    result = ports.find_result(facts)
    if reuse_reason(facts, result, fresh=envelope.execution_freshness == 'FRESH_REQUIRED') == 'MATCH':
        reused = SubmissionOutcome(request_id=envelope.request_id, status='reused', result_id=result['result_id'],
            task_id=result['task_id'], input_fingerprint=fingerprint, scope=facts.scope, source_versions=facts.source_versions, lifecycle=mode_lifecycle(envelope.mode, 'success'))
        return ports.commit_once(envelope, facts, fingerprint, lambda: reused)
    # The ledger must reserve before dispatch and retain unknown outcomes. No
    # process-local implementation is installed in production.
    return ports.commit_once(envelope, facts, fingerprint, lambda: dispatch_authorized(envelope, facts, current_user).model_copy(update={'input_fingerprint': fingerprint, 'scope': facts.scope, 'source_versions': facts.source_versions}))
