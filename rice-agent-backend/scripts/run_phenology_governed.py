"""Isolated Agent HTTP -> SubmissionPort -> native HTTP/Java -> Registry audit."""
import argparse
from datetime import date
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.core.config import settings
from app.db.models import Organization, User, Farm, Field, GrowingSeason, UserFarmAssignment, SourceAuthority
from app.db.session import configure_database_for_tests, get_session_factory
from app.services import phenology_parameter_authority_service as authority, phenology_workflow_service as workflow
from app.services import source_authority_service as source, algorithm_execution_service as execution
from app.services.auth_context_service import CurrentUserContext
from app.schemas.source_authority import PlantingConfirmation
from app.adapters import algorithm_registry_store


def setup(output, repository, existing=None):
    settings.rice_agent_environment = 'test'
    settings.test_identity_fixture_enabled = True
    settings.algorithm_runtime_repository_path = str(repository)
    settings.algorithm_result_artifact_root = str(output / 'artifacts')
    settings.algorithm_api_key = 'isolated-phenology-workflow'
    for name in ('services', 'tasks', 'results', 'result_files'):
        setattr(settings, f'algorithm_registry_{name}_path', str(output / 'registry' / f'{name}.json'))
    configure_database_for_tests(f'sqlite:///{(output / "agent.sqlite3").as_posix()}')
    get_session_factory().configure(info={'phenology_controlled_runtime': True})
    request = authority.recover(repository)['request']
    user = CurrentUserContext(user_id='controlled-manager', org_id=authority.ORG,
                              role='farm_admin', source='controlled_runtime')
    with get_session_factory()() as db:
        db.add_all([Organization(id=user.org_id, name='Isolated Phenology'),
            User(id=user.user_id, org_id=user.org_id, username=user.user_id, role=user.role),
            Farm(id='controlled-farm', org_id=user.org_id, name='Controlled fixture scope', province='江苏'),
            Field(id='controlled-field', org_id=user.org_id, farm_id='controlled-farm',
                  field_code='fixture', name='Existing fixture only', centroid_lat=request['variety_params']['params'][1]),
            GrowingSeason(id='controlled-season', org_id=user.org_id, farm_id='controlled-farm',
                field_id='controlled-field', year=2026, season_name='Controlled existing fixture',
                cultivation_method='直播', sowing_date=date.fromisoformat(request['dates']['sowing_date'])),
            UserFarmAssignment(assignment_id='controlled-assignment', org_id=user.org_id,
                user_id=user.user_id, farm_id='controlled-farm', role_on_farm='manager')])
        db.commit()
        if existing:
            prior_engine = create_engine(f'sqlite:///{existing.as_posix()}')
            with Session(prior_engine) as old:
                prior = old.scalar(select(SourceAuthority).where(SourceAuthority.kind == authority.KIND))
                if not prior:
                    raise RuntimeError('existing controlled authority missing')
                db.add(SourceAuthority(**{c.name:getattr(prior, c.name) for c in SourceAuthority.__table__.columns}))
                db.commit()
            prior_engine.dispose()
        row = authority.register_existing(db, repository)
        version = row.version
    source.confirm('planting', 'controlled-season', PlantingConfirmation(business_value='直播',
        source_ref='controlled:existing-fixture-production-record', source_version='1'), user)
    with get_session_factory()() as db:
        workflow.register_weather_binding(db, repository, user, db.get(GrowingSeason, 'controlled-season'),
            db.get(Field, 'controlled-field'), version)
    return user, version


