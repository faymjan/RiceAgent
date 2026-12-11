"""Synthetic contract / mock transport evidence, never algorithm runtime evidence."""
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
import json
from pathlib import Path

import pytest
from fastapi import HTTPException, FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.schemas.agricultural_routing import AgriculturalRoutingRequest, AgriculturalRoutingResponse, RoutingAssetSummary
from app.schemas.algorithm_submission import SubmissionEnvelope, SubmissionOutcome, MODE_TOOL, mode_lifecycle
from app.services import agricultural_tool_routing_service as routing
from app.services import algorithm_submission_service as submission
from app.services.auth_context_service import CurrentUserContext
from app.services.algorithm_execution_service import create_and_dispatch_task as real_dispatch
from app.services.algorithm_registry_service import create_task as real_registry_create

USER = CurrentUserContext(user_id='synthetic-user', org_id='synthetic-org', role='platform_admin', is_platform_admin=True)


@pytest.fixture(autouse=True)
def boundaries(monkeypatch, request):
    calls = {'task_create': 0, 'dispatch': 0, 'poll': 0}
    def forbidden(name):
        def call(*args, **kwargs):
            calls[name] += 1
            raise AssertionError(name + ' reached external boundary')
        return call
    monkeypatch.setattr(routing.algorithm_execution_service, 'create_and_dispatch_task', forbidden('dispatch'))
    monkeypatch.setattr(routing.algorithm_execution_service, 'refresh_task', forbidden('poll'))
    from app.services import algorithm_registry_service
    monkeypatch.setattr(algorithm_registry_service, 'create_task', forbidden('task_create'))
    monkeypatch.setattr(routing, 'save_trace', lambda *_: None)
    yield calls
    request.node.user_properties.append(('observed_io_counts', json.dumps(calls, sort_keys=True)))


def req(**updates):
    return AgriculturalRoutingRequest.model_validate(dict(user_query='生成追肥处方', planner_mode='DETERMINISTIC', **updates))


def asset(kind, key='image'):
    return RoutingAssetSummary(asset_id=key, classification=kind, band_mapping_status='VERIFIED' if kind == 'UAV_MULTISPECTRAL' else 'UNRESOLVED')


def decide(request, assets=()):
    return routing.prepare_route(request, current_user=USER, assets_override=list(assets), persist_trace=False)


@pytest.mark.parametrize('extra', [{'requested_tool': 'M3M'}, {'execution_freshness': 'fresh'}, {'irrelevant': True}, {'mapping_verified': True}])
def test_B_strict_invalid_fields(extra):
    with pytest.raises(ValidationError): req(**extra)


def test_A_B_schema_response_serialization_and_legacy():
    assert req().execution_freshness == 'REUSE_ALLOWED'
    response = decide(req(requested_tool='multispectral_fertilization', execution_freshness='FRESH_REQUIRED'), [asset('RGB_IMAGE')])
    wire = AgriculturalRoutingResponse.model_validate_json(response.model_dump_json())
    assert wire.orchestration_decision.selected_tool == 'multispectral_fertilization'
    assert wire.orchestration_decision.fresh_execution_required
    assert wire.orchestration_decision.submitted is False


@pytest.mark.parametrize('query', ['水稻如何管水', '查询算法状态', '解释这个结果'])
def test_C_read_operations_create_nothing(query, monkeypatch, boundaries):
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda *_: [])
    response = routing.execute_route(AgriculturalRoutingRequest(user_query=query, execution_preference='EXECUTE_IF_READY'), current_user=USER)
    assert response.execution_steps == []
    assert boundaries == {'task_create': 0, 'dispatch': 0, 'poll': 0}


