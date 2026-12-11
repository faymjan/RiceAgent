# FINAL AUTHORITY AUDIT

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Authority | Server-side source and scope | Version/hash/CAS | Confirmer and UI provenance | Invalidation/revoked behavior | Result |
| --- | --- | --- | --- | --- | --- |
| M3M band mapping | Authorized imagery asset and org/farm scope; no filename guessing | Source fingerprint, mapping version, unique active record, optimistic expected version | Scoped manager; original roles/source shown | Content, roles, source, permission change invalidates; re-resolve at dispatch | PASS |
| Cultivation planting mode | Existing season cultivation_method; explicit canonical mapping | Original lineage + mapping version in fingerprint | Scoped manager, never season-name inference | Changed method/protocol invalidates; revoked cannot authorize | PASS |
| Cultivation soil | Selected field's effective sampling binding; six measured soil values | Binding/source snapshots participate in input fingerprint; final recheck | Sample ID/date/source and values read-only | Missing/stale/foreign binding creates zero children | PASS |
| Weather | Server season/field centroid, dates, provider policy and credential reference | Coverage, source fingerprint, credential revision, expected version | Manager confirmation; no raw provider key in browser or record | Coordinate/date/role/source/credential change requalification; revoke durable | PASS contract; external quota remains |
| Satellite source/file/scene | Server asset access, checksum/native registration, scene provider and AOI validation | Native checkpoint/entrypoint hash and asset/source version | Metadata returned by server; scene cloud fraction is not final clipped quality | Client native file ID cannot bypass registered binding; stale binding rejected | PASS upload; STAC 502 external |
| Phenology parameters/weather fixture | Controlled SQLite/org/session marker; recovered existing fixture and exact applicability | Version, ordered parameter/source hashes, weather dataset/scope fingerprint | System importer is explicitly not scientific confirmer; production confirmation null | Source/payload/date/weather/field drift durably invalidates; revoke cannot silently reactivate | CONTROLLED PASS; production BLOCKED_PARAMETER_PROVENANCE |

Source authority is an auditable confirmation of a specific reference, not universal scientific validity. `source_authorities` preserves superseded/revoked history; uniqueness prevents concurrent active rows. Submission revalidation compares the qualified snapshot before dispatch. Org scope and current role are checked on the server; browser fields never grant authority.

Phenology reuses parameter version b408d0d1a0834f7bb7df0304bce03bf7 and parameter-set ID f15412be0a8dd2b467605d9b122d1d5b87eb74b9170a0016e891aaa586f98e8c. Fixture weather is a 15-day controlled series, not a production weather attestation. Transplant dates alone cannot establish parameter applicability. No numerical default, confirmer or provenance record was invented to pass a gate.

Authority gate = PASS_FAIL_CLOSED. Production scientific authority gate = BLOCKED for Phenology. Relevant tests include source_authority, weather_authority, slice1a_governed, slice1b_submission, satellite_workflow and phenology_governed_workflow/parameter_reuse.
