"""Facade -> real cultivation preflight -> real governed batch; synthetic DB only."""
from dataclasses import replace
import pytest
from fastapi import HTTPException
from test_cultivation_sampling_contract import cultivation_db, _confirm_planting, _bind, _inputs, _headers, _install_success_dispatch
from test_slice1a_contract import MemoryPorts
from app.adapters import algorithm_registry_store
from app.db.models import SoilSamplePoint
from app.schemas.algorithm_submission import SubmissionEnvelope
from app.services import algorithm_submission_service as submission, cultivation_contract_service as governed
from app.services.auth_context_service import CurrentUserContext

USER = CurrentUserContext(org_id='org_a', user_id='manager', role='farm_admin', source='headers')

@pytest.fixture(autouse=True)
def registry_measurement(cultivation_db, request):
    before = len(algorithm_registry_store.load_tasks()['tasks'])
    yield
    after = len(algorithm_registry_store.load_tasks()['tasks'])
    request.node.user_properties.extend([('registry_tasks_before', before), ('registry_tasks_after', after)])

def envelope(fields=None):
    return SubmissionEnvelope(tool='cultivation', mode='cultivation_batch', request_id='fresh-1', idempotency_key='key-1',
        execution_freshness='FRESH_REQUIRED', scope={'farm_id': 'farm_a', 'season_id': 'season_a',
        'fields': fields or [{'field_id': 'field_a', 'effective_sampling_point_id': 'sample_a_1'}]}, cultivation_inputs=_inputs())

def preflight(value):
    return governed.preflight_cultivation(farm_id=value.scope.farm_id, season_id=value.scope.season_id,
        selected_fields=value.scope.fields, cultivation_inputs=value.cultivation_inputs, current_user=USER)

def trusted(value):
    checked = preflight(value)
    return submission.AuthorizedInputs(org_id=USER.org_id, user_id=USER.user_id, tool='cultivation', mode='cultivation_batch',
        algorithm_version='fixture', assets=[], scope=value.scope.model_dump(), parameters=value.cultivation_inputs.model_dump(),
        source_versions={'planting_system_mapping': 'TEST_AUTHORITY_ONLY_NOT_PRODUCTION', 'binding': 'fixture-v1'},
        native_inputs={'field_payloads': {item.field_id: item.algorithm_input_snapshot for item in checked.fields}}, executable=True)

def test_N_facade_zero_for_missing_binding_or_soil_or_shared_input(cultivation_db):
    value = envelope()
    result = submission.submit(value, current_user=USER)
    assert result.status == 'blocked'
    assert algorithm_registry_store.load_tasks()['tasks'] == {}
    assert _bind(cultivation_db.client, 'field_a', 'sample_a_1').status_code == 200
    mixed = envelope([{'field_id': 'field_a', 'effective_sampling_point_id': 'sample_a_1'}, {'field_id': 'field_b', 'effective_sampling_point_id': 'sample_b_invalid'}])
    assert submission.submit(mixed, current_user=USER).status == 'blocked'
    missing_shared = value.model_copy(update={'cultivation_inputs': value.cultivation_inputs.model_copy(update={'target_yield_kg_per_mu': None})})
    assert submission.submit(missing_shared, current_user=USER).status == 'blocked'
    assert algorithm_registry_store.load_tasks()['tasks'] == {}

def test_N_facade_uses_governed_batch_only_with_server_mapping_authority(cultivation_db, monkeypatch):
    assert _bind(cultivation_db.client, 'field_a', 'sample_a_1').status_code == 200
    value = envelope()
    blocked = submission.submit(value, current_user=USER)
    assert blocked.reason_codes == ['PLANTING_SYSTEM_MAPPING_UNRESOLVED', 'WEATHER_AUTHORITY_REQUIRED']
    assert algorithm_registry_store.load_tasks()['tasks'] == {}
    captured = []
    _install_success_dispatch(monkeypatch, captured)
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    ports = MemoryPorts(trusted(value))
    result = submission.submit(value, current_user=USER, ports=ports)
    assert result.submitted and len(result.child_tasks) == 1
    assert len(captured) == 1 and captured[0]['parent_task_id'] == result.task_id
    assert captured[0]['request']['source_mode'] == 'registered_sampling_binding'
    assert captured[0]['provenance']['sampling_binding']['effective_sampling_point_id'] == 'sample_a_1'
    assert submission.submit(value, current_user=USER, ports=ports) == result
    assert len(captured) == 1

def test_O_facade_rechecks_authority_snapshot(cultivation_db):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, 'field_a', 'sample_a_1').status_code == 200
    value = envelope()
    ports = MemoryPorts(trusted(value))
    with cultivation_db.SessionLocal() as db:
        db.get(SoilSamplePoint, 'sample_a_1').available_k_mg_kg = 122
        db.commit()
    result = submission.submit(value, current_user=USER, ports=ports)
    assert result.reason_codes == ['INPUT_CHANGED_RECONFIRM']
    assert algorithm_registry_store.load_tasks()['tasks'] == {}

def test_O_governed_final_revalidation_rejects_changed_valid_values(cultivation_db):
    _confirm_planting(cultivation_db.client)
    from tests.test_cultivation_sampling_contract import _confirm_weather
    _confirm_weather(cultivation_db.client)
    assert _bind(cultivation_db.client, 'field_a', 'sample_a_1').status_code == 200
    value = envelope()
    checked = preflight(value)
    with cultivation_db.SessionLocal() as db:
        db.get(SoilSamplePoint, 'sample_a_1').available_k_mg_kg = 122
        db.commit()
    with pytest.raises(HTTPException) as error:
        governed.create_cultivation_batch(farm_id='farm_a', season_id='season_a', preflight=checked,
            cultivation_inputs=value.cultivation_inputs, idempotency_key='changed', current_user=USER)
    assert error.value.detail['code'] == 'CULTIVATION_INPUT_CHANGED'
    assert algorithm_registry_store.load_tasks()['tasks'] == {}


def test_J_professional_recommendation_is_main_decision_compatibility(cultivation_db):
    response = cultivation_db.client.post('/api/agent/algorithm-tools/recommend', headers=_headers(), json={
        'context_mode': 'farm', 'capability': 'fertilizer_prescription_analysis',
        'requested_tool': 'multispectral_fertilization', 'execution_freshness': 'FRESH_REQUIRED',
        'scope': {'farm_id': 'farm_a', 'field_id': 'field_a', 'season_id': 'season_a'},
        'data_availability': {'has_rgb_imagery': True, 'has_multispectral_imagery': True, 'has_aoi': True},
    })
    assert response.status_code == 200, response.text
    decision = response.json()['orchestration_decision']
    assert decision['selected_tool'] == 'multispectral_fertilization'
    assert decision['fresh_execution_required']
    assert decision['decision_type'] == 'NO_ELIGIBLE_TOOL'
    assert len(decision['candidate_tools']) == 1
    assert not response.json()['can_create_task']
    assert algorithm_registry_store.load_tasks()['tasks'] == {}