def test_D_exact_result_different_draft_scope(monkeypatch, boundaries):
    scopes, reads = [], []
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda request, _: scopes.append(request) or [])
    monkeypatch.setattr(routing.algorithm_registry_store, 'load_results', lambda: {'results': {'historical': {'task_id': 'original-task'}}})
    def read(task_id, *, current_user):
        reads.append((task_id, current_user.org_id))
        return SimpleNamespace(result=SimpleNamespace(id='historical', warnings_json=['original warning']), algorithm_id='rgb_fertilization', result_files=[])
    monkeypatch.setattr(routing.algorithm_results_service, 'get_task_result', read)
    response = routing.execute_route(AgriculturalRoutingRequest(user_query='查看历史成果', field_id='different-draft', asset_ids=['irrelevant-draft'], context_snapshot={'result_id': 'historical'}), current_user=USER)
    assert reads == [('original-task', USER.org_id)]
    assert scopes[0].field_id is None and scopes[0].asset_ids == []
    assert response.result_ids == ['historical']
    assert response.orchestration_decision.existing_result.task_id == 'original-task'
    assert 'original warning' in response.warnings
    assert not any(boundaries.values())
    def denied(*args, **kwargs): raise HTTPException(403, 'denied')
    monkeypatch.setattr(routing.algorithm_results_service, 'get_task_result', denied)
    with pytest.raises(HTTPException) as error:
        routing.execute_route(AgriculturalRoutingRequest(user_query='查看历史成果', context_snapshot={'result_id': 'historical'}), current_user=USER)
    assert error.value.status_code == 403


def test_E_explicit_m3m_preserved_and_conflict():
    response = decide(req(requested_tool='multispectral_fertilization'), [asset('RGB_IMAGE')])
    assert response.plan.candidate_algorithms == ['multispectral_fertilization']
    assert response.orchestration_decision.decision_type == 'NO_ELIGIBLE_TOOL'
    assert 'BAND_MAPPING_UNRESOLVED' in response.eligibility[0].reason_codes
    conflict = decide(AgriculturalRoutingRequest(user_query='用RGB生成处方', requested_tool='multispectral_fertilization'), [asset('RGB_IMAGE')])
    assert conflict.orchestration_decision.decision_type == 'INTENT_CONFLICT'
    assert not conflict.plan.execution_allowed


def test_F_multiple_candidates_choice_and_selection(boundaries):
    assets = [asset('RGB_IMAGE'), asset('UAV_MULTISPECTRAL', 'm3m'), asset('SATELLITE_MULTISPECTRAL', 'sat')]
    response = decide(req(execution_preference='EXECUTE_IF_READY'), assets)
    assert set(response.plan.candidate_algorithms) == set(routing.REMOTE_ALGORITHMS)
    assert response.orchestration_decision.decision_type == 'NEEDS_USER_CHOICE'
    assert response.selected_algorithms == [] and not response.plan.execution_allowed
    selected = decide(req(requested_tool='rgb_fertilization'), assets)
    assert selected.plan.candidate_algorithms == ['rgb_fertilization']
    assert not selected.plan.execution_allowed
    assert not any(boundaries.values())


@pytest.mark.parametrize('query,updates', [('解释结果', {'execution_freshness': 'FRESH_REQUIRED'}), ('查询任务状态', {'execution_freshness': 'FRESH_REQUIRED'})])
def test_I_read_fresh_conflict(query, updates):
    response = decide(AgriculturalRoutingRequest(user_query=query, execution_preference='EXECUTE_IF_READY', **updates))
    assert response.orchestration_decision.decision_type == 'INTENT_CONFLICT'
    assert not response.plan.execution_allowed


def env(mode='rgb_single', **updates):
    data = dict(tool=MODE_TOOL[mode], mode=mode, request_id='request-1', idempotency_key='key-1', execution_freshness='FRESH_REQUIRED')
    if mode in {'rgb_single', 'm3m_multiband', 'satellite_upload'}: data['assets'] = [{'asset_id': 'image', 'role': 'image'}]
    if mode.startswith('satellite_'):
        data['scope'] = {'geometry': {'type': 'Polygon', 'coordinates': [[[0,0],[1,0],[1,1],[0,0]]]}}
        data['parameters'] = {'date_start': '2026-06-01', 'date_end': '2026-06-05'}
    if mode.startswith('phenology_'):
        data['scope'] = {'farm_id':'synthetic-farm','season_id':'synthetic-season','fields':[{'field_id':'synthetic-field'}]}
        data['parameter_source_ref'] = 'authorized-params'
    data.update(updates)
    return SubmissionEnvelope.model_validate(data)


def facts(envelope=None):
    envelope = envelope or env()
    return submission.AuthorizedInputs(org_id=USER.org_id, user_id=USER.user_id, tool=envelope.tool, mode=envelope.mode,
        algorithm_version='synthetic-v1', assets=[dict(asset_id='image', role='image', version='1', source='fixture')],
        scope={'field_ids': ['b', 'a'], 'geometry_hash': 'conservative-fixture-hash'}, parameters={'dose': 12.0001, 'unit': 'kg/mu'},
        source_versions={'mapping': 'confirmed-v1', 'binding': 'binding-v1', 'upstream': 'none'}, native_inputs={}, executable=True)


