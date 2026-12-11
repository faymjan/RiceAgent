# FINAL AGENT DECISION AUDIT

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Case | Decision | Invariant | Evidence |
| --- | --- | --- | --- |
| Knowledge only | ANSWER_WITHOUT_TOOL | No submission/task; knowledge evidence stays separate | slice1a C / agricultural routing detection |
| View existing result | READ_EXISTING_RESULT | Exact authorized identity; zero task creation | slice1a C,D and runtime exact reads |
| Explain existing result | READ_EXISTING_RESULT + explanation | Read original scientific result; no dose fusion | slice1a C,D; result explanation/conflict services |
| Explicit RGB | EXECUTE_SELECTED_TOOL or blocker | requested_tool preserved; needs formal envelope | agricultural routing single_tool cases |
| Explicit M3M | EXECUTE_SELECTED_TOOL or blocker | No RGB fallback when mapping missing | slice1a E; source authority and frontend P7 cases |
| Explicit Satellite | EXECUTE_SELECTED_TOOL or blocker | Upload and auto modes distinguish availability | satellite workflow + single_tool routing |
| Explicit Cultivation | EXECUTE_SELECTED_TOOL or blocker | Resolve soil, planting and weather on server | slice1a governed N,O; weather authority |
| Explicit Phenology | Controlled submission or provenance blocker | No client numeric parameters; no tool substitution | phenology governed production rejection |
| Unspecified fertilizer prescription | NEEDS_USER_CHOICE when multiple | Eligible candidates selectable; no ranking invented | slice1a F and browser assistant-choice |
| Management plan | Cultivation intent / minimum missing inputs | No automatic spatial prescription merge | routing missing_core_inputs + cultivation governed |
| Fresh/recalculate | FRESH_REQUIRED | Old result kept; new reservation/execution; conflicting read/fresh rejected | slice1a I; slice1b key conflict; native reuse/fresh records |
| Missing data | NO_ELIGIBLE_TOOL / blocked qualification | Known missing source/scope only; no guessed soil/weather/parameters | source/weather/phenology tests |
| Multi-tool comparison | Read comparison; NOT_COMPOSABLE for auto chain | No unverified rank, mean or fused dose | slice1a R; joint explanation service |
| Unsupported request | Answer boundary / no eligible tool | No invented artifact, mode or execution | strict schema + blocked modes contract |
| Task status | QUERY_STATUS | Read existing task; no new submission | slice1a C and task lifecycle |
| Cancel | Lifecycle-specific request | Sync no cancel; acknowledgement != terminal | slice1a L; slice1b reconciliation; 5-width browser cancel fixtures |

## Single decision authority

`agricultural_tool_routing_service` and `algorithm_submission_service` own intent/decision/submission. `assistantExecution.ts` returns no tool-selection rationale when orchestration_decision is absent. UI no longer reconstructs choice from user text. The three stale P7 tests now supply explicit decision payloads and check exact explanations, candidate count and no silent fallback. `requested_tool`, `execution_freshness`, selected assets and the expected input fingerprint remain part of the formal request.

Existing-result selection is independent of a currently browsed field draft; its original task scope controls authorization. Explicit FRESH_REQUIRED keeps the old result and creates a new identity only after requalification. An uncertain outcome retains its reservation; a new request key cannot silently bypass it. Missing authority produces a blocker and the relevant source-confirmation surface; the system does not synthesize a scientific confirmer.

AUTO_CROSS_ALGORITHM_CHAIN = DISABLED. Contract tests, not a new live LLM evaluation, cover this matrix. No comparative scientific accuracy claim or empirical routing accuracy score is made.
