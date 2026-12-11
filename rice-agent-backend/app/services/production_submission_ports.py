"""Server authority and durable at-most-once dispatch admission.

The ledger is in the existing application DB. Schema changes are Alembic-only
in production. Unknown reservations never expire into permission to resubmit.
"""
from __future__ import annotations
import hashlib
import json
import math
import uuid
from pathlib import Path
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from app.db.models import AlgorithmSubmission
from app.db.session import get_session_factory
from app.schemas.algorithm_submission import SubmissionEnvelope, SubmissionOutcome, mode_lifecycle
from app.services.algorithm_submission_service import AuthorizedInputs, input_blockers, input_fingerprint
from app.services.submission_identity import submission_identity
from app.services import data_scope_service, algorithm_registry_service, source_authority_service
from app.adapters import algorithm_registry_store
from app.adapters.algorithm_adapters import algorithm_adapter_registry
from app.services.algorithm_runtime_identity_service import RGB_SOURCE_CHECKPOINT
from app.services.fertilizer_dose_control_service import normalize_fertilizer_algorithm_inputs, DoseControlContractError


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def resolve_inputs(envelope, user):
    from app.services.agent_algorithm_tool_service import _ensure_private_algorithm_role
    _ensure_private_algorithm_role(user)
    reasons = input_blockers(envelope)
    if envelope.previous_result_id:
        previous=algorithm_registry_store.load_results().get('results',{}).get(envelope.previous_result_id)
        if not previous: raise HTTPException(404,'previous result not found')
        algorithm_registry_service.get_task(previous['task_id'],refresh=False,current_user=user)
    if envelope.mode in {'satellite_auto_stac', 'satellite_upload'}:
        from app.services import satellite_workflow_service
        return satellite_workflow_service.resolve(envelope, user)
    scope = envelope.scope.model_dump(mode='json')
    assets = []
    versions = {'consumer_contract': 'safe-dispatch-1b', 'parameters': 'explicit-user-input-v1'}
    native = {}
    if envelope.tool != 'phenology' and envelope.parameter_source_ref not in (None, 'explicit-user-input'):
        reasons.append('PARAMETER_SOURCE_NOT_CONNECTED')
    if envelope.mode.startswith('satellite_'):
        reasons.append('SATELLITE_SOURCE_IDENTITY_UNSTABLE')
    elif envelope.mode.startswith('phenology_'):
        if reasons:
            reasons.append('BLOCKED_PARAMETER_PROVENANCE')
        if not reasons:
            from app.services import phenology_workflow_service
            native, governed_versions, codes, _ = phenology_workflow_service.resolve(envelope, user)
            versions.update(governed_versions)
            versions['parameters'] = 'server-model-parameter-authority-v1'
            reasons.extend(codes)
            scope = {'farm_id':envelope.scope.farm_id, 'season_id':envelope.scope.season_id,
                     'field_id':envelope.scope.fields[0].field_id}
    elif envelope.mode in {'rgb_bands','m3m_bands'}:
        reasons.append('AUTHORITATIVE_ASSET_GROUP_REQUIRED')
    elif envelope.tool == 'cultivation':
        from app.services import cultivation_contract_service as governed
        if not reasons:
            preflight = governed.preflight_cultivation(farm_id=envelope.scope.farm_id,
                season_id=envelope.scope.season_id, selected_fields=envelope.scope.fields,
                cultivation_inputs=envelope.cultivation_inputs, current_user=user)
            reasons.extend(code for row in preflight.fields for code in row.blocker_codes)
            native['field_payloads'] = {row.field_id:row.algorithm_input_snapshot for row in preflight.fields}
            if preflight.can_submit:
                versions['weather_authorities'] = {
                    row.field_id: source_authority_service.fingerprint_ref(row.algorithm_input_snapshot['weather_authority'])
                    for row in preflight.fields}
        with get_session_factory()() as db:
            season = data_scope_service.ensure_season_access_for_user(db,user,envelope.scope.season_id,farm_id=envelope.scope.farm_id)
            authority = source_authority_service.resolve(db,user,'planting',season)
            if not authority: reasons.append('PLANTING_SYSTEM_MAPPING_UNRESOLVED')
            else: versions['planting_system_mapping'] = source_authority_service.fingerprint_ref(authority)
    if envelope.scope.geometry or envelope.scope.aoi_ref:
        reasons.append('CONTROLLED_AOI_RESOLVER_REQUIRED')
    with get_session_factory()() as db:
        for item in envelope.assets:
            asset = data_scope_service.ensure_imagery_asset_access_for_user(db, user, item.asset_id)
            data_scope_service.ensure_imagery_asset_in_context(asset, farm_id=envelope.scope.farm_id, season_id=envelope.scope.season_id)
            if envelope.scope.fields and [s.field_id for s in envelope.scope.fields] != [asset.field_id]:
                raise HTTPException(403, 'asset outside selected field')
            if item.role != 'image':
                reasons.append('CONTROLLED_BOUNDARY_OR_GROUP_REQUIRED')
            if asset.boundary_path:
                reasons.append('REGISTERED_BOUNDARY_AUTHORITY_REQUIRED')
            assets.append({'asset_id':asset.asset_id,'role':item.role,'version':asset.file_hash,
                'source':asset.source_type,'capture_date':asset.capture_date,'updated_at':asset.updated_at,
                'name':asset.asset_name,'crs':asset.crs,'bbox':asset.bbox,'band_info':asset.band_info,
                'provenance_status':asset.provenance_status,'source_origin_status':asset.source_origin_status,
                'asset_type':asset.asset_type,'modality_confirmed':asset.modality_confirmed,
                'multispectral_composite':asset.multispectral_composite})
            scope = {'farm_id':asset.farm_id,'field_id':asset.field_id,'season_id':asset.season_id}
            if not asset.crs or not asset.bbox:
                reasons.append('SPATIAL_QUALIFICATION_REQUIRED')
            else:
                try:
                    from pyproj import CRS
                    from pyproj.exceptions import CRSError
                    CRS.from_user_input(asset.crs)
                    bounds = asset.bbox
                    coords = [float(bounds[k]) for k in ('minx','miny','maxx','maxy')]
                    if not all(math.isfinite(v) for v in coords) or coords[0] >= coords[2] or coords[1] >= coords[3]: raise ValueError('bounds')
                except (ValueError, KeyError, TypeError, CRSError):
                    reasons.append('SPATIAL_QUALIFICATION_REQUIRED')
            if envelope.mode == 'rgb_single':
                if asset.asset_type != 'UAV_RGB_ORTHOMOSAIC' or asset.provenance_status not in {'CONFIRMED','PARTIALLY_CONFIRMED'} or asset.modality_confirmed is not True or asset.multispectral_composite is not False:
                    reasons.append('RGB_ORTHOMOSAIC_PROVENANCE_REQUIRED')
                try:
                    with Path(asset.storage_path).open('rb') as stream:
                        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
                    if actual != asset.file_hash:
                        reasons.append('ASSET_CONTENT_CHANGED')
                except OSError:
                    reasons.append('ASSET_FILE_UNAVAILABLE')
            if envelope.mode == 'm3m_multiband':
                authority = source_authority_service.resolve(db,user,'m3m',asset)
                if not authority: reasons.append('BAND_MAPPING_AUTHORITY_REQUIRED')
                else:
                    assets[-1]['mapping_authority'] = authority
                    versions['band_mapping_authority'] = source_authority_service.fingerprint_ref(authority)
    if envelope.mode in {'rgb_single','m3m_multiband'}:
        required = {'fertilizer_type','nitrogen_percent','Ns','DAT','levels','classification_mode','crop_variety','veg_index_mode','x_mode','pnc_scale','dose_control_mode'}
        if envelope.mode == 'm3m_multiband': required -= {'classification_mode','veg_index_mode','x_mode','pnc_scale'}
        allowed = required | {'min_rate_kg_per_mu','max_rate_kg_per_mu'}
        params = envelope.parameters
        reasons.extend('INPUT_MISSING:'+k for k in sorted(required - params.keys()))
        if params.keys() - allowed:
            reasons.append('UNSUPPORTED_BUSINESS_PARAMETER')
        if required <= params.keys():
            try:
                for k, low, high in [('nitrogen_percent',0,100),('Ns',0,1000),('DAT',0,365),('levels',1,20),('pnc_scale',0,1000)]:
                    if k == 'pnc_scale' and envelope.mode == 'm3m_multiband': continue
                    v=params[k]
                    if isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) or not low <= v <= high or (k in {'nitrogen_percent','pnc_scale'} and v == 0):
                        raise ValueError(k)
                if params['DAT'] != int(params['DAT']) or params['levels'] != int(params['levels']): raise ValueError('integer required')
                # Custom product always consumes the explicitly confirmed N percentage.
                if params['fertilizer_type'] != 'custom' or params['crop_variety'] not in {'general','indica','japonica'}:
                    raise ValueError('unsupported option')
                if envelope.mode == 'rgb_single' and (params['classification_mode'] != 'kmeans' or params['veg_index_mode'] != 'exg' or params['x_mode'] != 'rb'):
                    raise ValueError('unsupported option')
                native = normalize_fertilizer_algorithm_inputs(envelope.tool, params)
            except (ValueError, TypeError, DoseControlContractError):
                reasons.append('BUSINESS_PARAMETERS_INVALID')
        if envelope.mode == 'rgb_single': versions['algorithm_source'] = RGB_SOURCE_CHECKPOINT
    adapter = algorithm_adapter_registry.get(envelope.tool)
    versions['parameter_snapshot'] = digest(envelope.parameters)
    return AuthorizedInputs(org_id=user.org_id, user_id=user.user_id, tool=envelope.tool, mode=envelope.mode,
        algorithm_version=adapter.algorithm_version, assets=assets, scope=scope,
        parameters=envelope.parameters, source_versions=versions, native_inputs=native,
        blockers=list(dict.fromkeys(reasons)), executable=not reasons)


