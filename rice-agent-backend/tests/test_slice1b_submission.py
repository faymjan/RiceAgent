"""Temporary DB + real authorization/ledger/registry/unified executor.
Only asset storage read and downstream transport use synthetic inputs.
"""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from dataclasses import replace
import hashlib
import importlib.util
from pathlib import Path
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, select
from alembic.migration import MigrationContext
from alembic.operations import Operations
from app.db.models import AlgorithmSubmission
from app.db.session import get_session_factory
from app.adapters.algorithm_adapters import AdapterResult, algorithm_adapter_registry
from app.adapters import algorithm_registry_store
from app.services import algorithm_submission_service as facade, imagery_service, algorithm_execution_service
from app.services.production_submission_ports import ProductionSubmissionPorts, qualify
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.schemas.imagery import ImageryAssetResponse
from test_cultivation_sampling_contract import cultivation_db, _headers, _inputs
from test_slice1a_governed import USER

PARAMS = dict(fertilizer_type='custom',nitrogen_percent=46,Ns=100,DAT=30,levels=3,
    classification_mode='kmeans',crop_variety='japonica',veg_index_mode='exg',x_mode='rb',pnc_scale=10,dose_control_mode='AUTO')

@pytest.fixture
def setup(cultivation_db,tmp_path,monkeypatch):
    path=tmp_path/'authorized.tif'; path.write_bytes(b'TEST ONLY registered asset transport fixture')
    asset=ImageryAssetResponse(org_id='org_a',asset_id='rgb-authorized',farm_id='farm_a',field_id='field_a',season_id='season_a',
        asset_name='Authorized test orthomosaic',capture_date='2026-06-01',asset_type='UAV_RGB_ORTHOMOSAIC',
        source_type='uav',provenance_status='CONFIRMED',source_origin_status='REGISTERED',modality_confirmed=True,multispectral_composite=False,
        file_size=path.stat().st_size,file_hash=hashlib.sha256(path.read_bytes()).hexdigest(),storage_path=str(path),
        crs='EPSG:4326',bbox={'minx':119,'miny':33,'maxx':119.1,'maxy':33.1},created_at='2026-06-01',updated_at='2026-06-01')
    monkeypatch.setattr(imagery_service,'get_asset',lambda _:asset)
    calls=[]
    adapter=algorithm_adapter_registry.get('rgb_fertilization')
    def transport(payload):
        calls.append(payload)
        return AdapterResult(status='queued',external_task_id='external-'+str(len(calls)))
    monkeypatch.setattr(adapter,'submit',transport)
    monkeypatch.setattr(adapter,'poll',lambda _:pytest.fail('submission must never poll'))
    return SimpleNamespace(asset=asset,calls=calls,adapter=adapter,client=cultivation_db.client)

def envelope(**changes):
    return SubmissionEnvelope(tool='rgb_fertilization',mode='rgb_single',request_id=changes.pop('request_id','request-1'),
        idempotency_key=changes.pop('idempotency_key','key-1'),assets=[{'asset_id':'rgb-authorized','role':'image'}],
        parameters=dict(PARAMS),parameter_source_ref='explicit-user-input',**changes)

def checked(value):
    q=qualify(value,USER)
    assert q['ready'],q
    return value.model_copy(update={'expected_input_fingerprint':q['input_fingerprint']})

def submit(value): return facade.submit(value,current_user=USER,ports=ProductionSubmissionPorts(USER))

def test_real_http_resolver_ledger_and_single_dispatch(setup):
    value=checked(envelope())
    response=setup.client.post('/api/agent/algorithm-tools/submissions',headers=_headers(),json=value.model_dump(mode='json'))
    assert response.status_code==200,response.text
    first=response.json(); assert first['status']=='accepted' and first['submitted']
    second=submit(value)
    assert second.task_id==first['task_id'] and len(setup.calls)==1
    assert setup.calls[0]['Ns']==100 and setup.calls[0]['nitrogen_percent']==46
    with get_session_factory()() as db:
        row=db.scalar(select(AlgorithmSubmission))
        assert row.task_id==first['task_id'] and row.request_id=='request-1'

