# Satellite formal workflow

The Professional Satellite workspace submits through the existing scoped SubmissionPort and durable idempotency ledger. Direct unified Satellite calls cannot supply an unregistered native file identity. Auto STAC and upload/file_id are synchronous; their audit is SUBMITTING → WAITING_REMOTE → SUCCEEDED/FAILED. Transport interruption remains OUTCOME_UNCONFIRMED, with no native queue, polling or cancellation claim.

The runtime must expose clean source checkpoint `0afac406ba6a29dc916062df6a3f3af9765436c5` from `satellite_fertilizer/web_app.py`. Configure the existing Satellite service URL and `ALGORITHM_RESULT_ARTIFACT_ROOT`; production also requires `ALGORITHM_REPOSITORY_HEAD` to agree with the runtime. No development host/path or provider credential is embedded in the application.

Uploads use the authorized imagery registry, verified content checksum and a server-owned native file registration. AOI is a validated EPSG:4326 Polygon/MultiPolygon, separate from the optional context field. Band roles R/RE/NIR are explicit and distinct. Scene search returns metadata only; final quality is determined by native clipping and effective-pixel gates.

Only actual native artifacts are copied into the configured consumer storage and served by the existing authorized download route. Exact reuse verifies scientific validity, local readability and checksums. Fresh requests create distinct identities; reading an existing result does not submit. Qualitative output exposes zone identifiers, quality and diagnostic files without dose metrics or machine package references.

Validation uses controlled inputs and isolated storage. The native computation and agronomic/scientific rules are unchanged. Auto STAC can independently report provider/no-scene failure while upload remains usable. The browser checks distinguish actual-runtime results from explicitly labeled UI fixtures. Existing historical records are not rewritten.
