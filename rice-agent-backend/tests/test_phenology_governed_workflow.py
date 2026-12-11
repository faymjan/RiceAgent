from datetime import date
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from app.db.models import GrowingSeason, SourceAuthority
from app.db.session import get_session_factory
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.services import phenology_workflow_service as workflow, phenology_parameter_authority_service as authority
from app.services import algorithm_submission_service as submissions
from app.services.production_submission_ports import qualify, ProductionSubmissionPorts
from test_phenology_parameter_reuse import source
from scripts.run_phenology_governed import setup


@pytest.fixture
def governed(source, tmp_path, monkeypatch):
    from app.core.config import settings
    from app.db.session import reset_engine
    # setup targets only a new disposable DB. Restore settings after each test.
    original = settings.model_dump()
    user, version = setup(tmp_path, source)
    yield user, version, source
    reset_engine()
    for key, value in original.items(): setattr(settings, key, value)


def envelope(version=None, **changes):
    return SubmissionEnvelope(tool='phenology', mode=changes.pop('mode', 'phenology_async'),
        request_id='test', idempotency_key='test', parameter_source_ref=version,
        scope={'farm_id':'controlled-farm', 'season_id':'controlled-season',
               'fields':[{'field_id':'controlled-field'}]}, **changes)


def test_reuses_weather_and_model_authority_with_exact_order(governed):
    user, version, repository = governed
    before = qualify(envelope(version), user)
    again = qualify(envelope(version), user)
    assert before == again and before['ready']
    assert before['phenology']['production_ready'] == authority.PRODUCTION_BLOCKER
    assert before['phenology']['weather']['day_count'] == 15
    facts = ProductionSubmissionPorts(user).resolve(envelope(version), user)
    assert facts.native_inputs == authority.recover(repository)['request']
    assert [p['name'] for p in before['phenology']['parameter_set']['ordered_parameters']] == [p[0] for p in authority.SEMANTICS]


@pytest.mark.parametrize('mode', ['phenology_sync', 'phenology_async'])
def test_production_stays_blocked(governed, monkeypatch, mode):
    user, version, _ = governed
    monkeypatch.setattr(authority.settings, 'rice_agent_environment', 'production')
    q = qualify(envelope(version, mode=mode), user)
    assert not q['ready'] and authority.PRODUCTION_BLOCKER in q['reason_codes']


@pytest.mark.parametrize('method,sowing,transplant,code', [
    ('直播', None, None, 'SOWING_DATE_REQUIRED'),
    ('直播', date(2026,6,1), date(2026,6,2), 'DIRECT_TRANSPLANT_DATE_FORBIDDEN'),
    ('机插', date(2026,6,1), None, 'TRANSPLANT_DATE_REQUIRED'),
    ('机插', date(2026,6,2), date(2026,6,1), 'TRANSPLANT_DATE_REQUIRED'),
    ('season-name-direct', date(2026,6,1), None, 'PLANTING_SYSTEM_MAPPING_UNRESOLVED')])
def test_date_rules(method, sowing, transplant, code):
    season = SimpleNamespace(cultivation_method=method, sowing_date=sowing, transplanting_date=transplant)
    with pytest.raises(authority.ParameterAuthorityError, match=code):
        workflow.dates_for(season, {'canonical_value':workflow.audit.PLANTING_MAPPING.get(method)})


def test_transplant_dates_are_not_filled_or_inferred():
    season = SimpleNamespace(cultivation_method='机插', sowing_date=date(2026,6,1), transplanting_date=date(2026,6,5))
    assert workflow.dates_for(season, {'canonical_value':'transplant'}) == ('transplant', {'sowing_date':'2026-06-01', 'transplanting_date':'2026-06-05'})


