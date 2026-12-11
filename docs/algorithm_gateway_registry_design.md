# Algorithm Gateway Registry / 算法任务登记设计

> 本文档用于约束 rice-agent-backend 的平台级算法服务与任务登记能力。四个算法服务仍属于 `rice-algorithms` 项目并独立运行；backend 不复制、不迁移、不合并算法代码，也不改算法核心计算逻辑。

---

## 1. 设计目标

当前 algorithms gateway 已能调用栽培方案、RGB 临时上传和 RGB by `asset_id`。Algorithm Task Registry MVP 的目标是让这些调用不只是转发，而是能统一记录任务、进度、来源和上下文。

本阶段只做：

- `algorithm_services`
- `algorithm_tasks`
- `algorithm_results`
- `algorithm_result_files`
- `GET /api/algorithms/services`
- `GET /api/algorithms/tasks`
- `GET /api/algorithms/tasks/{task_id}`
- `GET /api/algorithms/tasks/{task_id}/result`
- 让现有三个入口写入 `algorithm_tasks`：
  - `POST /api/algorithms/cultivation-plan`
  - `POST /api/algorithms/rgb-fertilizer`
  - `POST /api/algorithms/rgb-fertilizer/by-asset`

本阶段不做：

- 不接 UAV。
- 不接卫星。
- 不新增地图。
- 不做多期对比。
- 不做下载代理正式权限控制。
- 不改前台 Agent Chat。
- 不改 `/api/rule-aware-answer`。

---

## 2. 架构边界

算法服务边界：

- cultivation、RGB、UAV、satellite 四个算法服务必须保持在 `rice-algorithms` 项目中独立运行。
- `rice-agent-backend` 只通过 HTTP API 调用算法服务。
- `rice-agent-backend` 承担平台级 gateway、任务登记、权限控制、结果沉淀预留、下载代理预留和智能体解释支撑。
- `rice-agent-frontend` 只能调用 `rice-agent-backend`。
- 前端禁止直连 `rgb.rice.vin`、`uav.rice.vin`、`satellite.rice.vin` 或任何算法端口。
- 大模型只能解释算法结果、风险和证据，不能替代算法计算，不能在没有真实算法结果时编造具体施肥量。

---

## 3. 本地 JSON Store

MVP 使用本地 JSON store：

```text
data/algorithm_registry/services.json
data/algorithm_registry/tasks.json
data/algorithm_registry/results.json
data/algorithm_registry/result_files.json
```

说明：

- `services.json` 保存从 Algorithm Hub 同步或 fallback 生成的算法服务清单。
- `tasks.json` 保存平台级本地算法任务。
- `results.json` 保存结构化算法结果元信息。
- `result_files.json` 保存结果文件元信息。
- `data/algorithm_registry/` 不提交 git。
- 本地 JSON store 是 MVP 方案，后续可迁移到 SQLite/PostgreSQL。

---

## 4. algorithm_services

接口：

```text
GET /api/algorithms/services
```

同步方式：

1. 优先调用 `ALGORITHM_HUB_BASE_URL/api/services`。
2. Hub 可用时，将 hub 返回服务写入 `services.json`。
3. Hub 不可用或未配置时，接口不崩溃，返回 fallback 服务清单，状态为 `degraded`。
4. fallback 清单来自 backend 配置中的四个算法服务 URL。

返回字段：

- `status`
- `source`
- `services`
- `updated_at`
- `message`

---

## 5. algorithm_tasks

`algorithm_tasks` 字段：

| 字段 | 说明 |
|------|------|
| `task_id` | 平台级本地任务 ID，如 `alg_task_xxx` |
| `algorithm_id` | 算法 ID，如 `cultivation-plan`、`rgb-fertilizer` |
| `downstream_task_id` | 下游算法服务任务 ID |
| `status` | 统一状态：`queued` / `running` / `finished` / `error` |
| `pct` | 进度 0-100 |
| `message` | 状态或错误信息 |
| `source_system` | 默认 `rice-agent-backend` |
| `source_module` | 来源入口 |
| `farm_id` | 农场 ID，可空 |
| `field_id` | 田块 ID，可空 |
| `season_id` | 生育季 ID，可空 |
| `asset_id` | 影像资产 ID；临时 RGB 上传可空 |
| `created_by` | 创建人，可空 |
| `org_id` | 组织 ID，可空 |
| `raw_request_json` | 请求摘要，不保存文件 bytes |
| `raw_progress_json` | 最近一次下游进度或响应摘要 |
| `created_at` | 创建时间 |
| `started_at` | 下游任务启动时间，可空 |
| `finished_at` | 完成或失败时间，可空 |
| `error_message` | 错误信息，可空 |
| `numeric_result_allowed` | 是否允许数值结果解释 |

