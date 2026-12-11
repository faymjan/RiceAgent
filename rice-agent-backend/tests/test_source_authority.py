from __future__ import annotations
import hashlib
import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect, select
from app.db.models import GrowingSeason, SourceAuthority, User, UserFarmAssignment
from app.db.session import get_session_factory
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.schemas.source_authority import BandConfirmation, PlantingConfirmation, AuthorityRevocation
from app.services import source_authority_service as authority, imagery_service
from app.services.auth_context_service import CurrentUserContext
from app.services.production_submission_ports import qualify
from tests.test_cultivation_sampling_contract import cultivation_db, _headers

USER = CurrentUserContext(user_id='manager', org_id='org_a', role='farm_admin', source='test_header')
BASE = dict(source_ref='explicit authorized test source', source_version='source-v1')
PARAMS = dict(fertilizer_type='custom', nitrogen_percent=46, Ns=100, DAT=30, levels=3,
              crop_variety='japonica', dose_control_mode='AUTO')


def planting(value='直播', expected_version=None):
    return PlantingConfirmation(**BASE, business_value=value, expected_version=expected_version)


def raster(path, count=4):
    with rasterio.open(path, 'w', driver='GTiff', height=16, width=16, count=count,
        dtype='uint16', crs='EPSG:32650', transform=from_origin(400000,3400000,1,1)) as image:
        for index in range(1,count+1): image.write(np.full((16,16),index*100,dtype='uint16'),index)


@pytest.fixture()
def asset(cultivation_db, tmp_path):
    # Real local synthetic raster and real isolated imagery registry.
    path=tmp_path/'m3m.tif';raster(path)
    raw=dict(asset_id='authority-m3m',org_id='org_a',farm_id='farm_a',field_id='field_a',season_id='season_a',
        asset_name='synthetic multispectral',capture_date='2026-08-01',sensor_type='multispectral_uav',
        asset_type='UAV_MULTISPECTRAL_ORTHOMOSAIC',source_type='REGISTERED_TEST',provenance_status='CONFIRMED',
        source_origin_status='REGISTERED',modality_confirmed=True,multispectral_composite=True,
        file_size=path.stat().st_size,file_hash=hashlib.sha256(path.read_bytes()).hexdigest(),storage_path=str(path),
        crs='EPSG:32650',bbox={'minx':400000,'miny':3399984,'maxx':400016,'maxy':3400000},
        created_at='2026-08-01',updated_at='2026-08-01',band_info={'count':4})
    data=imagery_service._load_index();data['assets'][raw['asset_id']]=raw;imagery_service._save_index(data)
    return raw


def bands(asset, expected_version=None, **changes):
    return BandConfirmation(**{**BASE,'asset_hash':asset['file_hash'],
        'roles':{'R':1,'G':2,'RE':3,'NIR':4},'expected_version':expected_version,**changes})


def m3m_envelope():
    return SubmissionEnvelope(tool='multispectral_fertilization',mode='m3m_multiband',request_id='authority-request',
        idempotency_key='authority-key',assets=[{'asset_id':'authority-m3m','role':'image'}],parameters=PARAMS)


@pytest.mark.parametrize(('business','canonical'), [('直播','direct'),('机插','transplant')])
def test_planting_explicit_mapping_and_original_lineage(cultivation_db,business,canonical):
    result=authority.confirm('planting','season_a',planting(business),USER)
    assert result['ready'] and result['current']['canonical_value']==canonical
    assert result['current']['previous_business_value']=='mechanical_transplanting'
    with get_session_factory()() as db:
        assert db.get(GrowingSeason,'season_a').cultivation_method==business
        assert db.scalar(select(SourceAuthority)).confirmed_by=='manager'


@pytest.mark.parametrize('value',[None,'mechanical_transplanting','direct','transplant','某直播田','单季稻'])
def test_unconfirmed_unknown_or_null_never_inferred(cultivation_db,value):
    with get_session_factory()() as db:
        season=db.get(GrowingSeason,'season_a');season.cultivation_method=value;db.commit()
    assert not authority.view('planting','season_a',USER)['ready']


