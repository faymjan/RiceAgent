"""Governed Phenology model parameter sets, dates and fixture weather.

The existing authority's applicability is exact-fixture-only. The controlled
importer can bind it to a disposable season, never extend it to production.
"""
from datetime import date, timedelta
import json
import math
from pathlib import Path
import uuid
from sqlalchemy import select

from app.core.config import settings
from app.db.models import SourceAuthority
from app.db.session import get_session_factory
from app.services import source_authority_service as audit, data_scope_service as scope
from app.services import phenology_parameter_authority_service as parameters

PHENOLOGY_EXECUTION_MODE_POLICY_VERSION = 'phenology-execution-v1'
WEATHER_KIND = 'phenology_fixture_weather'


def dates_for(season, planting):
    mode = audit.PLANTING_MAPPING.get(season.cultivation_method)
    if not planting or planting.get('canonical_value') != mode or not mode:
        raise parameters.ParameterAuthorityError('PLANTING_SYSTEM_MAPPING_UNRESOLVED')
    sowing = season.sowing_date
    transplant = season.transplanting_date
    if not sowing:
        raise parameters.ParameterAuthorityError('SOWING_DATE_REQUIRED')
    if mode == 'direct' and transplant is not None:
        raise parameters.ParameterAuthorityError('DIRECT_TRANSPLANT_DATE_FORBIDDEN')
    if mode == 'transplant' and (not transplant or transplant < sowing):
        raise parameters.ParameterAuthorityError('TRANSPLANT_DATE_REQUIRED')
    return mode, {'sowing_date': sowing.isoformat(),
                  'transplanting_date': transplant.isoformat() if transplant else None}


def scope_snapshot(season, field):
    return {key: getattr(season, key) for key in
            ('id', 'org_id', 'farm_id', 'field_id', 'year', 'cultivation_method',
             'sowing_date', 'transplanting_date', 'variety_name')} | {
                 'selected_field': field.id, 'latitude': field.centroid_lat,
                 'longitude': field.centroid_lon}


def weather_snapshot(request):
    weather = request['weather']
    dates = [date.fromisoformat(v) for v in weather['dates']]
    if not dates or any(len(weather[k]) != len(dates) for k in ('tmax', 'tmin')):
        raise parameters.ParameterAuthorityError('WEATHER_ARRAYS_INCOMPLETE')
    if any(b != a + timedelta(days=1) for a, b in zip(dates, dates[1:])):
        raise parameters.ParameterAuthorityError('WEATHER_DATES_NOT_CONTIGUOUS')
    if not dates[0] <= date.fromisoformat(request['dates']['sowing_date']) <= dates[-1]:
        raise parameters.ParameterAuthorityError('BLOCKED_WEATHER_COVERAGE')
    for hi, lo in zip(weather['tmax'], weather['tmin']):
        if any(type(v) not in (float, int) or not math.isfinite(v) for v in (hi, lo)) or lo > hi:
            raise parameters.ParameterAuthorityError('WEATHER_TEMPERATURE_INVALID')
    return {'dataset_id': audit.digest(weather), 'content_hash': audit.digest(weather),
            'source': 'existing_canonical_controlled_fixture', 'unit': 'degC',
            'timezone': 'DATE_ONLY_NO_TIMEZONE_CONVERSION',
            'coordinate_scope': {'region': request['metadata']['region'],
                                 'latitude': request['variety_params']['params'][1],
                                 'longitude': None, 'scope': 'exact_existing_fixture_only'},
            'coverage_start': dates[0].isoformat(), 'coverage_end': dates[-1].isoformat(),
            'day_count': len(dates), 'coverage': 'CONTROLLED_FIXTURE_WINDOW_ONLY'}


