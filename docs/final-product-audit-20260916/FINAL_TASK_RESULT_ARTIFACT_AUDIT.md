# FINAL TASK RESULT ARTIFACT AUDIT

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

## Fact sources and legacy classification

| Search / location | Classification | Formal-path result |
| --- | --- | --- |
| agent_algorithm_tool_service._created_task_inputs: pending_wrapper and queued-only create_algorithm_task | Deprecated retained legacy compatibility | Public /create-task now 409; no new wrapper task. |
| ModeLifecycle.consumer_wiring=PENDING_WRAPPER for RGB/M3M bands | Still-used compatibility vocabulary describing blocked wiring | Qualification rejects these modes; no queue dispatch. |
| useExpertTool fallback services.createTask and old generic workbench branches | Deprecated retained / unreachable under current wired professional components | Default Cultivation uses submitAlgorithm; spatial/Satellite/Phenology have formal components; server guard blocks fallback. |
| algorithm_service legacy RGB/UAV/Satellite gateways | Deprecated retained internal functions | New external POST execution closed. Historical read/progress/download URLs retained and scoped. |
| algorithm_submissions vs existing task/result/file registries | Complementary facts, not duplicate task registries | Ledger owns idempotency/reconciliation; task registry owns execution/lifecycle; result/file records own scientific outputs and availability. |
| client-provided authority truth | Rejected input | Source versions re-resolved and rechecked before native dispatch. |
| raw local path / runtime process path | Private audit metadata | Public JSON projection redacted; scientific raw result retained internally. |

The registries are file-backed for runtime task/result/file records, while reservations and authority history are SQL-backed. That existing storage design is not replaced in this audit. Multi-worker deployment/storage durability still needs operational verification; no claim of distributed transactional atomicity is made.

## Lifecycle

| Mode | Execution | Cancellation | Retry / result read | Runtime boundary |
| --- | --- | --- | --- | --- |
| RGB async | Registered/queued/native progress/terminal | REQUESTED != CANCELLED | New identity / GET zero new tasks | Terminal cancellation unconfirmed |
| M3M async | Registered/queued/native progress/terminal | Native confirmed cancellation exists | New identity / GET | Machine package ownership pending |
| Cultivation parent + children | Parent aggregation; isolated async children | Child native request only; parent no native ID | Failed-field retry new request; successful children retained | Partial failure native injection not run |
| Satellite formal sync | SUBMITTING → WAITING_REMOTE → success/failure or outcome_unconfirmed | No action | New identity / GET | HTTP interruption != cancelled |
| Phenology sync | Direct native predict, result persisted | No action | New identity / GET | Controlled only |
| Phenology async | Native async submit/poll/result | Async eligible states only | New identity / GET | Too fast to prove cancel terminal |

Immediate completion need not fabricate RUNNING. Cancellation UI hides repeat cancel after request acknowledgement; it cannot label timeout/interruption as cancellation. Partial success is only offered for supported batch aggregation, not synchronous Satellite or single Phenology.

## Result/artifact/evidence closure

Results retain raw scientific response, input snapshot, source versions, warnings and stable original identity. Public output redacts internal paths, credentials and signed URLs without overwriting that record. Download permission inherits the authorized task/result scope; path resolution uses the configured artifact root/host allowlist. Artifact lists contain actual files and protected proxy URLs only when available; empty result files show an explicit boundary instead of invented cards.

RGB/M3M product rate metadata distinguishes product mass from nitrogen. Satellite qualitative projection strips dose/machine references and displays diagnostic zones; quantitative upload keeps actual TIF/ZIP semantics. The Satellite screenshot fixture's qualitative state is not a new native result. Cultivation JSON/PDF is a management plan, never automatically merged into spatial fertilizer output. Phenology displays ten predicted stages (direct-sown transplant slot is not applicable), with no confidence/map/current observation. Evidence remains a separate source tab/drawer and does not become numeric algorithm truth.

M3M machine-package owner review is pending even where an artifact exists. No QR is synthesized without a real reference. Downloading a package never means dispatching to machinery/cloud; no receipt-backed dispatch exists. Eight selected downloaded JSON artifacts were scanned with no absolute-path findings; this is a sampled artifact check, not blanket certification of every historical archive.
