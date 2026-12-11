"""Durable, scoped, revocable confirmations with optimistic concurrency.

Planting values are the existing cultivation business form choices (机插/直播).
No alias/keyword/season-name inference is performed. Band roles are supplied
explicitly by a scoped manager, bound to inspected file contents and metadata.
"""
from __future__ import annotations
import hashlib
import json
import uuid
from pathlib import Path
from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from app.db.models import SourceAuthority, User, utc_now
from app.db.session import get_session_factory
from app.services import authorization_service as permissions, data_scope_service as scope
from app.services.auth_context_service import CurrentUserContext

PLANTING_MAPPING = {'机插': 'transplant', '直播': 'direct'}
PLANTING_MAPPING_VERSION = 'planting-method-v1'
BAND_MAPPING_VERSION = 'm3m-four-band-v1'
ROLES = permissions.FARM_MANAGEMENT_ROLES


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str,
                                     allow_nan=False).encode()).hexdigest()


def _key(org, kind, resource):
    return digest([org, kind, resource])


def fingerprint_ref(authority):
    # Audit history contains legitimate null invalidation fields. Only required
    # identity fields belong in the strict source-version completeness contract;
    # the entire resolved attestation is still included in asset/native snapshots.
    return {key: authority[key] for key in ('version', 'source_ref', 'source_version',
        'source_fingerprint', 'confirmed_by', 'confirmer_role', 'confirmed_at', 'mapping_version')}


def _resource(db, user, kind, resource):
    if kind == 'planting':
        return scope.ensure_season_access_for_user(db, user, resource)
    if kind == 'm3m':
        return scope.ensure_imagery_asset_access_for_user(db, user, resource)
    raise HTTPException(404, 'unknown source authority kind')


def _actor(db, user, kind, resource):
    # Recheck the persistent principal. A caller-supplied role or test_default
    # bypass must never create a production authority attestation.
    actor = db.get(User, user.user_id)
    if not actor or actor.org_id != user.org_id or actor.role != user.role or actor.role not in ROLES:
        raise HTTPException(403, 'scoped source confirmation privilege required')
    trusted = CurrentUserContext(user_id=actor.id, org_id=actor.org_id, role=actor.role,
                                 source='source_authority_revalidation')
    _resource(db, trusted, kind, resource)
    return actor


def source_snapshot(kind, resource):
    if kind == 'planting':
        return {'season_id':resource.id, 'org_id':resource.org_id, 'farm_id':resource.farm_id,
                'field_id':resource.field_id, 'business_value':resource.cultivation_method,
                'mapping_version':PLANTING_MAPPING_VERSION}
    try:
        import rasterio
        with Path(resource.storage_path).open('rb') as stream:
            checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
        if checksum != resource.file_hash:
            raise ValueError('asset content changed')
        with rasterio.open(resource.storage_path) as image:
            if image.count != 4 or not image.crs:
                raise ValueError('four georeferenced bands required')
            raster = {'count':image.count, 'crs':image.crs.to_string(), 'transform':list(image.transform),
                      'width':image.width, 'height':image.height, 'descriptions':list(image.descriptions)}
        if resource.asset_type != 'UAV_MULTISPECTRAL_ORTHOMOSAIC' or resource.modality_confirmed is not True:
            raise ValueError('confirmed multispectral multiband asset required')
        if resource.provenance_status not in {'CONFIRMED', 'PARTIALLY_CONFIRMED'}:
            raise ValueError('registered source provenance required')
    except (OSError, ValueError, ImportError) as exc:
        raise HTTPException(409, 'M3M_ASSET_SOURCE_UNVERIFIED') from exc
    return {'asset_id':resource.asset_id, 'asset_hash':checksum, 'raster':raster,
            'mapping_protocol':BAND_MAPPING_VERSION,
            'file_set_digest':digest([resource.storage_path, resource.storage_backend, resource.boundary_path]),
            **{key:getattr(resource, key, None) for key in ('org_id','farm_id','field_id','season_id',
                'band_info','updated_at','source_type','source_origin_status','provenance_status',
                'asset_type','modality_confirmed','multispectral_composite','bbox','crs','resolution')}}


def _active(db, org, kind, resource):
    return db.scalar(select(SourceAuthority).where(SourceAuthority.active_key == _key(org,kind,resource)))


def _invalidate(db, row, reason, actor):
    changed = db.execute(update(SourceAuthority).where(SourceAuthority.version == row.version,
        SourceAuthority.active_key.is_not(None)).values(active_key=None, invalidated_at=utc_now(),
        invalidation_reason=reason, invalidated_by=actor)).rowcount
    if changed != 1:
        raise HTTPException(409, 'AUTHORITY_VERSION_CONFLICT')