def test_parallel_same_key_has_one_reservation_and_dispatch(setup,monkeypatch):
    entered,release=Event(),Event()
    def transport(payload):
        setup.calls.append(payload); entered.set(); assert release.wait(10)
        return AdapterResult(status='queued',external_task_id='parallel-native')
    monkeypatch.setattr(setup.adapter,'submit',transport)
    value=checked(envelope())
    with ThreadPoolExecutor(max_workers=2) as pool:
        first=pool.submit(submit,value); assert entered.wait(10)
        other=pool.submit(submit,value).result(10)
        assert other.status=='outcome_unconfirmed'
        release.set(); accepted=first.result(10)
    assert len(setup.calls)==1 and submit(value).task_id==accepted.task_id

def test_unknown_survives_new_ports_and_new_key_cannot_bypass(setup,monkeypatch):
    def lost(payload): setup.calls.append(payload); raise TimeoutError('after send')
    monkeypatch.setattr(setup.adapter,'submit',lost)
    value=checked(envelope())
    assert submit(value).status=='outcome_unconfirmed'
    recovered=submit(value)
    assert recovered.status=='outcome_unconfirmed' and recovered.task_id
    fresh=checked(envelope(request_id='new-request',idempotency_key='new-key',execution_freshness='FRESH_REQUIRED'))
    assert submit(fresh).status=='outcome_unconfirmed'
    assert len(setup.calls)==1
    with pytest.raises(HTTPException): algorithm_execution_service.cancel_task(recovered.task_id,current_user=USER)

def test_key_conflict_fresh_identity_and_stale_fingerprint(setup):
    first=submit(checked(envelope()))
    changed=envelope().model_copy(update={'parameters':{**PARAMS,'Ns':120}})
    with pytest.raises(HTTPException) as error: submit(checked(changed))
    assert error.value.status_code==409
    fresh=submit(checked(envelope(request_id='request-2',idempotency_key='key-2',execution_freshness='FRESH_REQUIRED')))
    assert fresh.task_id!=first.task_id and len(setup.calls)==2
    stale=checked(envelope(request_id='request-3',idempotency_key='key-3'))
    stale=stale.model_copy(update={'parameters':{**PARAMS,'Ns':130}})
    assert submit(stale).reason_codes==['INPUT_CHANGED_RECONFIRM']
    assert len(setup.calls)==2

def test_server_asset_authority_mapping_and_content_change(setup):
    value=envelope()
    setup.asset.org_id='other-org'
    with pytest.raises(HTTPException): qualify(value,USER)
    setup.asset.org_id='org_a'
    setup.asset.band_info={'red':1,'green':2,'rededge':3,'nir':4,'status':'VERIFIED','confirmed_by':'client','version':'fake'}
    m3m=value.model_copy(update={'tool':'multispectral_fertilization','mode':'m3m_multiband'})
    assert 'BAND_MAPPING_AUTHORITY_REQUIRED' in qualify(m3m,USER)['reason_codes']
    Path(setup.asset.storage_path).write_bytes(b'changed')
    assert 'ASSET_CONTENT_CHANGED' in qualify(value,USER)['reason_codes']
    assert setup.calls==[]

def test_production_cultivation_missing_binding_zero_children(setup):
    value=SubmissionEnvelope(tool='cultivation',mode='cultivation_batch',request_id='cult-1',idempotency_key='cult-key',
        scope={'farm_id':'farm_a','season_id':'season_a','fields':[{'field_id':'field_a'}]},cultivation_inputs=_inputs())
    q=qualify(value,USER)
    assert not q['ready'] and 'PLANTING_SYSTEM_MAPPING_UNRESOLVED' in q['reason_codes']
    assert submit(value).status=='blocked' and not algorithm_registry_store.load_tasks()['tasks']

def test_migration_upgrade_downgrade_on_disposable_sqlite(tmp_path):
    spec=importlib.util.spec_from_file_location('migration',Path('migrations/versions/0013_algorithm_submissions.py'))
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    engine=create_engine('sqlite:///'+str(tmp_path/'migration.sqlite'))
    with engine.begin() as connection:
        module.op=Operations(MigrationContext.configure(connection))
        module.upgrade(); assert 'algorithm_submissions' in inspect(connection).get_table_names()
        assert len(inspect(connection).get_unique_constraints('algorithm_submissions'))==3
        module.downgrade(); assert 'algorithm_submissions' not in inspect(connection).get_table_names()
    engine.dispose()


