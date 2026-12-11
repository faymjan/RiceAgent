"""Field/season weather attestations reuse the versioned 0014 audit table."""
import json
import math
import uuid
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from app.db.models import SourceAuthority, utc_now
from app.db.session import get_session_factory
from app.services import source_authority_service as audit, data_scope_service as scope, weather_credentials
from app.services.auth_context_service import CurrentUserContext

VERSION = 'cultivation-weather-v1'


def resource_id(season_id, field_id):
    return audit.digest([season_id, field_id])


def resources(db, user, season_id, field_id):
    season = scope.ensure_season_access_for_user(db, user, season_id)
    _, field, season = scope.ensure_resource_scope_for_user(db, user,
        farm_id=season.farm_id, field_id=field_id, season_id=season_id)
    if season.field_id and season.field_id != field.id:
        raise HTTPException(403, 'WEATHER_SCOPE_MISMATCH')
    return season, field


def actor(db, user, season_id, field_id):
    audit._actor(db, user, 'planting', season_id)
    resources(db, user, season_id, field_id)


def snapshot(season, field):
    coords = [field.centroid_lat, field.centroid_lon]
    if any(v is None or not math.isfinite(float(v)) for v in coords) or not (-90 <= coords[0] <= 90 and -180 <= coords[1] <= 180):
        raise HTTPException(409, 'WEATHER_COORDINATE_SOURCE_REQUIRED')
    if not season.sowing_date:
        raise HTTPException(409, 'WEATHER_DATE_SOURCE_REQUIRED')
    return {'org_id':season.org_id, 'farm_id':season.farm_id, 'season_id':season.id,
        'field_id':field.id, 'season_field_id':season.field_id,
        'coordinate_source':'fields.centroid_lat_lon', 'latitude':float(coords[0]), 'longitude':float(coords[1]),
        'sowing_date':season.sowing_date.isoformat(), 'mapping_version':VERSION,
        'runtime_configuration':weather_credentials.status()}


def public(row):
    value = audit._public(row)
    value['created_at'] = row.confirmed_at.isoformat()
    value['updated_at'] = (row.invalidated_at or row.confirmed_at).isoformat()
    return value


def resolve(db, user, season, field):
    row = audit._active(db, user.org_id, 'weather', resource_id(season.id,field.id))
    if row is None:
        return None
    reason = None
    try:
        confirmer = CurrentUserContext(user_id=row.confirmed_by, org_id=row.org_id,
            role=row.confirmer_role, source='weather_authority_revalidation')
        actor(db, confirmer, season.id, field.id)
        if audit.digest(snapshot(season,field)) != row.source_fingerprint:
            reason = 'WEATHER_SOURCE_SCOPE_OR_CREDENTIAL_CHANGED'
    except HTTPException:
        reason = 'WEATHER_SOURCE_OR_CONFIRMATION_REVOKED'
    if reason:
        audit._invalidate(db,row,reason,'system:weather_revalidation')
        db.commit()
        return None
    return public(row)


def blockers(current):
    codes = []
    credential = weather_credentials.status()
    if not credential['credential_present']:
        codes.append('BLOCKED_CREDENTIAL_REQUIRED')
    elif not credential['runtime_policy_matches']:
        codes.append('WEATHER_RUNTIME_CONFIGURATION_REQUIRED')
    if current is None:
        codes.append('WEATHER_AUTHORITY_REQUIRED')
    return codes


def view(season_id, field_id, user):
    with get_session_factory()() as db:
        season, field = resources(db,user,season_id,field_id)
        current = resolve(db,user,season,field)
        try:
            actor(db,user,season_id,field_id)
            can_confirm = True
        except HTTPException:
            can_confirm = False
        history = db.scalars(select(SourceAuthority).where(SourceAuthority.org_id==user.org_id,
            SourceAuthority.kind=='weather', SourceAuthority.resource_id==resource_id(season_id,field_id))
            .order_by(SourceAuthority.confirmed_at.desc()).limit(20)).all()
        codes = blockers(current)
        return {'ready':not codes, 'blocker_codes':codes, 'can_confirm':can_confirm,
            'current':current, 'expected_version':current['version'] if current else None,
            'history':[public(row) for row in history], 'provider':'visualcrossing',
            **weather_credentials.status(), 'season_id':season_id, 'field_id':field_id,
            'latitude':field.centroid_lat, 'longitude':field.centroid_lon,
            'sowing_date':season.sowing_date.isoformat() if season.sowing_date else None}


def confirm(season_id, field_id, request, user):
    values = request.model_dump(mode='json',exclude={'expected_version'})
    weather_credentials.reject_secret_metadata(values)
    with get_session_factory()() as db:
        actor(db,user,season_id,field_id)
        season,field = resources(db,user,season_id,field_id)
        source = snapshot(season,field)
        if request.latitude != source['latitude'] or request.longitude != source['longitude']:
            raise HTTPException(409,'WEATHER_COORDINATES_CHANGED')
        requested_end = season.sowing_date + timedelta(days=request.growth_days+12)
        if request.coverage_start > season.sowing_date or request.coverage_end < requested_end:
            raise HTTPException(422,'BLOCKED_WEATHER_COVERAGE')
        rid = resource_id(season_id,field_id)
        old = audit._active(db,user.org_id,'weather',rid)
        if request.expected_version != (old.version if old else None):
            raise HTTPException(409,'AUTHORITY_VERSION_CONFLICT')
        payload = {**values, **source, 'requested_start':season.sowing_date.isoformat(),
            'requested_end':requested_end.isoformat(), 'coverage_status':'AUTHORIZED_REQUEST_RANGE_NOT_FETCHED'}
        try:
            if old:
                audit._invalidate(db,old,'SUPERSEDED_BY_AUTHORIZED_CONFIRMATION',user.user_id)
                db.flush()
            db.add(SourceAuthority(version=uuid.uuid4().hex,org_id=user.org_id,kind='weather',
                resource_id=rid,active_key=audit._key(user.org_id,'weather',rid),
                source_fingerprint=audit.digest(source), source_ref=request.source_ref,
                source_version=request.source_version,payload_json=json.dumps(payload,ensure_ascii=False),
                confirmed_by=user.user_id,confirmer_role=user.role,confirmed_at=utc_now()))
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409,'AUTHORITY_VERSION_CONFLICT') from exc
    return view(season_id,field_id,user)


def revoke(season_id,field_id,request,user):
    with get_session_factory()() as db:
        actor(db,user,season_id,field_id)
        row = audit._active(db,user.org_id,'weather',resource_id(season_id,field_id))
        if not row or row.version != request.expected_version:
            raise HTTPException(409,'AUTHORITY_VERSION_CONFLICT')
        audit._invalidate(db,row,request.reason,user.user_id)
        db.commit()
    return view(season_id,field_id,user)