def run(args):
    os.environ['NO_PROXY'] = '127.0.0.1,localhost'
    os.environ['no_proxy'] = '127.0.0.1,localhost'
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    reference = json.loads(authority.REFERENCE.read_text(encoding='utf-8'))
    canonical = output / 'canonical'
    subprocess.run(['git', '-C', str(args.repository), 'worktree', 'add', '--detach', str(canonical),
                    reference['source_commit']], check=True, capture_output=True)
    user, version = setup(output, canonical, args.existing_authority)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
    base = f'http://127.0.0.1:{port}'
    settings.phenology_algorithm_base_url = base
    env = os.environ.copy()
    env.update(PYTHONPATH=str(canonical), PYTHONIOENCODING='utf-8', RICE_ALGORITHMS_DATABASE_URL='')
    from app.main import app
    headers = {'X-Org-Id':user.org_id, 'X-User-Id':user.user_id, 'X-Role':user.role,
               'X-API-Key':settings.algorithm_api_key}
    with (output / 'native.log').open('w', encoding='utf-8') as log:
        proc = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', str(port)],
            cwd=canonical / 'rice_phenology_algorithm', env=env, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        try:
            with httpx.Client(timeout=35, trust_env=False) as native:
                deadline = time.monotonic() + 40
                while time.monotonic() < deadline:
                    try:
                        if native.get(base + '/api/health').status_code == 200: break
                    except httpx.TransportError: pass
                    if proc.poll() is not None: raise RuntimeError('native startup failed')
                    time.sleep(.2)
                manifest = native.get(base + '/api/manifest').json()['data']
                assert manifest['source_commit'] == reference['source_commit'] and manifest['source_worktree_dirty'] is False, manifest
            client = TestClient(app)
            report = {'source_identity':manifest, 'parameter_version':version, 'runs':{},
                      'production_ready':authority.PRODUCTION_BLOCKER, 'cancel':'NOT_RUN_TASK_COMPLETED_TOO_FAST'}
            def post(path, value):
                response = client.post('/api/agent/algorithm-tools/' + path, headers=headers, json=value)
                assert response.status_code == 200, response.text
                return response.json()
            def execute(mode, label, freshness='REUSE_ALLOWED'):
                value = {'tool':'phenology', 'mode':mode, 'request_id':label, 'idempotency_key':label,
                    'execution_freshness':freshness, 'scope':{'farm_id':'controlled-farm',
                    'season_id':'controlled-season', 'fields':[{'field_id':'controlled-field'}]},
                    'parameter_source_ref':version}
                qualification = post('submission-qualification', value)
                assert qualification['ready'], qualification
                value['expected_input_fingerprint'] = qualification['input_fingerprint']
                first = post('submissions', value)
                assert first['task_id'], first
                result = execution.refresh_task(first['task_id'], current_user=user)
                deadline = time.monotonic() + 40
                while result.status in {'queued', 'running', 'waiting_for_algorithm'} and time.monotonic() < deadline:
                    time.sleep(.1)
                    result = execution.refresh_task(first['task_id'], current_user=user)
                assert result.status == 'success' and result.result_id, result
                before = len(algorithm_registry_store.load_tasks()['tasks'])
                replay = post('submissions', value)
                assert replay['task_id'] == first['task_id']
                exact = client.get(f'/api/algorithms/tasks/{first["task_id"]}/result', headers=headers)
                assert exact.status_code == 200, exact.text
                assert len(algorithm_registry_store.load_tasks()['tasks']) == before
                assert len(result.summary['phenology_dates']) == 10 and result.confidence is None
                assert result.warnings and result.raw_response
                report['runs'][label] = {'submission':first, 'terminal':result.model_dump(mode='json'),
                    'replay':replay, 'exact_result':exact.json(), 'qualification':qualification}
                return result
            sync = execute('phenology_sync', 'sync')
            assert not sync.external_task_id
            sync_reuse = execute('phenology_sync', 'sync-reuse')
            assert sync_reuse.result_id == sync.result_id
            sync_fresh = execute('phenology_sync', 'sync-fresh', 'FRESH_REQUIRED')
            assert sync_fresh.task_id != sync.task_id and sync_fresh.result_id != sync.result_id
            async_result = execute('phenology_async', 'async')
            assert async_result.external_task_id and async_result.summary == sync.summary
            async_reuse = execute('phenology_async', 'async-reuse')
            assert async_reuse.result_id == async_result.result_id
            async_fresh = execute('phenology_async', 'async-fresh', 'FRESH_REQUIRED')
            assert async_fresh.task_id != async_result.task_id and async_fresh.external_task_id != async_result.external_task_id
            assert len(algorithm_registry_store.load_tasks()['tasks']) == 4
            report.update(sync='PASS', async_runtime='PASS', current_runtime='PASS_CONTROLLED', execution_count=4)
            (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
            return {k:v for k,v in report.items() if k not in {'runs', 'source_identity'}}
        finally:
            proc.terminate()
            proc.wait(timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repository', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--existing-authority', type=Path)
    print(json.dumps(run(parser.parse_args()), indent=2))
