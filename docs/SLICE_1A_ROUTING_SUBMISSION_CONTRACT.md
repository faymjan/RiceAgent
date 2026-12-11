# Gate 0 / Slice 1A routing and submission contract

This change implements contract and delegation boundaries, not five-tool runtime
enablement. `FULL_PROFESSIONAL_DISPATCH_CLOSURE=NOT_DONE_THIS_SLICE`.

## Authoritative path and compatibility

`agricultural_tool_routing_service.prepare_route` / `routing_intent` /
`orchestration_decision` own the orchestration decision. `/route` serializes the
typed decision and consumes explicit tool, freshness and submission intent.
Non-cultivation `/recommend` is a thin adapter into that path using authorized
imagery records; client `has_*` flags cannot prove eligibility. Cultivation
recommendation retains its existing governed preflight.

The old `/create-task` professional flow is **not switched**. Its frozen
`_recommend_legacy_task_record` and four `pending_wrapper` registration branches
remain for compatibility. They do not implement the new orchestration contract,
are not replayed, and have no new downstream dispatch. This retained legacy
registration policy is an explicit exception, not a second new planner.

The frontend serializer defaults to `PLAN_ONLY`; a candidate choice does not
grant execution permission. Explicit execution uses existing `EXECUTE_IF_READY`
plus the versioned submission envelope. A legitimate old request still parses;
an old execution request without an envelope reports `SUBMISSION_ENVELOPE_REQUIRED`
instead of creating an uncontrolled single-input task. No 422 retry or field
dropping is used. Expert recommendations consume the backend decision and do not
enable the four professional generation flows.

## Wire changes

| Contract | Values / behavior | Evidence and implementation |
|---|---|---|
| `requested_tool` | Existing five canonical keys; strict literal | decision source §4; agricultural_routing schema / agentRouting.ts |
| `execution_freshness` | Existing frontend `REUSE_ALLOWED`, `FRESH_REQUIRED`; text fresh also consumed | decision source §3–4; routing_intent / submit |
| `orchestration_decision` | Existing five frontend decisions plus `READ_EXISTING_RESULT`, `QUERY_STATUS`, `INTENT_CONFLICT`, `NOT_COMPOSABLE` | typed response serialization; exact reads are distinct from fingerprint reuse |
| `submission.contract_version` | New `1.0`; strict tool/mode, ordered asset roles, scope/AOI reference, parameters/source reference, request and idempotency identities | algorithm_submission schema / service |
| `mode` | New `rgb_single`, `rgb_bands`, `m3m_multiband`, `m3m_bands`, `satellite_auto_stac`, `satellite_upload`, `satellite_background`, `cultivation_single`, `cultivation_batch`, `phenology_sync`, `phenology_async` | usage evidence input modes; decision source §6 lifecycle |
| Result access | `result_readability` and `artifact_readability` keep missing files separate from exact historical object access | existing Results Registry authorization and file status |
| Result semantics | Satellite qualitative summary uses zone ids, no product-dose/machine permission; Phenology explicitly prediction; provider raw unchanged | existing adapter response mapping, diagnostic isolation regression |

Request and response examples are executable synthetic fixtures in
`tests/test_slice1a_contract.py` and frontend `tests/slice1a-contract.test.mjs`.
The latter runs real TypeScript serialization, Python schema/decision/response
serialization, then the real TypeScript presentation adapter.

## Submission authority and persistence

`algorithm_submission_service.submit` requires server-established role and
re-resolves authorized inputs on every attempt. `AuthorizedInputs` and
`SubmissionPorts` are server-only injection interfaces, never request schemas.
No implementation of a production in-memory ledger or fake resolver is installed.
Missing production dependencies return blockers before registering any task.

Fingerprints conservatively hash tool/mode/version, org, ordered asset roles and
versions, scope/geometry reference, parameters including units, source versions
and translated native input. Only the explicitly unordered `field_ids` set is
sorted; geometry is not normalized and dose is not rounded. Missing/unknown
version evidence prevents reuse. Result reuse requires authorized user/org,
purpose, input fingerprint, successful status and readable artifacts.

The request ledger contract is separate: same key/input replays, same key with
different input conflicts, a second fresh or explicit retry uses a new key and
execution identity. Tests prove **sequential mock** call counts only. Persistent
reservations, concurrency, cancellation/timeout reconciliation and atomic writes
are Slice 1B dependencies; no cross-process guarantee is claimed.

Single-file translators delegate the existing unified execution service and its
Registry. Its new optional `required_execution_type` guard rejects mismatched
adapter modes before task creation. No facade polls after asynchronous acceptance.
The old `_wait_for_task` helper remains; production wait-loop/platform decoupling
is deferred to Slice 1B, and the new route no longer calls that helper.

Cultivation delegates its existing preflight and batch service, never the generic
single-input path. Its final batch check now compares full inputs against the
preflight snapshot before **any** identity creation. Its existing idempotency
fingerprint v2 includes binding and per-field input snapshot, sorting fields.
Old keys whose legacy fingerprint cannot prove equivalence fail with conflict;
they are not silently replayed or overwritten. No database schema changes.
`plantingSystem = season_name` remains unresolved: the default facade explicitly
blocks it. Only an injected server mapping authority can approve a matching
synthetic preflight in tests. No production mapping provider is configured and
no business season label is interpreted or changed.

## Isolation and validation

Run from `rice-agent-backend` using the existing virtual environment:

```text
.venv/Scripts/python.exe tests/run_slice1a.py -q tests/test_slice1a_contract.py tests/test_slice1a_governed.py tests/test_cultivation_sampling_contract.py tests/test_agricultural_tool_routing.py tests/test_multispectral_unverified_diagnostic_isolation.py tests/test_five_algorithm_adapters.py
```

The runner blocks outbound socket connections and child processes before app or
conftest imports, suppresses developer dotenv loading, and uses the existing
conftest's temporary SQLite/Registry paths. The only socket exception is the
stdlib Windows socketpair caller used for in-process asyncio wakeup. No user
network settings change. Test doubles and synthetic fixture data stay in tests.

Legacy route tests intentionally change expectations from implicit dispatch and
automatic chains to no-dispatch/envelope-required/chain-disabled. Dose/unit,
result-identity, authorization and batch isolation checks remain tested. The
engineering 80-case fixture now expects blocked provenance-less Phenology and
disabled chains. No tests are skipped to hide those behavior changes.

Frontend checks: `npm run typecheck`, `npm run build`, and targeted Node tests.
No lint script is configured. Test/build results are not runtime evidence.

## Remaining dependencies and review gate

- `SubmissionPorts.resolve`: authoritative per-mode asset/version, geometry,
  spatial eligibility, parameter source/confirmation and stable native snapshot.
- Durable request reservation/outcome reconciliation integrated with existing
  Registry; replay must recheck access and retain uncertain outcomes.
- File-group authority and translators for RGB/M3M split bands; boundary lineage.
- Explicit sync Phenology / internal Satellite adapter mode selection. Native
  capabilities remain declared even where current translators are blocked.
- Cultivation controlled planting-system mapping source; no season-name guessing.
- Stable committed Satellite source from the algorithm owner; no source-pin change.
- Slice 1B professional entry wiring and real mode/runtime verification, followed
  by results/UI slices. Four legacy wrappers and their old records remain.

Behavior is user-visible: candidate choice, blockers, exact-result access and
default submission intent change. `VISUAL_PRODUCT_QUALITY_GATE=PENDING`; no Vue
templates/styles changed, but this is not visual acceptance. Draft PR only: no
merge, deployment, migrations or user-service restart.