def qualify(envelope, user):
    facts = resolve_inputs(envelope, user)
    result = {'ready':facts.executable, 'reason_codes':facts.blockers,
        'input_fingerprint':input_fingerprint(facts) if facts.executable else None,
        'assets':facts.assets,'scope':facts.scope,'source_versions':facts.source_versions,
        'lifecycle':mode_lifecycle(envelope.mode).model_dump(mode='json')}
    if envelope.tool == 'phenology' and not input_blockers(envelope):
        from app.services import phenology_workflow_service
        result['phenology'] = phenology_workflow_service.resolve(envelope, user)[3]
    return result


class ProductionSubmissionPorts:
    def __init__(self, current_user):
        self.user = current_user

    def resolve(self, envelope, current_user):
        return resolve_inputs(envelope, current_user)

    def _row(self, db, org, user, key):
        return db.scalar(select(AlgorithmSubmission).where(AlgorithmSubmission.org_id==org,
            AlgorithmSubmission.user_id==user, AlgorithmSubmission.idempotency_key==key))

    def lookup(self, org_id, user_id, key, fingerprint):
        with get_session_factory()() as db:
            row=self._row(db,org_id,user_id,key)
            if row is None: return None
            if row.input_fingerprint != fingerprint:
                raise HTTPException(409,'IDEMPOTENCY_INPUT_CONFLICT')
            outcome = self._reconcile(db,row)
            if outcome.status == 'reused' and not self._readable_result(outcome):
                return outcome.model_copy(update={'status':'blocked','reason_codes':['REUSED_ARTIFACT_UNAVAILABLE']})
            return outcome

    def _persist_outcome(self, db, row, outcome):
        # Compare-and-swap prevents a stale reconciler from regressing a newer outcome.
        changed = db.execute(update(AlgorithmSubmission).where(
            AlgorithmSubmission.reservation_id == row.reservation_id,
            AlgorithmSubmission.outcome_json == row.outcome_json).values(
                state=outcome.status, outcome_json=outcome.model_dump_json(),
                task_id=outcome.task_id, result_id=outcome.result_id,
                unresolved_fingerprint=row.input_fingerprint if outcome.status == 'outcome_unconfirmed' else None),
            execution_options={'synchronize_session':False}).rowcount
        db.commit()
        if not changed:
            db.refresh(row)
            return SubmissionOutcome.model_validate_json(row.outcome_json)
        return outcome

    def _readable_result(self, outcome):
        from app.services import algorithm_results_service as results
        task = algorithm_registry_service.get_task(outcome.task_id, refresh=False, current_user=self.user)
        if task.status not in {'success','finished','result_ingested'}: return False
        cached = results._find_cached(task.task_id)
        if not cached: return False
        result, files = cached
        data_scope_service.ensure_algorithm_result_access_for_user(self.user, result, task)
        if result.id != outcome.result_id or result.scientific_validity in {'INVALIDATED','VALIDITY_REVIEW_REQUIRED'} or result.recompute_required: return False
        # Remote URL existence is not proof of readability. Only governed local
        # artifacts can support automatic exact reuse without network access.
        if not files: return False
        for artifact in files:
            path, status = results._local_file_status(artifact)
            if status != 'available' or not path: return False
            try:
                with path.open('rb') as stream:
                    checksum = hashlib.file_digest(stream,'sha256').hexdigest()
                if artifact.checksum and artifact.checksum != checksum: return False
            except OSError: return False
        return True

    def _reconcile(self, db, row):
        outcome=SubmissionOutcome.model_validate_json(row.outcome_json)
        if row.state not in {'reserved','outcome_unconfirmed','accepted','running','cancellation_requested'} and not (row.state == 'success' and not outcome.result_id): return outcome
        # Read only: no adapter poll or POST. Task snapshot survives a crash between
        # task creation and ledger outcome persistence; absence remains unknown.
        candidates=algorithm_registry_store.load_tasks().get('tasks',{}).values()
        task=next((t for t in candidates if (t.get('input_snapshot') or {}).get('submission_identity',{}).get('reservation_id')==row.reservation_id),None)
        if not task: return outcome
        task=algorithm_registry_service.get_task(task['task_id'],refresh=False,current_user=self.user)
        if row.mode.startswith('cultivation_'):
            from app.services import cultivation_contract_service
            # A reservation owns the orchestration parent, never an arbitrary
            # child's native id. Older snapshots can be resolved via that child's
            # authorized parent without resubmitting either identity.
            parent_id = task.parent_task_id or task.task_id
            batch = cultivation_contract_service.get_cultivation_batch(parent_id,current_user=self.user,refresh=False)
            status = batch.status if batch.status in {'success','failed','partial_success','cancelled'} else 'running'
            lifecycle = mode_lifecycle(row.mode,status).model_copy(update={'cancel_supported':False,'available_actions':['read_status']})
            outcome=outcome.model_copy(update={'status':status,'submitted':True,'task_id':parent_id,
                'external_task_id':None,'result_id':None,'child_tasks':[item.model_dump(mode='json') for item in batch.child_tasks],
                'lifecycle':lifecycle})
            return self._persist_outcome(db,row,outcome)
        if task.status == 'cancelled': status = 'cancelled'
        elif task.status in {'success','finished','result_ingested'}: status = 'success'
        elif task.status in {'failed','error'} and (task.downstream_task_id or (task.raw_response or {}).get('synchronous_response_confirmed')): status = 'failed'
        elif (task.raw_response or {}).get('cancel_requested') and task.downstream_task_id: status = 'cancellation_requested'
        elif task.status == 'running' and task.downstream_task_id: status = 'running'
        else: status = 'accepted' if task.downstream_task_id else 'outcome_unconfirmed'
        result=next((r for r in algorithm_registry_store.load_results().get('results',{}).values() if r.get('task_id')==task.task_id),None)
        outcome=outcome.model_copy(update={'status':status,'submitted':True,'task_id':task.task_id,'external_task_id':task.downstream_task_id,'result_id':result.get('id') if result else None,'lifecycle':mode_lifecycle(row.mode,status if status == 'cancellation_requested' else task.status)})
        if status == 'outcome_unconfirmed': return outcome
        return self._persist_outcome(db,row,outcome)


    def find_result(self, facts):
        # Reuse is restricted to ledger-owned results, reauthorized and read-only.
        fp=input_fingerprint(facts)
        with get_session_factory()() as db:
            rows=db.scalars(select(AlgorithmSubmission).where(AlgorithmSubmission.org_id==facts.org_id,
                AlgorithmSubmission.user_id==facts.user_id,AlgorithmSubmission.input_fingerprint==fp)).all()
            for row in rows:
                outcome=self._reconcile(db,row)
                if outcome.status != 'success' or not outcome.result_id: continue
                if not self._readable_result(outcome): continue
                return {'org_id':facts.org_id,'authorized_user_id':facts.user_id,'input_fingerprint':fp,
                    'purpose':facts.mode,'status':'success','artifact_readable':True,'task_id':outcome.task_id,'result_id':outcome.result_id}
        return None

    def commit_once(self,envelope,facts,fingerprint,dispatch):
        if envelope.expected_input_fingerprint != fingerprint:
            return SubmissionOutcome(request_id=envelope.request_id,status='blocked',reason_codes=['SERVER_QUALIFICATION_REQUIRED'],lifecycle=mode_lifecycle(envelope.mode))
        rid=uuid.uuid4().hex
        unknown=SubmissionOutcome(request_id=envelope.request_id,status='outcome_unconfirmed',input_fingerprint=fingerprint,
            reason_codes=['RECONCILIATION_REQUIRED'],scope=facts.scope,source_versions=facts.source_versions,lifecycle=mode_lifecycle(envelope.mode))
        with get_session_factory()() as db:
            row=AlgorithmSubmission(reservation_id=rid,org_id=facts.org_id,user_id=facts.user_id,
                request_id=envelope.request_id,idempotency_key=envelope.idempotency_key,input_fingerprint=fingerprint,unresolved_fingerprint=fingerprint,
                tool=envelope.tool,mode=envelope.mode,state='reserved',previous_result_id=envelope.previous_result_id,
                envelope_json=envelope.model_dump_json(),outcome_json=unknown.model_dump_json())
            db.add(row)
            try: db.commit()
            except IntegrityError:
                db.rollback()
                replay=self.lookup(facts.org_id,facts.user_id,envelope.idempotency_key,fingerprint)
                if replay: return replay
                unresolved=db.scalar(select(AlgorithmSubmission).where(AlgorithmSubmission.org_id==facts.org_id,AlgorithmSubmission.user_id==facts.user_id,AlgorithmSubmission.unresolved_fingerprint==fingerprint))
                if unresolved: return self._reconcile(db,unresolved)
                raise HTTPException(409,'REQUEST_ID_ALREADY_USED')
        token=submission_identity.set({'reservation_id':rid,'request_id':envelope.request_id,'input_fingerprint':fingerprint,'mode':envelope.mode})
        try:
            final=self.resolve(envelope,self.user)
            if final.blockers or input_fingerprint(final)!=fingerprint:
                outcome=unknown.model_copy(update={'status':'blocked','reason_codes':final.blockers or ['INPUT_CHANGED_RECONFIRM']})
            else:
                outcome=dispatch()
        except Exception:
            # Transport failure/crash ambiguity never grants permission to retry.
            outcome=unknown
        finally:
            submission_identity.reset(token)
        with get_session_factory()() as db:
            row=db.get(AlgorithmSubmission,rid)
            if row.state not in {'reserved','outcome_unconfirmed'}:
                return SubmissionOutcome.model_validate_json(row.outcome_json)
            return self._persist_outcome(db,row,outcome)
