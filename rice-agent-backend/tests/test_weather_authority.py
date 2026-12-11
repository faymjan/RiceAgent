"""Isolated governance tests. Presence double is not a provider credential."""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from app.db.models import SourceAuthority, Field, GrowingSeason, User, UserFarmAssignment
from app.db.session import get_session_factory
from app.services import weather_authority_service as weather, weather_credentials, cultivation_contract_service as cultivation
from app.services import algorithm_execution_service as execution, algorithm_registry_service as registry
from app.services.production_submission_ports import qualify, ProductionSubmissionPorts
from app.services import algorithm_submission_service as facade
from app.services.auth_context_service import CurrentUserContext
from app.schemas.weather_authority import WeatherConfirmation, WeatherRevocation
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.schemas.cultivation_contract import CultivationFieldSelection, CultivationExecutionInputs
from tests.test_cultivation_sampling_contract import cultivation_db, _headers, _confirm_planting, _bind, _inputs

USER = CurrentUserContext(user_id='manager',org_id='org_a',role='farm_admin',source='test_header')
PATH = '/api/agent/algorithm-tools/weather-authority/season_a/field_a'
REAL_CREDENTIAL_STATUS = weather_credentials.status


def body(**changes):
    return {**dict(provider='visualcrossing', credential_ref='env:VISUAL_CROSSING_API_KEY',
        coordinate_source='fields.centroid_lat_lon', latitude=31.1, longitude=120.1,
        timezone='provider_location', unit_group='metric', date_policy='sowing_growth_plus_12_days_v1',
        growth_days=160, coverage_start='2026-05-10', coverage_end='2026-11-01',
        source_ref='source:approved-test-weather', source_version='test-v1'), **changes}


def confirm(**changes):
    return weather.confirm('season_a','field_a',WeatherConfirmation(**body(**changes)),USER)


def preflight():
    return cultivation.preflight_cultivation(farm_id='farm_a',season_id='season_a',
        selected_fields=[CultivationFieldSelection(field_id='field_a',effective_sampling_point_id='sample_a_1')],
        cultivation_inputs=CultivationExecutionInputs(**_inputs()),current_user=USER)


def envelope():
    return SubmissionEnvelope(tool='cultivation',mode='cultivation_single',request_id='weather-test',idempotency_key='weather-test',
        scope={'farm_id':'farm_a','season_id':'season_a','fields':[{'field_id':'field_a','effective_sampling_point_id':'sample_a_1'}]},cultivation_inputs=_inputs())


def bound(cultivation_db):
    _confirm_planting(cultivation_db.client)
    assert _bind(cultivation_db.client,'field_a','sample_a_1').status_code == 200


def test_weather_persisted_audit_history_and_revoke(cultivation_db):
    first=confirm(); assert first['ready']
    second=confirm(expected_version=first['expected_version'],source_version='test-v2')
    assert second['current']['version']!=first['current']['version']
    assert second['current']['requested_end']=='2026-10-29'
    with get_session_factory()() as db:
        rows=db.scalars(select(SourceAuthority).where(SourceAuthority.kind=='weather')).all()
        assert len(rows)==2 and sum(r.active_key is not None for r in rows)==1
        assert all(r.confirmed_by=='manager' for r in rows)
        assert 'created_at' in second['current'] and 'updated_at' in second['current']
    final=weather.revoke('season_a','field_a',WeatherRevocation(expected_version=second['expected_version'],reason='credential_revoked'),USER)
    assert not final['ready'] and len(final['history'])==2


def test_weather_cas_rejects_stale_and_concurrent_confirmation(cultivation_db):
    first=confirm()
    def update(version):
        try:return confirm(expected_version=first['expected_version'],source_version=version)['ready']
        except HTTPException as exc:return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes=list(pool.map(update,['left-v2','right-v2']))
    assert sorted(str(x) for x in outcomes)==['409','True']


@pytest.mark.parametrize('change',['coordinate','sowing','scope','confirmer_role','assignment','policy_version','credential','runtime_policy'])
def test_weather_source_or_permission_change_invalidates_durably(cultivation_db,monkeypatch,change):
    first=confirm()
    with get_session_factory()() as db:
        if change=='coordinate':db.get(Field,'field_a').centroid_lat=31.3
        elif change=='sowing':db.get(GrowingSeason,'season_a').sowing_date=date(2026,5,12)
        elif change=='scope':db.get(GrowingSeason,'season_a').field_id='field_b'
        elif change=='confirmer_role':db.get(User,'manager').role='reader'
        elif change=='assignment':db.delete(db.get(UserFarmAssignment,'assign_a'))
        db.commit()
    if change=='policy_version':monkeypatch.setattr(weather,'VERSION','weather-v2')
    if change in {'credential','runtime_policy'}:
        original=weather_credentials.status()
        monkeypatch.setattr(weather_credentials,'status',lambda:{**original,
            'credential_present':change!='credential','runtime_policy_matches':change!='runtime_policy'})
    with get_session_factory()() as db:
        assert weather.resolve(db,USER,db.get(GrowingSeason,'season_a'),db.get(Field,'field_a')) is None
        row=db.get(SourceAuthority,first['expected_version'])
        assert row.active_key is None and row.invalidated_at