def _public(row):
    return {'version':row.version, 'source':row.source_ref, 'source_ref':row.source_ref, 'source_version':row.source_version,
            'confirmer':row.confirmed_by, 'confirmed_by':row.confirmed_by, 'confirmer_role':row.confirmer_role,
            'confirmed_at':row.confirmed_at.isoformat(), 'source_fingerprint':row.source_fingerprint,
            'invalidated_at':row.invalidated_at.isoformat() if row.invalidated_at else None,
            'invalidation_reason':row.invalidation_reason, 'invalidated_by':row.invalidated_by,
            **json.loads(row.payload_json)}


def resolve(db, user, kind, resource):
    resource_id = resource.id if kind == 'planting' else resource.asset_id
    row = _active(db, user.org_id, kind, resource_id)
    if row is None:
        return None
    reason = None
    try:
        confirmer = CurrentUserContext(user_id=row.confirmed_by, org_id=row.org_id,
                                       role=row.confirmer_role, source='source_authority_revalidation')
        _actor(db, confirmer, kind, resource_id)
    except HTTPException:
        reason = 'CONFIRMATION_AUTHORITY_REVOKED'
    try:
        if digest(source_snapshot(kind, resource)) != row.source_fingerprint:
            reason = 'SOURCE_OR_MAPPING_VERSION_CHANGED'
    except HTTPException:
        reason = 'ASSET_FILE_OR_SPATIAL_SOURCE_CHANGED'
    if reason:
        _invalidate(db, row, reason, 'system:source_revalidation')
        db.commit()
        return None
    return _public(row)


def view(kind, resource_id, user):
    with get_session_factory()() as db:
        resource = _resource(db, user, kind, resource_id)
        current = resolve(db, user, kind, resource)
        try:
            _actor(db, user, kind, resource_id)
            can_confirm = True
        except HTTPException:
            can_confirm = False
        history = db.scalars(select(SourceAuthority).where(SourceAuthority.org_id == user.org_id,
            SourceAuthority.kind == kind, SourceAuthority.resource_id == resource_id)
            .order_by(SourceAuthority.confirmed_at.desc()).limit(20)).all()
        return {'kind':kind, 'resource_id':resource_id, 'ready':bool(current), 'current':current,
                'can_confirm':can_confirm, 'expected_version':current['version'] if current else None,
                'business_value':resource.cultivation_method if kind == 'planting' else None,
                'business_choices':list(PLANTING_MAPPING) if kind == 'planting' else [],
                'asset_hash':resource.file_hash if kind == 'm3m' else None,
                'history':[_public(row) for row in history]}


def confirm(kind, resource_id, request, user):
    with get_session_factory()() as db:
        _actor(db, user, kind, resource_id)
        resource = _resource(db, user, kind, resource_id)
        old = _active(db, user.org_id, kind, resource_id)
        if request.expected_version != (old.version if old else None):
            raise HTTPException(409, 'AUTHORITY_VERSION_CONFLICT')
        previous = resource.cultivation_method if kind == 'planting' else None
        if kind == 'planting':
            if request.business_value not in PLANTING_MAPPING:
                raise HTTPException(422, 'PLANTING_SYSTEM_MAPPING_UNRESOLVED')
            resource.cultivation_method = request.business_value
            payload = {'business_value':request.business_value, 'previous_business_value':previous,
                       'canonical_value':PLANTING_MAPPING[request.business_value],
                       'mapping_version':PLANTING_MAPPING_VERSION,
                       'business_field':'growing_seasons.cultivation_method'}
        else:
            if request.asset_hash != resource.file_hash:
                raise HTTPException(409, 'ASSET_VERSION_CONFLICT')
            payload = {'roles':request.roles, 'mapping_version':BAND_MAPPING_VERSION,
                       'band_order':','.join(sorted(request.roles, key=request.roles.get))}
        snapshot = source_snapshot(kind, resource)
        if kind == 'm3m':
            payload.update({'asset_hash':snapshot['asset_hash'], 'band_count':snapshot['raster']['count'],
                            'band_names':snapshot['raster']['descriptions']})
        try:
            if old:
                _invalidate(db, old, 'SUPERSEDED_BY_AUTHORIZED_CONFIRMATION', user.user_id)
                db.flush()
            db.add(SourceAuthority(version=uuid.uuid4().hex, org_id=user.org_id, kind=kind,
                resource_id=resource_id, active_key=_key(user.org_id,kind,resource_id),
                source_fingerprint=digest(snapshot), source_ref=request.source_ref,
                source_version=request.source_version, payload_json=json.dumps(payload,ensure_ascii=False),
                confirmed_by=user.user_id, confirmer_role=user.role))
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, 'AUTHORITY_VERSION_CONFLICT') from exc
    return view(kind, resource_id, user)


def revoke(kind, resource_id, request, user):
    with get_session_factory()() as db:
        _actor(db, user, kind, resource_id)
        row = _active(db, user.org_id, kind, resource_id)
        if not row or row.version != request.expected_version:
            raise HTTPException(409, 'AUTHORITY_VERSION_CONFLICT')
        _invalidate(db, row, request.reason, user.user_id)
        db.commit()
    return view(kind, resource_id, user)
