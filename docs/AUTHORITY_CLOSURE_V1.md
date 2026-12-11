# Source authority closure

Apply Alembic revision `0014_source_authority` before running this version. No production migration is run by this change. The additive table retains superseded, invalidated and revoked confirmations; a nonempty audit table cannot be downgraded automatically.

## Planting system

The business source is the explicitly confirmed `GrowingSeason.cultivation_method` for an authorized farm/season. The existing native cultivation form offers exactly `机插` and `直播` (`cultivation_algorithm/web/index.html`, Canonical source `e1276f97b17ef2a70b7eacb644f86cd0df568d00`). Native `CultivationSystem` defines `transplant` and `direct` in `cultivation_algorithm/models.py`.

`planting-method-v1` maps `机插 → transplant`, `直播 → direct`. Confirmation records the previous raw business value, new value, mapping version, source record/version, persistent confirmer/role and timestamp. Unknown/null values and aliases are not inferred, and a season name is never an authority. Both preflight and final batch validation re-resolve the durable confirmation.

## M3M

Initial scope is one registered georeferenced four-band GeoTIFF. A manager must explicitly assign each of R/G/RE/NIR to a distinct 1-based index. File hash and raster count/names/CRS/transform are inspected; the service also fingerprints asset scope, file set, metadata and source provenance. There is no default band order.

Confirmation is scoped to the persistent user's current farm permission and role. GET/qualification/dispatch revalidate the original confirmer and source. File/hash/count/mapping/metadata/source/spatial binding changes, role or assignment revocation, explicit replacement and revocation invalidate the old confirmation durably. Updates use expected-version comparison, a conditional update and a unique active key; concurrent stale writers receive 409 and cannot replace history.

The source version is part of the submission fingerprint. The unified executor overwrites client-supplied band order with the resolved authority before adapter dispatch. Historical `band_info` alone cannot authorize execution. Split-band modes remain blocked.

## API and product controls

- `GET /api/agent/algorithm-tools/authority/{planting|m3m}/{resource_id}`: current state, permitted actions and up to 20 audit revisions.
- `PUT .../authority/planting/{season_id}`: `expected_version`, `business_value`, `source_ref`, `source_version`.
- `PUT .../authority/m3m/{asset_id}`: `expected_version`, `asset_hash`, explicit `roles`, `source_ref`, `source_version`.
- `POST .../authority/{kind}/{resource_id}/revoke`: `expected_version`, `reason`.

The product shows current confirmer, source/version, audit history and permission-aware edit/revoke controls. Authority changes clear prior spatial qualification; Cultivation rechecks its preflight. The server independently enforces all permissions and source checks. Source record identifiers should identify governed business documentation and must not contain credentials or signed URLs.

Confirmation proves an authorized source attestation, not scientific accuracy or field effectiveness. Runtime verification and production deployment are separate gates. Consumer pins and native scientific code are unchanged.
