# TEST RESULTS

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Check | Result | Evidence / scope |
| --- | --- | --- |
| Backend selected regression | 406 passed, 4 warnings | backend-final.log; 20 selected contract/auth/authority/adapter/result/lifecycle/migration test files |
| Focused final security/migration | 13 passed, 4 warnings | final-security-migration.log; overlaps 12 cases above, adds typed public-envelope HTTP test (407 unique total) |
| Frontend full suite | 674 passed, 0 failed | frontend-final.log; node --test --test-reporter=tap tests/*.test.mjs |
| Frontend baseline | 13 resolved, 0 retained | Individual classification in FRONTEND_BASELINE_FAILURE_AUDIT.md |
| Typecheck | PASS | typecheck.log; npm run typecheck |
| Production build | PASS | build.log; npm run build; artifact hashes in SOURCE_IDENTITY.json |
| Canonical weather/redaction/coverage | 79 passed | canonical-weather-tests.log; separate algorithm process |
| Canonical Satellite owner/cache | 35 passed | canonical-satellite-tests.log; separate algorithm process |
| Browser general + supplemental | 110 accepted captures | 90 accepted general +20 supplemental; old five /login captures excluded |
| Browser governed Phenology | 25 passed | phenology-visual/audit.json; previous merged native response snapshot |
| Browser product interactions | 83 passed | interaction-visual/BROWSER_EVIDENCE.json; actual Vue with test-only API |
| Public response revalidation | 5/5 path-safe, identities preserved | PUBLIC_RESPONSE_REVALIDATION.json |
| Known configured-secret scan | 0 matches | SECRET_SCAN.json; no secret values/hashes printed |
| Selected downloaded JSON path scan | 8 files, 0 matches | Existing successful scientific downloads |
| Git whitespace | PASS | git diff --check |
| Target PostgreSQL migration | NOT RUN | No production/target DB connection; release blocker remains |
| Full historical backend suite | NOT RUN | Selected final release contracts only; not claimed as full regression |

Initial attempts are not hidden: old frontend baseline reproduced 13 failures; old lifecycle tests lacked the now-required Phenology dispatch context; four legacy-route assertions expected earlier 422/403 rather than the new pre-dispatch 409; the direct private routing-helper test bypassed the actual public validation boundary. These tests were corrected without enabling bypasses. Canonical initial execution lacked skimage in the minimal backend venv, then mixed algorithm processes collided on generic config/web_app module names. Reusing the existing scientific Python environment and running suites separately resolved the harness issue without modifying Canonical source. The first typed endpoint unit test needed refresh_task mocked alongside get_task_envelope; the final HTTP test passed.

No expensive external runtime was repeated. Backend conftest forces disposable SQLite, unreachable external-service sentinels and blank provider credentials. Canonical suites use their existing mocked provider contracts. Browser submissions are intercepted test responses. No test is presented as production data validation.