def test_H_fingerprint_changes_and_conservative_normalization():
    original = facts()
    fingerprint = submission.input_fingerprint(original)
    assert fingerprint == submission.input_fingerprint(replace(original, scope={**original.scope, 'field_ids': ['a', 'b']}))
    for changed in [replace(original, algorithm_version='v2'), replace(original, parameters={'dose': 12.0002, 'unit': 'kg/mu'}), replace(original, scope={'geometry_hash': 'changed'}), replace(original, source_versions={'mapping': 'v2'}), replace(original, org_id='other')]:
        assert fingerprint != submission.input_fingerprint(changed)
    assert submission.input_fingerprint(replace(original, algorithm_version=None)) is None
    assert submission.input_fingerprint(replace(original, source_versions={'mapping': 'UNKNOWN'})) is None
    assert submission.input_fingerprint(replace(original, assets=[{'asset_id': 'a'}])) is None
    ordered = replace(original, assets=[original.assets[0], {**original.assets[0], 'role': 'red'}])
    assert submission.input_fingerprint(ordered) != submission.input_fingerprint(replace(ordered, assets=ordered.assets[::-1]))


def test_H_reuse_requires_authority_purpose_readable_and_success():
    f = facts()
    result = dict(org_id=USER.org_id, authorized_user_id=USER.user_id, input_fingerprint=submission.input_fingerprint(f), purpose=f.mode, status='success', artifact_readable=True)
    assert submission.reuse_reason(f, result, fresh=False) == 'MATCH'
    assert submission.reuse_reason(f, result, fresh=True) == 'FRESH_EXECUTION_REQUEST'
    for key, value in [('org_id', 'other'), ('authorized_user_id', 'other'), ('input_fingerprint', 'changed'), ('purpose', 'diagnostic'), ('status', 'running'), ('artifact_readable', False)]:
        assert submission.reuse_reason(f, {**result, key: value}, fresh=False) != 'MATCH'


class MemoryPorts:
    """Test-only sequential ledger. No concurrent/persistent guarantee claimed."""
    def __init__(self, value):
        self.value, self.records, self.resolves, self.commits = value, {}, 0, 0
    def resolve(self, envelope, current_user):
        self.resolves += 1
        return self.value
    def find_result(self, facts): return None
    def lookup(self, org, user, key, fingerprint):
        previous = self.records.get((org, user, key))
        if previous:
            if previous[0] != fingerprint: raise HTTPException(409, 'same key different input')
            return previous[1]
    def commit_once(self, envelope, facts, fingerprint, dispatch):
        self.commits += 1
        key = (facts.org_id, facts.user_id, envelope.idempotency_key)
        unknown = SubmissionOutcome(request_id=envelope.request_id, status='outcome_unconfirmed', reason_codes=['SUBMISSION_OUTCOME_UNKNOWN'], lifecycle=mode_lifecycle(envelope.mode))
        self.records[key] = (fingerprint, unknown)
        try: outcome = dispatch()
        except TimeoutError: return unknown
        self.records[key] = (fingerprint, outcome)
        return outcome


def test_I_S_T_facade_real_translator_replay_new_fresh_conflict_timeout(monkeypatch, boundaries):
    envelope = env()
    ports = MemoryPorts(facts(envelope))
    captured = []
    def transport(request, *, current_user, required_execution_type):
        assert required_execution_type == 'asynchronous'
        captured.append(request.model_dump())
        assert current_user == USER
        return SimpleNamespace(task_id='accepted-' + str(len(captured)), external_task_id='native-' + str(len(captured)), result_id=None, status='queued')
    monkeypatch.setattr(routing.algorithm_execution_service, 'create_and_dispatch_task', transport)
    first = submission.submit(envelope, current_user=USER, ports=ports)
    assert first.status == 'accepted' and first.submitted and first.external_task_id == 'native-1'
    assert submission.submit(envelope, current_user=USER, ports=ports) == first
    second = submission.submit(envelope.model_copy(update={'request_id': 'second-fresh', 'idempotency_key': 'second-key'}), current_user=USER, ports=ports)
    assert second.task_id != first.task_id and len(captured) == 2
    assert captured[0]['algorithm_key'] == 'rgb_fertilization'
    ports.value = replace(ports.value, parameters={'dose': 13})
    with pytest.raises(HTTPException) as error: submission.submit(envelope, current_user=USER, ports=ports)
    assert error.value.status_code == 409 and len(captured) == 2
    def timeout(*args, **kwargs): raise TimeoutError()
    monkeypatch.setattr(routing.algorithm_execution_service, 'create_and_dispatch_task', timeout)
    unknown = submission.submit(envelope.model_copy(update={'idempotency_key': 'timeout'}), current_user=USER, ports=ports)
    assert unknown.status == 'outcome_unconfirmed' and unknown.external_task_id is None
    commits = ports.commits
    assert submission.submit(envelope.model_copy(update={'idempotency_key': 'timeout'}), current_user=USER, ports=ports) == unknown
    assert ports.commits == commits and boundaries['poll'] == 0 and boundaries['task_create'] == 0