def test_reader_read_only_and_foreign_scope_denied(cultivation_db):
    confirm()
    with get_session_factory()() as db:
        db.add(User(id='weather-reader',org_id='org_a',username='weather-reader',role='reader'))
        db.add(UserFarmAssignment(assignment_id='weather-reader-farm',org_id='org_a',user_id='weather-reader',farm_id='farm_a',role_on_farm='viewer'))
        db.commit()
    reader=CurrentUserContext(user_id='weather-reader',org_id='org_a',role='reader',source='test_header')
    assert weather.view('season_a','field_a',reader)['can_confirm'] is False
    with pytest.raises(HTTPException) as error:
        weather.confirm('season_a','field_a',WeatherConfirmation(**body()),reader)
    assert error.value.status_code==403
    foreign=CurrentUserContext(user_id='manager_b',org_id='org_b',role='farm_admin',source='test_header')
    with pytest.raises(HTTPException):weather.view('season_a','field_a',foreign)


@pytest.mark.parametrize('changes',[
    {'provider':'open-meteo'}, {'credential_ref':'raw-not-a-credential'}, {'api_key':'not-a-provider-credential'},
    {'source_ref':'https://provider.test?key=not-a-provider-credential'}, {'unit_group':'us'},
    {'timezone':'arbitrary'}, {'latitude':float('inf')}, {'growth_days':None},
])
def test_reference_only_schema_does_not_echo_or_persist_rejected_input(cultivation_db,changes):
    if changes.get('latitude')==float('inf'):
        from pydantic import ValidationError
        with pytest.raises(ValidationError):WeatherConfirmation(**body(**changes))
        return
    response=cultivation_db.client.put(PATH,headers=_headers(),json=body(**changes))
    assert response.status_code==422
    assert response.json()['detail']=='WEATHER_REFERENCE_ONLY_INVALID_REQUEST'
    assert 'not-a-provider-credential' not in response.text
    with get_session_factory()() as db:
        assert db.scalar(select(SourceAuthority).where(SourceAuthority.kind=='weather')) is None


def test_short_coverage_and_stale_coordinate_rejected(cultivation_db):
    for change,code in [({'coverage_end':'2026-08-01'},422),({'longitude':121},409)]:
        response=cultivation_db.client.put(PATH,headers=_headers(),json=body(**change))
        assert response.status_code==code


def test_missing_credential_blocks_real_facade_zero_tasks(cultivation_db,monkeypatch):
    bound(cultivation_db)
    state=weather_credentials.status()
    monkeypatch.setattr(weather_credentials,'status',lambda:{**state,'credential_present':False})
    view=confirm(); assert not view['ready'] and view['current']
    assert 'BLOCKED_CREDENTIAL_REQUIRED' in view['blocker_codes']
    p=preflight(); assert not p.can_submit
    outcome=facade.submit(envelope(),current_user=USER,ports=ProductionSubmissionPorts(USER))
    assert not outcome.submitted and 'BLOCKED_CREDENTIAL_REQUIRED' in outcome.reason_codes
    assert registry.list_tasks(current_user=USER).total==0


def test_authority_version_changes_fingerprint_and_final_guard(cultivation_db):
    bound(cultivation_db);first=confirm();p=preflight();assert p.can_submit
    q=qualify(envelope(),USER);assert q['ready']
    confirm(expected_version=first['expected_version'],source_version='test-v2')
    assert qualify(envelope(),USER)['input_fingerprint']!=q['input_fingerprint']
    with pytest.raises(HTTPException):
        cultivation.create_cultivation_batch(farm_id='farm_a',season_id='season_a',preflight=p,
            cultivation_inputs=CultivationExecutionInputs(**_inputs()),idempotency_key=None,current_user=USER)
    assert registry.list_tasks(current_user=USER).total==0


def test_unified_direct_cultivation_cannot_bypass_governed_weather(cultivation_db):
    with pytest.raises(HTTPException) as error:
        execution.create_and_dispatch_task(UnifiedAlgorithmTaskRequest(algorithm_key='cultivation',
            farm_id='farm_a',field_id='field_a',season_id='season_a',inputs={}),current_user=USER)
    assert error.value.status_code==409
    assert registry.list_tasks(current_user=USER).total==0