def test_mapping_protocol_change_invalidates_old_confirmation(cultivation_db,monkeypatch):
    authority.confirm('planting','season_a',planting(),USER)
    monkeypatch.setattr(authority,'PLANTING_MAPPING_VERSION','planting-method-v2')
    view=authority.view('planting','season_a',USER)
    assert not view['ready'] and view['history'][0]['invalidated_at']


def test_unauthorized_role_and_forged_role_denied(cultivation_db):
    with get_session_factory()() as db:
        db.add(User(id='viewer',org_id='org_a',username='viewer',role='user'));db.commit()
    for role in ['user','farm_admin']:
        user=USER.model_copy(update={'user_id':'viewer','role':role})
        with pytest.raises(HTTPException) as exc:authority.confirm('planting','season_a',planting(),user)
        assert exc.value.status_code==403
    with pytest.raises(HTTPException):authority.confirm('planting','season_other',planting(),USER)
    assert authority.view('planting','season_a',USER)['history']==[]


def test_http_authority_is_authenticated_and_scoped(cultivation_db):
    response=cultivation_db.client.put('/api/agent/algorithm-tools/authority/planting/season_a',
        headers=_headers(),json=planting().model_dump())
    assert response.status_code==200,response.text
    assert response.json()['current']['canonical_value']=='direct'
    denied=cultivation_db.client.put('/api/agent/algorithm-tools/authority/planting/season_other',
        headers=_headers(),json=planting().model_dump())
    assert denied.status_code==403


def test_m3m_authorized_confirmation_survives_new_session_and_changes_fingerprint(asset):
    assert not qualify(m3m_envelope(),USER)['ready']
    first=authority.confirm('m3m',asset['asset_id'],bands(asset),USER)
    before=qualify(m3m_envelope(),USER);assert before['ready'],before
    assert authority.view('m3m',asset['asset_id'],USER)['current']['version']==first['current']['version']
    second=authority.confirm('m3m',asset['asset_id'],bands(asset,first['current']['version'],
        roles={'R':2,'G':1,'RE':3,'NIR':4}),USER)
    after=qualify(m3m_envelope(),USER);assert after['ready']
    assert before['input_fingerprint']!=after['input_fingerprint']
    assert len(second['history'])==2 and second['history'][1]['invalidation_reason']=='SUPERSEDED_BY_AUTHORIZED_CONFIRMATION'


@pytest.mark.parametrize('change',['file','file_hash','band_count','band_info','updated_at','boundary_path','bbox','source_type','source_version','confirmer_role','assignment','revoke'])
def test_m3m_invalidation_is_durable_and_old_eligibility_unusable(asset,change):
    result=authority.confirm('m3m',asset['asset_id'],bands(asset),USER)
    old=qualify(m3m_envelope(),USER);assert old['ready']
    if change in {'file','band_count'}:
        if change=='file':Path(asset['storage_path']).write_bytes(b'changed')
        else:raster(Path(asset['storage_path']),5)
    elif change in {'confirmer_role','assignment'}:
        with get_session_factory()() as db:
            if change=='confirmer_role':db.get(User,'manager').role='user'
            else:db.get(UserFarmAssignment,'assign_a').is_active=False
            db.commit()
    elif change=='revoke':
        authority.revoke('m3m',asset['asset_id'],AuthorityRevocation(expected_version=result['current']['version'],reason='source approval withdrawn'),USER)
    elif change=='source_version':
        revised=authority.confirm('m3m',asset['asset_id'],bands(asset,result['current']['version'],source_version='source-v2'),USER)
        assert revised['ready'] and qualify(m3m_envelope(),USER)['input_fingerprint']!=old['input_fingerprint']
        return
    else:
        data=imagery_service._load_index();item=data['assets'][asset['asset_id']]
        item[change]={'band_info':{'count':5},'bbox':{'minx':1,'miny':2,'maxx':3,'maxy':4},
            'file_hash':'0'*64,'boundary_path':'changed-file-set','updated_at':'changed-version','source_type':'changed-source'}[change]
        imagery_service._save_index(data)
    # Inspect through the confirmed identity; a revoked assignee has no view access,
    # but server revalidation must still retire the old authority record.
    with get_session_factory()() as db:
        assert authority.resolve(db,USER,'m3m',imagery_service.get_asset(asset['asset_id'])) is None
        row=db.get(SourceAuthority,result['current']['version'])
        assert row.invalidated_at and row.invalidation_reason and row.active_key is None


