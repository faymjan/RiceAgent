# FINAL SECURITY AUDIT

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

## Resolved P0s

Direct execution POSTs at `/algorithms/tasks`, cultivation-plan, rgb-fertilizer (including multipart), rgb-fertilizer/by-asset, uav-multispectral-fertilizer, satellite-fertilizer, rice-phenology, and `/agent/algorithm-tools/create-task` now authenticate and reject with GOVERNED_SUBMISSION_REQUIRED. The supported `/agent/algorithm-tools/submissions` resolves scope and source authority and records the reservation before invoking internal execution. Eight HTTP tests trap both native calls and registry writes to prove no legacy side effects.

The public JSON boundary redacts nested private filesystem paths, sensitive credential fields, known VisualCrossing values, credential-bearing/signed URLs, and HTTP/validation-error echoes. Standard service `key` fields, scientific units, stage values, relative source references, task/result IDs and source commits are preserved. Persistent task/raw result records are not mutated. A typed endpoint test verifies the actual HTTP serialization path, not only a helper function.

## Evidence

* 406 selected backend regression cases cover auth, cross-org task/result/file access, registered imagery, source revocation, scope, submission identity and authorized downloads; additional security/migration checks total 13, including one newly added typed HTTP case.
* Five saved real runtime response projections pass current public path checks and preserve task identity. See PUBLIC_RESPONSE_REVALIDATION.json and public-*.json.
* Source, migrations, frontend source/build and selected logs were scanned for actual configured secret values loaded without printing or hashing those values. SECRET_SCAN.json records zero matches and the exact file count. No secret value is placed in reports.
* Canonical weather-secret and daily-coverage suites: 79 pass. Satellite owner/cache suites: 35 pass. No provider calls were used for those tests.
* Eight selected downloaded scientific JSON files have no absolute-path matches. Screenshot PNG ancillary text metadata is checked during packaging. Actual downloaded TIF/ZIP/PDF hashes are retained from original runtime verification.

Public download metadata uses protected proxy URLs, strips storage paths, and authorizes through the parent task. HTTP URLs inside descriptions are not treated as permission to download; remote proxy hosts remain constrained by the existing allowlist/configuration. Signed provider URLs are not exposed in public JSON.

## Scope and residual operational gates

SECURITY_GATE = PASS_FOR_AUDITED_CONTRACTS_AND_SELECTED_ARTIFACTS. This is not a penetration-test certificate or an assertion that every historical private log/archive has been scanned. Default JSON responses and exception handlers are covered; streaming/native binary downloads retain their existing authorization and actual bytes. No bulk historical result rewrite or private-log deletion occurred. Production secret provisioning, storage permissions/retention and redacted logging configuration must be checked in the deployment environment.