def test_redaction_of_native_error_nested_url_and_metadata(cultivation_db,monkeypatch):
    sentinel='not-a-provider-credential'
    monkeypatch.setenv('VISUAL_CROSSING_API_KEY',sentinel)
    raw={'error':f'provider failed https://provider.invalid?key={sentinel}', 'nested':{'key':sentinel}}
    assert sentinel not in json.dumps(weather_credentials.redact(raw))
    from app.adapters import algorithm_adapters
    monkeypatch.setattr(algorithm_adapters.algorithm_client,'request_json',lambda *a,**k:{'ok':True,'raw':{
        'status':'failed','error_code':'WEATHER_ERROR','error':raw}})
    response=algorithm_adapters.CultivationAdapter().poll('static-only')
    assert sentinel not in json.dumps(response.raw_response)
    with pytest.raises(HTTPException):confirm(source_ref='source:'+sentinel)


def test_environment_reference_requires_explicit_runtime_policy(monkeypatch):
    for name in ['VISUAL_CROSSING_API_KEY','WEATHER_PROVIDER','RICE_WEATHER_CREDENTIAL_VERSION','VISUAL_CROSSING_BASE_URL','VISUAL_CROSSING_UNIT_GROUP','VISUAL_CROSSING_TIMEZONE','WEATHER_COVERAGE_BUFFER_DAYS']:
        monkeypatch.delenv(name,raising=False)
    assert REAL_CREDENTIAL_STATUS()['credential_present'] is False
    # Redaction/presence sentinel only, never a provider request.
    sentinel='not-a-provider-credential'
    monkeypatch.setenv('VISUAL_CROSSING_API_KEY',sentinel)
    assert REAL_CREDENTIAL_STATUS()['runtime_policy_matches'] is False
    monkeypatch.setenv('WEATHER_PROVIDER','visualcrossing')
    monkeypatch.setenv('RICE_WEATHER_CREDENTIAL_VERSION','test-v1')
    status=REAL_CREDENTIAL_STATUS()
    assert status['runtime_policy_matches'] is True
    assert sentinel not in json.dumps(status) and 'hash' not in json.dumps(status)
    monkeypatch.setenv('VISUAL_CROSSING_BASE_URL','https://unapproved.invalid')
    assert REAL_CREDENTIAL_STATUS()['runtime_policy_matches'] is False


def test_real_governed_parent_and_unified_child_capture_weather(cultivation_db,monkeypatch):
    bound(cultivation_db);confirm()
    from app.adapters.algorithm_adapters import algorithm_adapter_registry, AdapterResult
    calls=[]
    adapter=algorithm_adapter_registry.get('cultivation')
    def submit(payload):
        calls.append(payload)
        return AdapterResult(status='queued',external_task_id='static-native-child')
    monkeypatch.setattr(adapter,'submit',submit)
    e=envelope();q=qualify(e,USER)
    e=e.model_copy(update={'expected_input_fingerprint':q['input_fingerprint']})
    result=facade.submit(e,current_user=USER,ports=ProductionSubmissionPorts(USER))
    assert result.submitted and len(calls)==1
    assert calls[0]['weather_authority']['provider']=='visualcrossing'
    assert calls[0]['options']['strict_weather'] is True and calls[0]['growthDays']==160
    assert 'VISUAL_CROSSING_API_KEY' not in calls[0] and 'api_key' not in calls[0]
    assert facade.submit(e,current_user=USER,ports=ProductionSubmissionPorts(USER)).task_id==result.task_id
    child=result.child_tasks[0]
    task=registry.get_task(child['task_id'] if isinstance(child,dict) and 'task_id' in child else child['registry_task_id'],refresh=False,current_user=USER)
    assert task.input_snapshot['weather_authority']['source_version']=='test-v1'


def test_legacy_gateway_cannot_make_weather_provider_call(cultivation_db,monkeypatch):
    from app.services import algorithm_service
    from app.schemas.algorithms import AlgorithmGatewayRequest
    monkeypatch.setattr(algorithm_service.algorithm_client,'start_cultivation_plan',lambda *_:pytest.fail('legacy native bypass'))
    result=algorithm_service.start_cultivation_gateway('legacy',AlgorithmGatewayRequest(inputs={}),org_id='org_a',created_by='manager')
    assert result.status=='input_incomplete' and result.message=='CULTIVATION_GOVERNED_SUBMISSION_REQUIRED'
