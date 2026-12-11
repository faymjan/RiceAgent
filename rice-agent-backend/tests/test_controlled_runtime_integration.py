"""Regressions exposed by isolated native runtime, with no native I/O in CI."""
from types import SimpleNamespace
import pytest
from app.adapters.algorithm_adapters import AdapterResult, algorithm_adapter_registry
from app.services import algorithm_submission_service as facade, algorithm_results_service as results, algorithm_registry_service
from app.schemas.algorithms import UnifiedAlgorithmTaskRequest
from test_slice1b_submission import setup, cultivation_db, envelope, checked, submit, USER


def test_nested_user_range_survives_real_submission_boundary(setup):
    value=envelope()
    value.parameters.update(dose_control_mode='USER_RANGE',min_rate_kg_per_mu=2,max_rate_kg_per_mu=10)
    first=submit(checked(value))
    assert first.status=='accepted' and len(setup.calls)==1
    assert setup.calls[0]['dose_control_mode']=='USER_RANGE'
    assert setup.calls[0]['min_rate_kg_per_mu']==2
    assert setup.calls[0]['max_rate_kg_per_mu']==10
    omitted=UnifiedAlgorithmTaskRequest(algorithm_key='rgb_fertilization',inputs=value.parameters)
    assert 'dose_control_mode' not in omitted.model_fields_set


def test_explicit_conflicting_top_level_range_still_rejected():
    request=UnifiedAlgorithmTaskRequest(algorithm_key='rgb_fertilization',dose_control_mode='AUTO',
        inputs={'dose_control_mode':'USER_RANGE','min_rate_kg_per_mu':2,'max_rate_kg_per_mu':10})
    assert 'dose_control_mode' in request.model_fields_set
    from app.services.algorithm_execution_service import create_and_dispatch_task
    from fastapi import HTTPException
    with pytest.raises(HTTPException,match='dose controls conflict'):
        create_and_dispatch_task(request,current_user=USER)


def test_immediate_native_failure_keeps_identity_without_fabricated_running(setup,monkeypatch):
    monkeypatch.setattr(setup.adapter,'submit',lambda payload:AdapterResult(status='service_unavailable',
        error={'code':'service_unavailable','message':'native admission unavailable'}))
    value=checked(envelope());first=submit(value)
    assert first.task_id and first.status=='outcome_unconfirmed'
    task=algorithm_registry_service.get_task(first.task_id,refresh=False,current_user=USER)
    assert task.status=='service_unavailable'
    assert task.current_status=='FAILED'
    assert submit(value).task_id==first.task_id


def test_cancel_request_survives_poll_without_claiming_terminal_cancel(setup,monkeypatch):
    from app.services.algorithm_execution_service import cancel_task, refresh_task
    monkeypatch.setattr(setup.adapter,'cancel',lambda _:AdapterResult(status='running',raw_response={'cancel_requested':True}))
    monkeypatch.setattr(setup.adapter,'poll',lambda _:AdapterResult(status='running',external_task_id='external-1'))
    value=checked(envelope());first=submit(value)
    assert cancel_task(first.task_id,current_user=USER).status=='running'
    assert refresh_task(first.task_id,current_user=USER).raw_response['cancel_requested'] is True
    assert submit(value).status=='cancellation_requested'
    assert len(setup.calls)==1


@pytest.mark.parametrize(('key','setting'),[('rgb_fertilization','rgb_algorithm_base_url'),
    ('multispectral_fertilization','multispectral_algorithm_base_url'),('cultivation','cultivation_algorithm_base_url')])
def test_canonical_result_keys_use_same_configured_service_as_adapters(monkeypatch,key,setting):
    monkeypatch.setattr(results.settings,setting,'http://127.0.0.1:58099')
    file=SimpleNamespace(download_url='/download/declared.zip')
    task=SimpleNamespace(algorithm_id=key)
    assert results._resolve_remote_url(file,task)=='http://127.0.0.1:58099/download/declared.zip'
    file.download_url='http://untrusted.invalid/download/declared.zip'
    assert results._resolve_remote_url(file,task) is None