@pytest.mark.parametrize('payload', [{'mapping_verified': True}, {'eligibility_passed': True}, {'org_id': 'other'}, {'algorithm_version': 'fake'}, {'image_url': 'https://example.invalid/image'}, {'input_path': 'C:/private/file'}])
def test_J_client_cannot_assert_authority_or_locators(payload):
    with pytest.raises(HTTPException): submission.submit(env(parameters=payload), current_user=USER)


def test_J_server_scope_and_changed_input(boundaries):
    envelope = env()
    with pytest.raises(HTTPException) as error: submission.submit(envelope, current_user=USER, ports=MemoryPorts(replace(facts(), org_id='other')))
    assert error.value.status_code == 403
    changed = submission.submit(envelope.model_copy(update={'expected_input_fingerprint': 'stale'}), current_user=USER, ports=MemoryPorts(facts()))
    assert changed.reason_codes == ['INPUT_CHANGED_RECONFIRM']
    assert not any(boundaries.values())


def test_G_K_P_Q_modes_block_without_governance(boundaries):
    valid = env('satellite_auto_stac')
    assert valid.scope.fields == [] and submission.input_blockers(valid) == []
    assert 'AOI_GEOMETRY_REQUIRED' in submission.input_blockers(env('satellite_auto_stac', scope={}))
    assert 'INPUT_MISSING:date_start' in submission.input_blockers(env('satellite_auto_stac', parameters={}))
    assert 'FILE_ROLE_MISSING:image' in submission.input_blockers(env('satellite_upload', assets=[]))
    assert 'AUTHORITATIVE_ASSET_GROUP_REQUIRED' in submission.input_blockers(env('m3m_bands'))
    assert 'FILE_ROLE_MISSING:nir' in submission.input_blockers(env('m3m_bands'))
    with pytest.raises(ValidationError): env('m3m_bands', assets=[{'asset_id': 'a', 'role': 'red'}, {'asset_id': 'b', 'role': 'red'}])
    assert submission.input_blockers(env('phenology_sync')) == []
    bad = env('phenology_async', parameters={'weather': {'dates': ['x'], 'tmax': [], 'tmin': [1]}, 'variety_params': [1]}, parameter_source_ref=None)
    assert set(submission.input_blockers(bad)) >= {'PHENOLOGY_SERVER_AUTHORITY_REQUIRED'}
    blocked = submission.submit(valid, current_user=USER)
    assert blocked.status == 'blocked' and not blocked.task_id and blocked.lifecycle.native_supported
    assert blocked.lifecycle.consumer_wiring == 'CONTROLLED' and blocked.lifecycle.runtime_status == 'UNKNOWN'
    assert not any(boundaries.values())


@pytest.mark.parametrize('mode', list(MODE_TOOL))
def test_L_mode_specific_cancel(mode):
    lifecycle = mode_lifecycle(mode, 'running')
    sync = mode in {'satellite_auto_stac', 'satellite_upload', 'phenology_sync'}
    assert lifecycle.cancel_supported is not sync
    assert ('request_cancel' in lifecycle.available_actions) is not sync
    assert 'request_cancel' not in mode_lifecycle(mode, 'cancel_requested').available_actions
    assert 'request_cancel' not in mode_lifecycle(mode, 'cancelled').available_actions