@pytest.mark.parametrize('mutation', ['fixture', 'order', 'revoke', 'weather', 'date'])
def test_changed_or_revoked_authority_blocks_before_reservation(governed, mutation):
    user, version, repository = governed
    value = envelope(version)
    q = qualify(value, user)
    value.expected_input_fingerprint = q['input_fingerprint']
    with get_session_factory()() as db:
        if mutation == 'fixture':
            path = repository / authority.recover(repository)['authority']['source_ref']
            path.write_text(path.read_text(encoding='utf-8') + ' ', encoding='utf-8')
        elif mutation == 'revoke': authority.revoke(db, version)
        elif mutation == 'order':
            row = db.get(SourceAuthority, version); payload=json.loads(row.payload_json)
            payload['ordered_parameters'].reverse(); row.payload_json=json.dumps(payload)
        elif mutation == 'date': db.get(GrowingSeason, 'controlled-season').sowing_date=date(2026,6,2)
        else:
            row=workflow.audit._active(db, user.org_id, workflow.WEATHER_KIND, workflow.audit.digest(['controlled-season','controlled-field']))
            payload=json.loads(row.payload_json); payload['unit']='degF'; row.payload_json=json.dumps(payload)
        db.commit()
    result = submissions.submit(value, current_user=user, ports=ProductionSubmissionPorts(user))
    assert result.status == 'blocked'
    from app.adapters import algorithm_registry_store
    assert not algorithm_registry_store.load_tasks()['tasks']


def test_client_numbers_and_cross_tool_chain_cannot_authorize(governed):
    user, version, repository = governed
    for value in [envelope(version, parameters=authority.recover(repository)['request']),
                  envelope(version, upstream_result_ids=['other-tool-result'])]:
        assert submissions.submit(value, current_user=user, ports=ProductionSubmissionPorts(user)).status == 'blocked'


def test_unified_route_cannot_bypass_submission(governed):
    from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
    from app.services.algorithm_execution_service import create_and_dispatch_task
    user, _, repository = governed
    with pytest.raises(HTTPException, match='PHENOLOGY_GOVERNED_SUBMISSION_REQUIRED'):
        create_and_dispatch_task(UnifiedAlgorithmTaskRequest(algorithm_key='phenology', farm_id='controlled-farm',
            field_id='controlled-field', season_id='controlled-season', inputs=authority.recover(repository)['request']), current_user=user)


@pytest.mark.parametrize('change,code', [('unequal','WEATHER_ARRAYS_INCOMPLETE'), ('gap','WEATHER_DATES_NOT_CONTIGUOUS'), ('temperature','WEATHER_TEMPERATURE_INVALID')])
def test_weather_arrays_are_validated(source, change, code):
    request=authority.recover(source)['request']
    if change=='unequal': request['weather']['tmax'].pop()
    elif change=='gap': request['weather']['dates'][1]='2026-06-04'
    else: request['weather']['tmin'][0]=100
    with pytest.raises(authority.ParameterAuthorityError, match=code): workflow.weather_snapshot(request)


@pytest.mark.parametrize('change', ['commit', 'dirty', 'entrypoint', 'cwd'])
def test_native_identity_drift_blocks_transport(governed, monkeypatch, change):
    import hashlib
    from app.adapters.algorithm_adapters import PhenologyAdapter
    _, _, repository = governed
    expected = authority.recover(repository)['authority']
    entrypoint = repository / 'rice_phenology_algorithm/main.py'
    manifest = {'source_commit':expected['source_version'], 'source_worktree_dirty':False,
                'entrypoint_sha256':hashlib.sha256(entrypoint.read_bytes()).hexdigest(),
                'process_cwd':str(entrypoint.parent)}
    manifest[{'commit':'source_commit','dirty':'source_worktree_dirty','entrypoint':'entrypoint_sha256','cwd':'process_cwd'}[change]] = True if change=='dirty' else 'changed'
    adapter=PhenologyAdapter()
    monkeypatch.setattr(adapter, '_manifest', lambda:manifest)
    monkeypatch.setattr(adapter, '_execute', lambda *_:pytest.fail('identity drift must not execute'))
    assert adapter.execute(authority.recover(repository)['request']).error['code'] == 'PHENOLOGY_RUNTIME_SOURCE_IDENTITY_MISMATCH'


def test_async_never_silently_falls_back_to_sync(governed, monkeypatch):
    from app.adapters.algorithm_adapters import PhenologyAdapter
    _, _, repository = governed
    adapter=PhenologyAdapter()
    monkeypatch.setattr(adapter, 'runtime_preflight', lambda:({},None))
    monkeypatch.setattr(adapter, '_execute', lambda *_:pytest.fail('no sync fallback'))
    assert adapter.submit(authority.recover(repository)['request']).error['code']=='PHENOLOGY_ASYNC_ROUTE_REQUIRED'