def test_rgb_opaque_artifacts_use_declared_promoted_storage_id():
    adapter=algorithm_adapter_registry.get('rgb_fertilization')
    raw={'status':'success','result':{'fertilizer_f_tif':'artifact:fertilizer_rgb.tif',
        'metadata':'artifact:metadata.json','download':{'download_ready':True,'task_basename':'controlled-result'}}}
    mapped=adapter.map_success(raw,external_task_id='test-native')
    assert any(a['public_download_path']=='/download/resources/output/controlled-result/metadata.json' for a in mapped.artifacts)
    raw['result']['download']['task_basename']='../escape'
    mapped=adapter.map_success(raw,external_task_id='test-native')
    assert not any(a.get('public_download_path') for a in mapped.artifacts)


def test_cultivation_parent_replay_partial_failure_and_failed_child_only_retry(cultivation_db,monkeypatch):
    from test_cultivation_sampling_contract import _confirm_planting, _bind, _inputs
    from app.schemas.algorithm_submission import SubmissionEnvelope
    from app.services.production_submission_ports import ProductionSubmissionPorts, qualify
    from app.services import cultivation_contract_service as cultivation
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    for field in ['a','b']:assert _bind(cultivation_db.client,'field_'+field,'sample_'+field+'_1').status_code==200
    calls=[];adapter=algorithm_adapter_registry.get('cultivation')
    def transport(payload):
        calls.append(payload['field_id'])
        return AdapterResult(status='queued',external_task_id=payload['field_id']+'-'+str(len(calls)))
    def poll(native):
        if native=='field_b-2':return AdapterResult(status='external_dependency_unavailable',external_task_id=native,
            error={'code':'WEATHER_ERROR','message':'authorized weather unavailable'})
        return AdapterResult(status='success',external_task_id=native,artifacts=[
            {'artifact_type':'result_json','artifact_role':'EVIDENCE','file_name':native+'.json','public_download_path':'/download/'+native+'.json'}])
    monkeypatch.setattr(adapter,'submit',transport);monkeypatch.setattr(adapter,'poll',poll)
    ports=ProductionSubmissionPorts(USER)
    def value(key,fields):
        request=SubmissionEnvelope(tool='cultivation',mode='cultivation_batch',request_id=key,idempotency_key=key,
            execution_freshness='FRESH_REQUIRED',scope={'farm_id':'farm_a','season_id':'season_a',
            'fields':[{'field_id':'field_'+f,'effective_sampling_point_id':'sample_'+f+'_1'} for f in fields]},cultivation_inputs=_inputs())
        checked=qualify(request,USER);assert checked['ready'] and checked['input_fingerprint']
        return request.model_copy(update={'expected_input_fingerprint':checked['input_fingerprint']})
    request=value('batch-one',['a','b']);first=facade.submit(request,current_user=USER,ports=ports)
    replay=facade.submit(request,current_user=USER,ports=ports)
    assert replay.task_id==first.task_id and replay.external_task_id is None and len(calls)==2
    finished=cultivation.get_cultivation_batch(first.task_id,current_user=USER)
    assert finished.status=='partial_success'
    assert {c.status for c in finished.child_tasks}=={'success','failed'}
    assert finished.child_tasks[0].result_id and finished.child_tasks[1].result_id is None
    replay=facade.submit(request,current_user=USER,ports=ports)
    assert replay.status=='partial_success' and replay.task_id==first.task_id
    assert replay.child_tasks[0]['result_id']==finished.child_tasks[0].result_id
    retried=facade.submit(value('failed-b-only',['b']),current_user=USER,ports=ports)
    assert retried.task_id!=first.task_id
    assert cultivation.get_cultivation_batch(retried.task_id,current_user=USER).status=='success'
    assert calls==['field_a','field_b','field_b']