def test_R_chains_and_averages_cannot_dispatch(boundaries):
    for query in ['结合当前预计生育进程生成后续栽培安排', '将RGB和M3M处方相加', '卫星处方和RGB处方平均']:
        response = decide(AgriculturalRoutingRequest(user_query=query, execution_preference='EXECUTE_IF_READY'), [asset('RGB_IMAGE'), asset('UAV_MULTISPECTRAL')])
        assert response.orchestration_decision.decision_type == 'NOT_COMPOSABLE'
        assert not response.plan.execution_allowed
    assert 'FIELD_LEVEL_CHAIN_CONTRACT_UNAVAILABLE' in submission.input_blockers(env(upstream_result_ids=['result']))
    assert not any(boundaries.values())


def test_A_in_process_response_model(monkeypatch):
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda *_: [asset('RGB_IMAGE')])
    app = FastAPI()
    @app.post('/route', response_model=AgriculturalRoutingResponse)
    def route(request: AgriculturalRoutingRequest): return routing.execute_route(request, current_user=USER)
    with TestClient(app) as client:
        response = client.post('/route', json={'user_query': '生成追肥处方', 'requested_tool': 'rgb_fertilization', 'execution_freshness': 'FRESH_REQUIRED'})
        assert response.status_code == 200
        assert response.json()['orchestration_decision']['fresh_execution_required'] is True
        assert response.json()['orchestration_decision']['submitted'] is False


def test_S_T_client_phenology_values_cannot_dispatch(monkeypatch, boundaries):
    envelope = env('phenology_async', parameters={'variety_params': {'params': list(range(11))}})
    ports = MemoryPorts(facts(envelope))
    result = submission.submit(envelope, current_user=USER, ports=ports)
    assert result.status == 'blocked'
    assert result.reason_codes == ['PHENOLOGY_SERVER_AUTHORITY_REQUIRED']
    assert ports.commits == 0
    assert not any(boundaries.values())


def test_J_no_client_identity_authorizes_submission(boundaries):
    ordinary = USER.model_copy(update={'role': 'user'})
    with pytest.raises(HTTPException) as error: submission.submit(env(), current_user=ordinary, ports=MemoryPorts(facts()))
    assert error.value.status_code == 403
    for field in ('org_id', 'user_id'):
        with pytest.raises(HTTPException) as error:
            routing._validate_scope_and_assets(req(**{field: 'forged'}), USER)
        assert error.value.status_code == 403
    assert not any(boundaries.values())


def test_M_result_semantics_remain_qualitative_and_prediction():
    from app.adapters.algorithm_adapters import SatelliteFertilizationAdapter, PhenologyAdapter
    raw = {'mode': 'qualitative', 'statistics': {'mean_rate_kg_per_mu': 2}, 'warnings': ['diagnostic zones']}
    mapped = SatelliteFertilizationAdapter().map_success(raw)
    # Satellite's merged safety contract strips dose values from qualitative output.
    assert raw['statistics']['mean_rate_kg_per_mu'] == 2
    assert 'mean_rate_kg_per_mu' not in mapped.raw_response.get('statistics', {})
    assert mapped.summary['semantic_type'] == 'qualitative_zones'
    assert mapped.summary['unit'] == 'zone_id'
    assert mapped.summary['numeric_dose_available'] is False
    assert mapped.summary['machine_prescription_available'] is False
    assert 'average_rate' not in mapped.summary
    prediction = {'phenology_dates': {'heading': '2026-08-21'}, 'warnings': ['model boundary']}
    mapped = PhenologyAdapter().map_success(prediction)
    assert mapped.raw_response == prediction and mapped.confidence is None
    assert mapped.summary['semantic_type'] == 'prediction'
    assert mapped.summary['phenology_dates'] == prediction['phenology_dates']


def test_F_actual_route_selection_delegates_once(monkeypatch, boundaries):
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda *_: [asset('RGB_IMAGE')])
    envelope = env()
    calls = []
    def transport(request, **kwargs):
        calls.append(request.algorithm_key)
        return SimpleNamespace(task_id='accepted-task', external_task_id='native-accepted', result_id=None, status='queued')
    monkeypatch.setattr(routing.algorithm_execution_service, 'create_and_dispatch_task', transport)
    request = req(requested_tool='rgb_fertilization', execution_preference='EXECUTE_IF_READY', execution_freshness='FRESH_REQUIRED', submission=envelope.model_dump())
    response = routing.execute_route(request, current_user=USER, submission_ports=MemoryPorts(facts()))
    assert calls == ['rgb_fertilization']
    assert response.orchestration_decision.submitted and response.execution_status == 'accepted'
    assert response.task_ids == ['accepted-task'] and response.result_ids == []
    assert boundaries['poll'] == 0