遥感类任务默认遵守安全边界：

- 未 `finished` 时 `numeric_result_allowed=false`。
- `error` 时 `numeric_result_allowed=false`。
- RGB 当前即使完成，也仍作为算法辅助诊断，不在 gateway 层提取具体施肥量。

---

## 6. 任务创建

三个现有入口提交时写入本地 `algorithm_tasks`：

### cultivation-plan

```text
POST /api/algorithms/cultivation-plan
```

- 写入 `algorithm_id=cultivation-plan`。
- `downstream_task_id` 来自下游返回的 `task_id`。
- 保留原接口响应结构，额外返回 `registry_task_id`。

### rgb-fertilizer 临时上传

```text
POST /api/algorithms/rgb-fertilizer
```

- 写入 `algorithm_id=rgb-fertilizer`。
- 临时上传没有资产归属时，`asset_id=null`。
- 请求摘要只记录文件名、content_type、size_bytes 和参数，不记录文件内容。

### rgb-fertilizer by asset

```text
POST /api/algorithms/rgb-fertilizer/by-asset
```

- 写入 `algorithm_id=rgb-fertilizer`。
- 写入 `asset_id`。
- 从 Imagery Asset Registry 补齐 `farm_id`、`field_id`、`season_id`。

---

## 7. 任务查询

接口：

```text
GET /api/algorithms/tasks
```

用途：

- 返回本地 `algorithm_tasks` 列表，供 User Console / 算法任务中心展示。
- 支持按 `status`、`algorithm_id`、`source_system`、`source_module`、`farm_id`、`field_id`、`season_id`、`asset_id` 过滤。
- 支持 `limit` / `offset` 分页。
- 每个 item 增加 `has_result`，表示本地 `algorithm_results` 已有对应 `task_id` 结果缓存。

返回结构：

```json
{
  "items": [],
  "total": 0,
  "limit": 50,
  "offset": 0
}
```

权限预留：

- 当前 JSON store MVP 先按现有 mock 权限阶段运行。
- 后续必须由 backend RBAC + data_scope 在 service 查询层按 `org_id`、`farm_id`、`field_id`、`season_id`、`asset_id`、`created_by` 强制过滤。
- platform_admin 跨组织任务查看后续进入 Admin Console，不混入普通 User Console。

接口：

```text
GET /api/algorithms/tasks/{task_id}
```

这里的 `task_id` 是平台级本地任务 ID，不是下游算法任务 ID。

处理流程：

1. 从 `tasks.json` 查询本地任务。
2. 如果任务不存在，返回 404。
3. 如果存在 `downstream_task_id` 且任务未终态，根据 `algorithm_id` 调用对应下游 `/api/progress/{downstream_task_id}`。
4. 将下游状态统一映射为 `queued` / `running` / `finished` / `error`。
5. 更新本地 `raw_progress_json`、`status`、`pct`、`message`、`finished_at`、`error_message`。
6. 如果下游 progress 不可用，接口不抛 traceback，返回本地任务并记录 `error_message`。

---

## 8. 与旧接口兼容

旧接口保持原响应结构：

- `task_id` 仍表示下游算法任务 ID。
- 新增 `registry_task_id` 表示平台级本地任务 ID。
- `raw.algorithm_task_id` 同步写入本地任务 ID，便于调试。

旧接口不受影响：

- `/api/algorithms/rgb-fertilizer`
- `/api/algorithms/tasks/{algorithm}/{task_id}`
- `/api/rule-aware-answer`

---

## 9. Algorithm Results Registry

接口：

```text
GET /api/algorithms/tasks/{task_id}/result
```

这里的 `task_id` 是平台级本地任务 ID。

处理流程：

1. 根据本地 registry task ID 查询 `algorithm_tasks`。
2. task 不存在返回 404。
3. task 未 `finished` 时返回 `numeric_result_allowed=false`，提示任务未完成。
4. task 为 `error` 时返回 `numeric_result_allowed=false`，返回 `error_message`。
5. 已存在 `algorithm_results` 时直接返回缓存结果。
6. task `finished` 且没有缓存结果时，从 `raw_progress_json`、`raw_request_json` 中查找 inline metadata 或 `result_metadata.json` 路径；RGB 下游 progress 已返回真实 `data.result.stats` / `download_*` 时，也可作为 raw metadata 沉淀。
7. 能读取 metadata 时，解析 `result_summary`、`metrics`、`quality`、`warnings`、`risk_tags`、`result_files`。
8. 写入 `algorithm_results` 和 `algorithm_result_files`。
9. metadata 不存在或无法读取时，不编造指标，返回 `result metadata not found`，`numeric_result_allowed=false`。