def test_final_authority_change_before_dispatch_creates_zero_tasks(setup, monkeypatch):
    value=checked(envelope())
    ports=ProductionSubmissionPorts(USER)
    original=ports.resolve
    resolutions=[]
    def changing(value,user):
        resolutions.append(True)
        if len(resolutions)==2: setup.asset.crs='invalid CRS'
        return original(value,user)
    monkeypatch.setattr(ports,'resolve',changing)
    result=facade.submit(value,current_user=USER,ports=ports)
    assert result.status=='blocked' and not setup.calls
    assert not algorithm_registry_store.load_tasks()['tasks']


def test_reconciliation_keeps_cancel_request_separate_from_cancelled(setup):
    from app.services import algorithm_registry_service as registry
    value=checked(envelope()); first=submit(value)
    registry.update_task_status(first.task_id,status='running')
    assert submit(value).status=='running'
    registry.update_task_status(first.task_id,status='running',raw_response={'cancel_requested':True})
    requested=submit(value)
    assert requested.status=='cancellation_requested'
    assert 'request_cancel' not in requested.lifecycle.available_actions
    registry.update_task_status(first.task_id,status='cancelled',raw_response={'cancel_requested':True})
    assert submit(value).status=='cancelled'
    assert len(setup.calls)==1


def test_exact_reuse_requires_readable_artifact_and_rechecks_replay(setup,tmp_path,monkeypatch):
    from app.services import algorithm_registry_service as registry
    from app.core.config import settings
    from app.schemas.algorithm_registry import AlgorithmResultRecord, AlgorithmResultFileRecord
    first=submit(checked(envelope()))
    registry.update_task_status(first.task_id,status='running')
    registry.update_task_status(first.task_id,status='success')
    observed=submit(checked(envelope()))
    assert observed.status=='success' and observed.result_id is None
    artifact=tmp_path/'result.json';artifact.write_text('{}')
    monkeypatch.setattr(settings,'algorithm_result_artifact_root',str(tmp_path))
    result=AlgorithmResultRecord(id='result-safe',task_id=first.task_id,algorithm_id='rgb-fertilizer',created_at='2026-09-15',updated_at='2026-09-15',scientific_validity='VALID')
    file=AlgorithmResultFileRecord(id='file-safe',task_id=first.task_id,result_id=result.id,file_type='json',file_name='result.json',storage_path=str(artifact),checksum=hashlib.sha256(artifact.read_bytes()).hexdigest(),created_at='2026-09-15')
    algorithm_registry_store.save_results({'results':{result.id:result.model_dump(mode='json')}})
    algorithm_registry_store.save_result_files({'result_files':{file.id:file.model_dump(mode='json')}})
    reuse=checked(envelope(request_id='reuse',idempotency_key='reuse'))
    assert submit(reuse).status=='reused'
    assert submit(reuse).result_id=='result-safe' and len(setup.calls)==1
    artifact.write_text('changed after approval')
    assert submit(reuse).reason_codes==['REUSED_ARTIFACT_UNAVAILABLE']
    fresh=checked(envelope(request_id='fresh',idempotency_key='fresh',execution_freshness='FRESH_REQUIRED',previous_result_id='result-safe'))
    assert submit(fresh).task_id!=first.task_id and len(setup.calls)==2


def test_stale_reconciler_cannot_overwrite_confirmed_outcome(setup):
    from app.schemas.algorithm_submission import SubmissionOutcome
    first=submit(checked(envelope()))
    ports=ProductionSubmissionPorts(USER)
    with get_session_factory()() as stale, get_session_factory()() as owner:
        old=stale.scalar(select(AlgorithmSubmission))
        current=owner.scalar(select(AlgorithmSubmission))
        succeeded=first.model_copy(update={'status':'success'})
        ports._persist_outcome(owner,current,succeeded)
        downgraded=ports._persist_outcome(stale,old,first.model_copy(update={'status':'outcome_unconfirmed'}))
        assert downgraded.status=='success'