def test_stale_and_parallel_confirmation_conflict_without_losing_audit(asset):
    initial=authority.confirm('m3m',asset['asset_id'],bands(asset),USER)
    request=bands(asset,initial['current']['version'])
    def run():
        try:authority.confirm('m3m',asset['asset_id'],request,USER);return 200
        except HTTPException as exc:return exc.status_code
    with ThreadPoolExecutor(max_workers=2) as pool:statuses=list(pool.map(lambda _:run(),range(2)))
    assert sorted(statuses)==[200,409]
    assert len(authority.view('m3m',asset['asset_id'],USER)['history'])==2


def test_confirmed_mapping_reaches_unified_executor_and_result_registry(asset,monkeypatch):
    from app.adapters.algorithm_adapters import algorithm_adapter_registry, AdapterResult
    from app.adapters import algorithm_registry_store
    from app.services import algorithm_submission_service, algorithm_execution_service
    from app.services.production_submission_ports import ProductionSubmissionPorts
    authority.confirm('m3m',asset['asset_id'],bands(asset,roles={'R':2,'G':1,'RE':3,'NIR':4}),USER)
    value=m3m_envelope();checked=qualify(value,USER)
    value=value.model_copy(update={'expected_input_fingerprint':checked['input_fingerprint']})
    calls=[];adapter=algorithm_adapter_registry.get(value.tool)
    def transport(payload):
        calls.append(payload)
        assert not adapter.validate_request(payload)
        return AdapterResult(status='queued',external_task_id='unit-native-m3m')
    monkeypatch.setattr(adapter,'submit',transport)
    monkeypatch.setattr(adapter,'poll',lambda _:AdapterResult(status='success',external_task_id='unit-native-m3m',
        artifacts=[{'artifact_type':'result_zip','artifact_role':'EVIDENCE','file_name':'result.zip',
                    'public_download_path':'/download/result.zip'}]))
    ports=ProductionSubmissionPorts(USER)
    first=algorithm_submission_service.submit(value,current_user=USER,ports=ports)
    assert first.status=='accepted' and first.task_id
    assert calls[0]['band_order']=='G,R,RE,NIR'
    assert calls[0]['_asset_metadata']['mapping_authority']['confirmed_by']=='manager'
    assert algorithm_submission_service.submit(value,current_user=USER,ports=ports).task_id==first.task_id
    assert len(calls)==1
    finished=algorithm_execution_service.refresh_task(first.task_id,current_user=USER)
    assert finished.status=='success' and finished.result_id
    assert algorithm_registry_store.load_results()['results'][finished.result_id]['task_id']==first.task_id
    assert len(algorithm_registry_store.load_result_files()['result_files'])==1


def test_migration_roundtrip_and_nonempty_audit_guard(tmp_path):
    spec=importlib.util.spec_from_file_location('authority_migration',Path('migrations/versions/0014_source_authority.py'))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    engine=create_engine('sqlite:///'+str(tmp_path/'migration.sqlite'))
    with engine.begin() as connection:
        module.op=Operations(MigrationContext.configure(connection));module.upgrade()
        assert 'source_authorities' in inspect(connection).get_table_names()
        module.downgrade();module.upgrade()
        from app.db.models import utc_now
        connection.execute(SourceAuthority.__table__.insert().values(version='v',org_id='o',kind='m3m',resource_id='a',
            source_fingerprint='f',source_ref='source',source_version='1',payload_json='{}',confirmed_by='u',
            confirmer_role='farm_admin',confirmed_at=utc_now()))
        with pytest.raises(RuntimeError,match='audit'):module.downgrade()