`algorithm_results` 字段：

| 字段 | 说明 |
|------|------|
| `id` | 结果 ID |
| `task_id` | 平台级任务 ID |
| `algorithm_id` | 算法 ID |
| `algorithm_version` | 算法版本 |
| `status` | 结果状态 |
| `result_summary_json` | 结果摘要 |
| `metrics_json` | 指标 |
| `quality_json` | 质量信息 |
| `warnings_json` | 风险提示 |
| `risk_tags_json` | 风险标签 |
| `numeric_result_allowed` | 是否允许数值解释 |
| `metadata_path` | metadata 文件路径 |
| `raw_metadata_json` | 原始 metadata |
| `created_at` | 创建时间 |
| `updated_at` | 更新时间 |

`algorithm_result_files` 字段：

| 字段 | 说明 |
|------|------|
| `id` | 文件记录 ID |
| `task_id` | 平台级任务 ID |
| `result_id` | 结果 ID |
| `file_type` | 文件类型 |
| `file_name` | 文件名 |
| `storage_path` | 本地路径或对象 key |
| `download_url` | 下游或后续代理下载 URL |
| `file_size` | 文件大小 |
| `checksum` | SHA-256 |
| `created_at` | 创建时间 |

User Console 结果详情页消费方式：

- 前端只调用 `GET /api/algorithms/tasks/{registry_task_id}` 和 `GET /api/algorithms/tasks/{registry_task_id}/result`，不使用 `downstream_task_id` 查询结果。
- 详情页展示任务概览、结果状态、结果摘要、指标或 raw stats、质量信息、warnings、risk_tags 和 `algorithm_result_files` 元信息。
- `result_summary_json` 不存在时，前端可展示 raw metadata 中已存在的 stats 摘要，但不得生成不存在的自然语言摘要。
- `metrics_json` / stats 仅作为指标展示，未知字段保留原字段名，不解释为最终施肥处方量。
- `result_files` 只展示文件类型、文件名、大小、校验值和 `download_url` 是否已登记；下载代理未接入前前端不跳转下游算法服务 URL。
- `result=null` 或 `result_files=[]` 都是合法状态，页面必须显示空态而不是报错。

安全规则：

- 任务未 `finished`：`numeric_result_allowed=false`。
- 任务 `error`：`numeric_result_allowed=false`。
- `result_metadata.json` 不存在：`numeric_result_allowed=false`。
- raw 中没有明确数值结果：不能编造具体施肥量。
- 遥感追肥算法默认 `numeric_result_allowed=false`。
- 遥感处方结果必须保留风险提示：田间调查、SPAD、土壤检测、历史施肥记录、当地农技规程复核。
- 大模型只能解释算法结果、质量、风险和文件，不得替代算法计算。

### RGB by asset_id 真实 finished 链路

RGB by `asset_id` 已完成真实链路回归：

- 已登记真实 RGB GeoTIFF 资产。
- `POST /api/algorithms/rgb-fertilizer/by-asset` 返回本地 `registry_task_id` 和下游 `downstream_task_id`。
- `GET /api/algorithms/tasks/{registry_task_id}` 可刷新到 `finished`。
- `GET /api/algorithms/tasks/{registry_task_id}/result` 可写入 `algorithm_results` 和 `algorithm_result_files`。

RGB gateway 必须匹配线上 RGB 网页成功请求契约：

| 项目 | 契约 |
|------|------|
| 下游 URL | `POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription` |
| 文件字段 | `image` |
| MIME | `.tif` / `.tiff` 使用 `image/tiff` |
| 默认字段 | `levels=3`、`x_mode=r-b`、`pnc_scale=10.0`、`veg_index_mode=exg`、`crop_variety=general`、`level_ranges=` |
| 整数字段 | `Ns` / `DAT` / `levels` 必须是 `100` / `30` / `3`，不能是 float 字符串 |
| 肥料含氮量 | 非 custom 肥料不转发 `nitrogen_percent` |
| 平台上下文 | `crop_type` 不转发给 RGB 下游 |
| 大文件 | 使用流式 multipart 转发 |

`numeric_result_allowed=false` 是当前遥感追肥结果的保守安全策略，不表示任务失败；前端和智能体解释必须继续展示田间调查、SPAD、土壤检测、历史施肥记录和当地农技规程复核提示。

---

## 10. 后续阶段

后续阶段可继续扩展：

- 下载代理与鉴权。
- 失败重试。
- 权限控制。
- 前台智能体读取任务摘要进行解释。

这些均不属于本阶段。