def register_weather_binding(db, repository, user, season, field, parameter_version):
    """Offline controlled importer, unavailable from HTTP; stores refs, not arrays."""
    request = parameters.resolve_request(db, repository, parameter_version)
    if user.org_id != parameters.ORG or season.org_id != parameters.ORG:
        raise parameters.ParameterAuthorityError('PHENOLOGY_CONTROLLED_SCOPE_REQUIRED')
    mode, dates = dates_for(season, audit.resolve(db, user, 'planting', season))
    if mode != 'direct' or dates != request['dates'] or season.year != request['metadata']['year']:
        raise parameters.ParameterAuthorityError('PHENOLOGY_APPLICABILITY_MISMATCH')
    if field.centroid_lat != request['variety_params']['params'][1] or field.centroid_lon is not None or season.variety_name:
        raise parameters.ParameterAuthorityError('PHENOLOGY_APPLICABILITY_MISMATCH')
    rid = audit.digest([season.id, field.id])
    payload = weather_snapshot(request) | {'parameter_version': parameter_version}
    fingerprint = audit.digest(scope_snapshot(season, field))
    existing = db.scalar(select(SourceAuthority).where(SourceAuthority.org_id == user.org_id,
        SourceAuthority.kind == WEATHER_KIND, SourceAuthority.resource_id == rid))
    if existing:
        if not existing.active_key or existing.invalidated_at:
            raise parameters.ParameterAuthorityError('WEATHER_AUTHORITY_REVOKED')
        if existing.source_fingerprint != fingerprint or json.loads(existing.payload_json) != payload:
            raise parameters.ParameterAuthorityError('WEATHER_AUTHORITY_CHANGED')
        return existing
    row = SourceAuthority(version=uuid.uuid4().hex, org_id=user.org_id, kind=WEATHER_KIND,
        resource_id=rid, active_key=audit._key(user.org_id, WEATHER_KIND, rid),
        source_fingerprint=fingerprint, source_ref=parameters.recover(repository)['authority']['source_ref'],
        source_version=payload['content_hash'], payload_json=json.dumps(payload),
        confirmed_by='system:existing-fixture-recovery', confirmer_role='controlled_test_import')
    db.add(row)
    db.commit()
    return row


def resolve(envelope, user):
    reasons = []
    native, versions = {}, {'execution_policy': PHENOLOGY_EXECUTION_MODE_POLICY_VERSION}
    view = {'production_ready': parameters.PRODUCTION_BLOCKER, 'controlled_ready': False,
            'parameter_set': None, 'weather': None, 'mode': None, 'dates': None}
    selected = envelope.scope
    with get_session_factory()() as db:
        _, field, season = scope.ensure_resource_scope_for_user(db, user,
            farm_id=selected.farm_id, season_id=selected.season_id,
            field_id=selected.fields[0].field_id)
        try:
            planting = audit.resolve(db, user, 'planting', season)
            mode, dates = dates_for(season, planting)
            view.update(mode=mode, dates=dates)
            versions['planting'] = audit.fingerprint_ref(planting)
            versions['dates'] = audit.digest(scope_snapshot(season, field))
            parameters._isolated_session(db)
            if user.org_id != parameters.ORG:
                raise parameters.ParameterAuthorityError(parameters.PRODUCTION_BLOCKER)
            repository = Path(settings.algorithm_runtime_repository_path)
            row = audit._active(db, user.org_id, WEATHER_KIND, audit.digest([season.id, field.id]))
            if not row or row.invalidated_at:
                raise parameters.ParameterAuthorityError('WEATHER_AUTHORITY_REQUIRED')
            binding = json.loads(row.payload_json)
            request = parameters.resolve_request(db, repository, binding['parameter_version'])
            param_row = db.get(SourceAuthority, binding['parameter_version'])
            view['parameter_set'] = json.loads(param_row.payload_json) | {'version': param_row.version}
            if envelope.parameter_source_ref not in (None, param_row.version):
                raise parameters.ParameterAuthorityError('PHENOLOGY_AUTHORITY_INACTIVE')
            expected_weather = weather_snapshot(request) | {'parameter_version': param_row.version}
            if (binding != expected_weather or row.source_fingerprint != audit.digest(scope_snapshot(season, field))
                    or row.source_version != binding['content_hash']
                    or row.source_ref != view['parameter_set']['source_ref']):
                audit._invalidate(db, row, 'WEATHER_SOURCE_OR_SCOPE_CHANGED', 'system:phenology_revalidation')
                db.commit()
                raise parameters.ParameterAuthorityError('WEATHER_AUTHORITY_CHANGED')
            view['weather'] = binding | {'version': row.version, 'source_ref': row.source_ref}
            if dates != request['dates'] or mode != 'direct' or season.year != request['metadata']['year']:
                raise parameters.ParameterAuthorityError('PHENOLOGY_APPLICABILITY_MISMATCH')
            native = request
            versions.update(parameter_authority=param_row.version, parameter_content=param_row.source_fingerprint,
                            weather_authority=row.version, weather_content=binding['content_hash'],
                            model_source=view['parameter_set']['source_version'])
            view['controlled_ready'] = True
        except parameters.ParameterAuthorityError as exc:
            reasons.append(str(exc))
            if not view['parameter_set']:
                reasons.append(parameters.PRODUCTION_BLOCKER)
    return native, versions, list(dict.fromkeys(reasons)), view
