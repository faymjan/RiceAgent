# Cultivation weather authority

The governed Cultivation path now requires a separate weather attestation for each field/season, in addition to planting and exact soil-sample binding. Legacy raw Cultivation gateway execution and unparented unified execution are blocked. Existing result reads are unchanged and do not require reauthorizing a historical source.

## Persistent contract

Reuse `source_authorities` from additive migration `0014_source_authority`; no `0015` is needed. A `weather` row uses a hashed field/season resource id and retains scope, exact registered centroid coordinates, coordinate source, provider, opaque credential reference, source/version, credential revision, unit/timezone/date policy, requested/authorized dates, explicitly confirmed growth days, confirmer/role/time and audit lineage. `created_at` is the immutable confirmation time; `updated_at` is the latest confirmation/invalidation time. Replacement and revocation append/retain audit history; expected-version CAS and the unique active key reject stale/concurrent writes. No provider response or credential value/hash is stored.

Initial provider is `visualcrossing`, reference `env:VISUAL_CROSSING_API_KEY`, units `metric`, timezone policy `provider_location` (Canonical's unset timezone override). The requested range is registered sowing date through explicitly confirmed growth days plus the Canonical 12-day buffer. No growth-duration value is inferred or prefilled. This is an authorized request range, **not proof that provider data was fetched or covers that range**; native strict-weather validation remains required.

`GET/PUT /api/agent/algorithm-tools/weather-authority/{season_id}/{field_id}` and `POST .../revoke` recheck persistent management role and org/farm/field/season scope. Readers can read authorized records but cannot write. Validation errors never echo rejected request bodies. Source identifiers are bounded references, not free-form URLs. Revocation reasons are enumerated. Known runtime credentials are rejected even if disguised as source metadata.

Source/coordinate/sowing/scope changes, policy-version changes, revoked confirmer/assignment, credential presence/revision changes or unit/timezone/provider runtime-policy changes invalidate the old active record. Qualification fingerprints include each authority version. Preflight, final batch validation and unified child execution re-resolve authority before dispatch. One invalid field blocks the entire preflight before creating children. Credential rotation/revocation must update the nonsecret revision or remove the environment reference; no credential hash is used to detect rotation.

## Local provisioning through environment indirection

No project DPAPI/secret-store bootstrap was found. Existing process environment indirection is used; the backend `.env` files are not a weather credential store. Provision a legitimately authorized credential locally into the process environment through the operator's secret mechanism. Do not put it in chat, Git, `.env`, a command-line argument, DB, logs or handoff files.

Set the following nonsecret configuration in **both** Agent and the isolated native service environment: `WEATHER_PROVIDER=visualcrossing`, `RICE_WEATHER_CREDENTIAL_VERSION=<nonsecret-version>`, `VISUAL_CROSSING_UNIT_GROUP=metric`, `WEATHER_COVERAGE_BUFFER_DAYS=12`; leave `VISUAL_CROSSING_TIMEZONE` unset and use the official default VisualCrossing base URL. Set `VISUAL_CROSSING_API_KEY` only via the local secret mechanism, then restart the relevant isolated processes and explicitly reconfirm affected field authorities. A local presence/configuration check does not prove the remote/native process has the same environment; the next controlled run must prove native identity, actual provider use and returned coverage.

The Agent sends no credential in native JSON. Native client responses/errors are redacted before task/result persistence. Raw or signed provider URLs are not valid authority references. Future authorized native stdout/stderr/artifacts require the same redaction boundary before collection. With no authorized credential, do not launch native/provider execution; preserve `BLOCKED_CREDENTIAL_REQUIRED`. Never replace strict weather with defaults, Open-Meteo or fabricated data. No provider payload/cache is included in this change; licensing/redistribution remains unverified, so a future handoff should contain only permitted metadata/hashes unless separately authorized.

## Runtime and UI boundary

The UI provides per-field source confirmation/history and credential-blocked state, clears stale qualification when source/readiness/permissions change, and shows the execution's stored weather provenance. It has no credential input. Actual JSON/PDF downloads continue through the existing protected artifact proxy; no successful files are claimed without native evidence.

This implementation does not modify Canonical scientific/weather code or production data. RGB/M3M normal runtime evidence is preserved. RGB cancel terminal acknowledgement and M3M missing advertised machine-package delivery remain separate Canonical owner follow-ups. Satellite, Phenology and split-band modes stay blocked; automatic cross-algorithm chaining stays disabled.