def test_D_H_artifact_unreadable_is_reported_without_recomputation(monkeypatch, boundaries):
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda *_: [])
    monkeypatch.setattr(routing.algorithm_registry_store, 'load_results', lambda: {'results': {'r': {'task_id': 't'}}})
    monkeypatch.setattr(routing.algorithm_results_service, 'get_task_result', lambda *args, **kwargs: SimpleNamespace(
        result=SimpleNamespace(id='r', warnings_json=[]), algorithm_id='rgb_fertilization',
        result_files=[SimpleNamespace(status='missing', availability='none')]))
    response = routing.execute_route(AgriculturalRoutingRequest(user_query='查看这个结果', context_snapshot={'result_id': 'r'}), current_user=USER)
    assert response.orchestration_decision.result_readability == 'READABLE'
    assert response.orchestration_decision.artifact_readability == 'UNREADABLE'
    assert 'RESULT_ARTIFACT_UNREADABLE_NO_RECOMPUTE' in response.warnings
    assert not any(boundaries.values())


def test_I_failed_retry_preserves_original_identity(monkeypatch):
    calls = []
    def transport(request, **kwargs):
        calls.append(request.algorithm_key)
        return SimpleNamespace(task_id='failed-' + str(len(calls)), external_task_id=None, result_id=None, status='failed')
    monkeypatch.setattr(routing.algorithm_execution_service, 'create_and_dispatch_task', transport)
    ports = MemoryPorts(facts())
    first = submission.submit(env(), current_user=USER, ports=ports)
    replay = submission.submit(env(), current_user=USER, ports=ports)
    second = submission.submit(env(request_id='retry-2', idempotency_key='retry-2'), current_user=USER, ports=ports)
    assert first == replay and first.task_id == 'failed-1'
    assert second.task_id == 'failed-2' and calls == ['rgb_fertilization', 'rgb_fertilization']


def test_T_sync_mode_cannot_use_async_registry_adapter(boundaries):
    from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
    with pytest.raises(HTTPException) as error:
        real_dispatch(UnifiedAlgorithmTaskRequest(algorithm_key='phenology', inputs={}),
            current_user=USER, required_execution_type='synchronous')
    assert error.value.status_code == 409
    assert not any(boundaries.values())


def test_H_reuse_flows_through_facade_without_dispatch(boundaries):
    ports = MemoryPorts(facts())
    existing = dict(org_id=USER.org_id, authorized_user_id=USER.user_id,
        input_fingerprint=submission.input_fingerprint(ports.value), purpose='rgb_single',
        status='success', artifact_readable=True, result_id='historical-result', task_id='historical-task')
    before = deepcopy(existing)
    ports.find_result = lambda _: existing
    result = submission.submit(env(execution_freshness='REUSE_ALLOWED'), current_user=USER, ports=ports)
    assert result.status == 'reused' and not result.submitted
    assert result.result_id == 'historical-result' and existing == before
    assert not any(boundaries.values())


def test_I_fresh_historical_reference_preserves_original_tool(monkeypatch, boundaries):
    monkeypatch.setattr(routing, '_validate_scope_and_assets', lambda *_: [asset('RGB_IMAGE')])
    stored = {'results': {'old': {'task_id': 'original'}}}
    before = deepcopy(stored)
    monkeypatch.setattr(routing.algorithm_registry_store, 'load_results', lambda: stored)
    monkeypatch.setattr(routing.algorithm_results_service, 'get_task_result', lambda *args, **kwargs: SimpleNamespace(
        result=SimpleNamespace(id='old'), algorithm_id='rgb_fertilization'))
    response = routing.execute_route(AgriculturalRoutingRequest(user_query='重新计算', context_snapshot={'result_id': 'old'},
        execution_preference='EXECUTE_IF_READY'), current_user=USER)
    assert response.orchestration_decision.selected_tool == 'rgb_fertilization'
    assert response.orchestration_decision.fresh_execution_required
    assert response.orchestration_decision.existing_result.result_id == 'old'
    assert response.result_ids == [] and stored == before
    assert response.execution_status == 'submission_required' and not any(boundaries.values())
