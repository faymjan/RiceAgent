# FIVE TOOL CAPABILITY MATRIX

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Tool / mode | Status | Native implemented | Agent exposed | Wired | Runtime verified | Production authority | User-visible | Blocker | Product wording |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| RGB single orthomosaic | CURRENT_RUNTIME_PASS | Yes | Yes | Yes | PASS inherited | Scoped asset/provenance | Yes | Operational agronomic review | 单 RGB 正射影像；本次输入须核验 |
| RGB R/G/B bands | BLOCKED_NOT_INTEGRATED | Native capability declared | Disabled | No | No | No formal binding | Disabled option | Consumer band integration | 三文件尚未接入 |
| RGB diagnostics | INTERNAL_ONLY | Yes | No normal action | Internal only | No separate product claim | No production claim | Internal | Diagnostics are not a new prescription | 内部诊断 |
| M3M multiband | CURRENT_RUNTIME_PASS | Yes | Yes | Yes | PASS inherited | Server mapping PASS | Yes | Machine-package owner review | 经来源确认的多波段影像 |
| M3M split bands | BLOCKED_NOT_INTEGRATED | Native capability declared | Disabled | No | No | No formal binding | Disabled option | Consumer split integration | 分文件尚未接入 |
| M3M preview | DEFERRED_ADVANCED | Conditional artifacts | Conditional | Authorized artifact path | Artifact read verified; no blanket preview claim | Artifact availability | Only when available | Separate preview availability | 仅显示实际可读预览 |
| M3M controlled diagnosis | INTERNAL_ONLY | Yes | No normal action | Diagnostic isolation | Contracts; prior internal evidence | Not prescription authority | Internal | Unverified diagnostic metrics excluded | 受控诊断，不作生产处方 |
| Cultivation single | CURRENT_RUNTIME_PASS | Yes | Yes | Yes | PASS inherited | Planting/soil/weather PASS | Yes | Provider quota for new work | 独立田块栽培方案 |
| Cultivation batch | CURRENT_RUNTIME_PASS | Per-field native children | Yes | Yes | Two-field PASS inherited | Each field resolves independently | Yes | Later fresh batch quota failure | 逐田独立结果；历史成功保留 |
| Cultivation cancel | DEFERRED_ADVANCED | Child async only | Task action by lifecycle | Child only | No new terminal proof | Original task scope | Child only | Parent has no native cancellation ID | 请求取消不等于已取消 |
| Cultivation partial failure/retry | DEFERRED_ADVANCED | Child failure supported | Conditional | Yes | Contract/UI only | Requalified new request | Only partial/failed state | NOT_RUN_NO_SAFE_NATIVE_FAILURE_INJECTION | 保留成功田块，失败田块新建执行 |
| Satellite upload/file_id | CURRENT_RUNTIME_PASS | Yes | Yes | Yes | PASS inherited | Registered asset/hash/native binding | Yes | Field operational review | 上传或选择已登记地理影像 |
| Satellite auto STAC | BLOCKED_EXTERNAL_PROVIDER | Yes | Search with error state | Yes | 502 external provider | Scene/source final check | Yes; no ready success | External provider 502 | 影像检索服务暂不可用，可用上传路径 |
| Satellite quantitative | CURRENT_RUNTIME_PASS | Yes | Yes | Yes | Upload quantitative PASS | Quality/pixel gate | When native quantitative | No machinery receipt | 按真实产物元数据读取剂量 |
| Satellite qualitative | CONTROLLED_RUNTIME_ONLY | Yes | Yes | Yes | Contract/UI, not new native run | Native degradation gate | When qualitative | No numeric prescription authority | 诊断分区，不提供数值处方 |
| Satellite QR/download | CURRENT_RUNTIME_PASS | Download yes; QR conditional | Protected download | Yes | TIF/ZIP downloaded + SHA | Task/org/download permission | Actual refs only | No invented QR or URL | 文件下载不代表云端或农机下发 |
| Satellite cloud dispatch | UNSUPPORTED | No receipt-backed product | No | No | No | None | No | No dispatch integration | 不支持云端/农机下发声明 |
| Phenology direct sync | CONTROLLED_RUNTIME_ONLY | Yes | Internal API mode | Yes | PASS_CONTROLLED inherited | Controlled fixture authority only | No separate sync UI | BLOCKED_PARAMETER_PROVENANCE | 受控同步预测 |
| Phenology direct async | CONTROLLED_RUNTIME_ONLY | Yes | Yes | Yes | PASS_CONTROLLED inherited | Controlled fixture authority only | Controlled workspace | BLOCKED_PARAMETER_PROVENANCE | 受控预测，不直接用于生产决策 |
| Phenology transplant | BLOCKED_AUTHORITY | Native input exists | Dates visible | Fail closed | No applicable native proof | Applicability absent | Blocked explanation | BLOCKED_PARAMETER_APPLICABILITY | 日期齐备仍须参数适用性确认 |
| Phenology cancel | DEFERRED_ADVANCED | Async native | Async only | Yes | NOT_RUN_TASK_COMPLETED_TOO_FAST | Original task scope | Only cancellable async task | No terminal runtime proof | 取消请求不表示任务已停止 |
| Phenology production authority | BLOCKED_AUTHORITY | Reference recovery only | Read-only provenance | Fail closed | Production rejection tested | Not established | Explicit blocker | BLOCKED_PARAMETER_PROVENANCE | 品种参数来源与生产适用性待确认 |
| Phenology confidence | UNSUPPORTED | No | No | No | No | None | No | Not in contract | 不显示置信度 |
| Phenology spatial result | UNSUPPORTED | No | No | No | No | None | No | Not in contract | 不显示地图或观测结果 |

`CURRENT_RUNTIME_PASS` records an existing controlled/native integration success; it is not a production deployment certificate. `CONTROLLED_RUNTIME_ONLY` for qualitative rendering records contract/UI coverage, explicitly not a new qualitative native execution. No row is PRODUCTION_READY. M3M preview and cancellation/partial-failure advanced rows remain conservative because the evidence is conditional or incomplete.
