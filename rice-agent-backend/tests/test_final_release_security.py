import copy
import json

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.auth_context_service import get_current_user_context
from app.services.public_response_safety import PublicJSONResponse, public_value


def test_public_json_preserves_facts_without_private_paths_or_signed_urls(monkeypatch):
    monkeypatch.setenv('VISUAL_CROSSING_API_KEY', 'TEST_ONLY_WEATHER_SECRET')
    raw = {'task_id': 'alg_task_a', 'result_id': 'alg_result_b', 'stage_results': {'heading': '2026-08-01'},
           'runtime_source_identity': {'commit': 'a' * 40, 'process_cwd': 'E:/private/service'},
           'warnings': ['read /home/operator/private/data.json failed', 'TEST_ONLY_WEATHER_SECRET'],
           'download': 'https://assets.example/file.tif?X-Amz-Signature=private&X-Amz-Credential=private',
           'nested': [{'path': 'C:\\Users\\operator\\input.tif', 'api_key': 'private'}],
           'key': 'phenology',
           'proxy_download_url': '/api/algorithms/tasks/a/result/files/b/download'}
    original = copy.deepcopy(raw)
    body = json.loads(PublicJSONResponse(raw).body)
    assert raw == original  # Never corrupt persisted runtime or scientific facts.
    assert body['task_id'] == raw['task_id']
    assert body['stage_results'] == raw['stage_results']
    assert body['key'] == 'phenology'
    assert body['runtime_source_identity']['commit'] == 'a' * 40
    assert body['proxy_download_url'] == raw['proxy_download_url']
    assert not any(secret in json.dumps(body) for secret in ('private', 'operator', 'TEST_ONLY_WEATHER_SECRET'))


@pytest.mark.parametrize('path', [
    '/api/algorithms/tasks', '/api/algorithms/cultivation-plan',
    '/api/algorithms/rgb-fertilizer', '/api/algorithms/rgb-fertilizer/by-asset',
    '/api/algorithms/uav-multispectral-fertilizer', '/api/algorithms/satellite-fertilizer',
    '/api/algorithms/rice-phenology', '/api/agent/algorithm-tools/create-task',
])
def test_legacy_post_cannot_dispatch_or_create_pending_wrapper(path, monkeypatch):
    from app.adapters import algorithm_client
    from app.services import algorithm_registry_service
    def forbidden(*args, **kwargs):
        pytest.fail('Legacy route reached native dispatch or registry mutation')
    monkeypatch.setattr(algorithm_registry_service, 'create_task', forbidden)
    for name in ('start_rgb_fertilizer', 'start_uav_multispectral_fertilizer', 'start_satellite_fertilizer'):
        monkeypatch.setattr(algorithm_client, name, forbidden)
    app.dependency_overrides[get_current_user_context] = lambda: object()
    try:
        response = TestClient(app).post(path, json={})
        assert response.status_code == 409
        assert response.json() == {'detail': 'GOVERNED_SUBMISSION_REQUIRED'}
    finally:
        app.dependency_overrides.pop(get_current_user_context, None)


def test_signed_urls_and_unix_windows_errors_are_redacted_without_changing_units():
    raw = {'unit': 'kg/亩', 'error': 'cannot open E:\\private\\x.tif or /var/data/x.tif',
           'signed': 'https://example.org/x?sig=abc&se=tomorrow', 'relative': 'phenology/main.py'}
    safe = public_value(raw)
    assert safe['unit'] == 'kg/亩'
    assert safe['relative'] == 'phenology/main.py'
    assert 'private' not in safe['error'] and '/var/' not in safe['error']
    assert safe['signed'] == '[REDACTED_URL]'


def test_typed_envelope_http_response_redacts_without_mutating_registry(monkeypatch):
    from app.schemas.algorithms import UnifiedAlgorithmResultEnvelope
    from app.services import algorithm_execution_service
    stored = UnifiedAlgorithmResultEnvelope(task_id='alg_task_public', result_id='alg_result_public',
        algorithm_key='phenology', native_algorithm_id='rice-phenology', algorithm_version='0.1',
        handoff_commit='a' * 40, integration_status='ACTIVE', status='success',
        runtime_source_identity={'runtime_process_cwd':'E:/private/native','source_commit':'b' * 40},
        raw_response={'stage_results':{'heading':'2026-08-01'}},
        warnings=['cannot open /home/private/file'])
    monkeypatch.setattr(algorithm_execution_service, 'get_task_envelope', lambda *a, **k: stored)
    monkeypatch.setattr(algorithm_execution_service, 'refresh_task', lambda *a, **k: None)
    app.dependency_overrides[get_current_user_context] = lambda: object()
    try:
        response = TestClient(app).get('/api/algorithms/tasks/alg_task_public/envelope')
        assert response.status_code == 200
        assert 'private' not in response.text
        assert response.json()['raw_response'] == stored.raw_response
        assert response.json()['runtime_source_identity']['source_commit'] == 'b' * 40
        assert stored.runtime_source_identity['runtime_process_cwd'] == 'E:/private/native'
    finally:
        app.dependency_overrides.pop(get_current_user_context, None)
