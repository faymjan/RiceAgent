# RBAC + Data Scope / 权限与数据范围设计

> 本文档定义 rice_agent_system 后续的角色权限和数据范围模型。当前只做设计，不改代码，不改算法服务，不复制算法代码，不改前台 Agent Chat。

---

## 1. 背景与目标

当前系统已经具备：

- User Console / 影像资产库。
- RGB by `asset_id` 前后端闭环。
- Algorithm Task Registry MVP。
- Algorithm Results Registry MVP。
- 前端 mock 账号角色：`user` / `org_admin` / `platform_admin`。

当前前端 mock role 只用于 UI 演示和导航分组，不是安全边界。长期必须迁移到 backend RBAC + `data_scope` 强制执行。

设计目标：

- 明确不同账号能看到什么。
- 明确不同账号能执行什么操作。
- 明确未来后端 API 如何按权限强制过滤数据。
- 明确前端隐藏入口不是安全边界。
- 明确前台 Agent Chat、User Console、Admin Console 的权限边界。

---

## 2. 核心原则

### 2.1 role 和 data_scope 分离

`role` 表示用户能执行哪些操作。

示例：

- 查看。
- 创建。
- 编辑。
- 删除。
- 发起算法任务。
- 查看算法结果。
- 下载结果文件。
- 管理成员。
- 管理平台配置。

`data_scope` 表示这些操作能作用在哪些数据范围内。

示例：

- 全平台。
- 某个组织。
- 授权农场。
- 授权田块。
- 自己创建的数据。

必须避免只用 role 判断权限。例如：

- `org_admin` 不等于可以看全平台数据。
- `user` 不等于只能看自己创建的数据，普通用户也可能被授权多个农场或田块。
- `platform_admin` 不等于可以无审计地修改所有业务数据。

### 2.2 frontend mock role 不是安全边界

当前前端的 `user` / `org_admin` / `platform_admin` 只用于：

- UI 演示。
- 菜单分组。
- User Console / Admin Console 壳层展示。
- 本地联调时模拟不同用户视角。

它不能作为安全边界。

未来必须由 backend：

- 识别真实登录用户。
- 解析用户 role。
- 解析用户 data_scope。
- 在每个 API 查询和写入前做权限判断。
- 在数据库查询条件中强制加入数据范围过滤。

### 2.3 前端隐藏入口不是安全边界

前端可以隐藏按钮、菜单和页面入口，但这只是交互优化。

真正的安全边界必须在 backend：

- 列表接口过滤不可见数据。
- 详情接口校验资源归属。
- 创建接口校验目标 farm/field/season 是否在授权范围内。
- 编辑和删除接口校验角色和数据范围。
- 下载接口校验 task/result/file 访问权限。
- Agent Chat 获取摘要时也必须走同一套权限过滤。

---

## 3. 角色定义

### 3.1 user

普通业务用户，面向被授权的农场、田块和生产数据。

能力边界：

- 只能查看授权范围内的农场、田块、生育季、影像资产、土壤记录、农事记录、算法任务、算法结果和报告。
- 可在授权范围内上传影像资产。
- 可在授权范围内发起算法任务。
- 可查看授权范围内的算法结果。
- 可下载授权范围内的结果文件。
- 不能查看其他组织数据。
- 不能查看未授权农场或田块。
- 不能管理组织成员。
- 不能管理平台配置。

### 3.2 org_admin

组织管理员，面向本组织的数据和成员管理。

能力边界：

- 可管理本组织农场、田块、生育季。
- 可管理本组织成员和成员授权范围。
- 可查看和管理本组织影像资产、土壤记录、栽培记录、算法任务、算法结果和报告。
- 可在本组织范围内发起算法任务。
- 可下载本组织授权范围内结果文件。
- 不能跨组织查看、编辑或删除业务数据。
- 不能管理平台级配置。
- 不能查看其他组织成员和数据。

### 3.3 platform_admin

平台管理员，面向平台治理、服务状态、全局配置和异常任务处理。

能力边界：

- 可查看平台服务状态。
- 可查看算法服务状态。
- 可管理全局配置。
- 可查看跨组织统计。
- 可查看异常任务、失败任务和服务健康信息。
- 可执行平台审计和运维排障。

业务数据边界：

- 是否能直接编辑业务数据必须单独定义。
- 默认不建议无审计地直接编辑组织业务数据。
- 如需修改业务数据，应要求审计记录、操作原因、审批或双人复核。
- 平台管理员跨组织查看明细数据也应记录审计日志。

---

## 4. Data Scope 定义

### 4.1 all_platform

全平台数据范围。

适用：

- `platform_admin` 的平台治理、服务状态、跨组织统计、异常任务监控。

限制：

- 不代表可以无审计修改业务数据。
- 跨组织明细访问应记录审计。

### 4.2 organization

组织范围。

适用：

- `org_admin` 管理本组织农场、田块、成员和业务数据。
- 组织内共享的资产、任务、结果和报告。

过滤字段：

- `org_id`

### 4.3 assigned_farms

授权农场范围。

适用：

- 普通用户可查看和操作被授权农场下的数据。

过滤字段：

- `farm_id in assigned_farm_ids`

### 4.4 assigned_fields

授权田块范围。

适用：

- 普通用户只被授权到具体田块，而不是整个农场。

过滤字段：

- `field_id in assigned_field_ids`

### 4.5 own_created

自己创建的数据范围。

适用：

- 个人草稿。
- 自己上传但尚未发布或审核的数据。
- 用户个人任务。

过滤字段：

- `created_by = current_user_id`

---

## 5. 核心资源

未来 RBAC + data_scope 应覆盖以下资源：

| 资源 | 说明 | 常用过滤字段 |
|------|------|--------------|
| `farm` | 农场/基地 | `org_id`、`farm_id` |
| `field` | 田块 | `org_id`、`farm_id`、`field_id` |
| `growing_season` | 生育季 | `org_id`、`farm_id`、`field_id`、`season_id` |
| `imagery_asset` | 影像资产 | `org_id`、`farm_id`、`field_id`、`season_id`、`asset_id`、`created_by` |
| `soil_record` | 土壤检测记录 | `org_id`、`farm_id`、`field_id`、`season_id`、`created_by` |
| `cultivation_record` | 栽培/农事记录 | `org_id`、`farm_id`、`field_id`、`season_id`、`created_by` |
| `algorithm_task` | 算法任务 | `org_id`、`farm_id`、`field_id`、`season_id`、`asset_id`、`created_by` |
| `algorithm_result` | 算法结果 | `org_id`、`farm_id`、`field_id`、`season_id`、`asset_id`、`task_id` |
| `algorithm_result_file` | 算法结果文件 | `org_id`、`task_id`、`result_id` |
| `report` | 报告 | `org_id`、`farm_id`、`field_id`、`season_id`、`created_by` |
| `user` | 用户 | `org_id`、`user_id` |
| `organization` | 组织 | `org_id` |

---

## 6. 权限矩阵

| 操作 | user | org_admin | platform_admin |
|------|------|-----------|----------------|
| 查看业务数据 | 授权农场/田块/自己创建 | 本组织 | 全平台统计；明细需审计 |
| 创建业务数据 | 授权范围内 | 本组织范围内 | 默认不直接创建业务数据，需单独定义 |
| 编辑业务数据 | 授权范围内且具备编辑权限 | 本组织范围内 | 默认需审计/审批 |
| 删除业务数据 | 默认不允许或仅自己草稿 | 本组织范围内，建议软删除和审计 | 默认需审计/审批 |
| 发起算法任务 | 授权 farm/field/season/asset | 本组织范围内 | 可用于排障或平台测试，需审计 |
| 查看算法结果 | 授权 task/result | 本组织 task/result | 跨组织统计；明细需审计 |
| 下载结果文件 | 授权 task/result/file | 本组织 task/result/file | 需审计 |
| 管理成员 | 不允许 | 本组织成员 | 平台级用户/组织管理 |
| 管理平台配置 | 不允许 | 不允许 | 允许 |

说明：

- “授权范围内”必须由 backend 根据 `data_scope` 展开。
- “本组织范围内”必须由 backend 强制加入 `org_id` 过滤。
- “需审计”表示必须记录操作者、时间、资源、原因、前后状态和来源 IP/设备信息。

---

## 7. 后端强制过滤规则

未来所有后端查询都必须按以下字段进行过滤：

- `org_id`
- `farm_id`
- `field_id`
- `season_id`
- `asset_id`
- `created_by`

### 7.1 列表接口

列表接口必须在查询层注入 data_scope 条件。

示例：

```text
GET /api/imagery/assets
```

普通用户：

```text
org_id = current_org_id
AND (
  farm_id IN assigned_farm_ids
  OR field_id IN assigned_field_ids
  OR created_by = current_user_id
)
```

组织管理员：

```text
org_id = current_org_id
```

平台管理员：

```text
all_platform scope
```

但平台管理员查看明细应写审计日志。

### 7.2 详情接口

详情接口不能只按 ID 查询后直接返回。

必须：

1. 根据 ID 查询资源。
2. 校验资源归属。
3. 校验当前用户 role。
4. 校验当前用户 data_scope。
5. 通过后返回。

适用：

- `GET /api/imagery/assets/{asset_id}`
- `GET /api/algorithms/tasks/{task_id}`
- `GET /api/algorithms/tasks/{task_id}/result`
- `GET /api/soil/records/{soil_record_id}`

### 7.3 创建接口

创建接口必须校验目标资源是否在授权范围内。

示例：

- 上传影像资产时校验 `farm_id`、`field_id`、`season_id`。
- 发起 RGB by `asset_id` 时校验 `asset_id` 是否属于当前账号可访问范围。
- 新建土壤记录时校验目标田块是否授权。

### 7.4 编辑和删除接口

编辑和删除必须同时校验：

- role 是否允许。
- data_scope 是否覆盖该资源。
- 资源是否处于允许编辑/删除状态。
- 是否需要审计。
- 是否使用软删除。

---

## 8. Algorithm Task / Result / File 权限

### 8.1 algorithm_task

算法任务必须绑定上下文：

- `org_id`
- `farm_id`
- `field_id`
- `season_id`
- `asset_id`
- `created_by`

发起任务时必须校验：

- 用户是否有权限访问对应 farm/field/season。
- 如果任务基于 asset，则校验 asset 权限。
- 如果任务基于 soil_record 或 cultivation_record，校验对应记录权限。

### 8.2 algorithm_result

算法结果继承 task 权限。

查询结果时：

1. 查询 `algorithm_task`。
2. 校验当前用户是否可访问该 task。
3. 再返回 `algorithm_result`。

不能绕过 task 直接按 result ID 返回。

### 8.3 algorithm_result_file

下载结果文件时必须校验 task/result 权限。

下载流程：

1. 根据 file ID 查询 `algorithm_result_file`。
2. 根据 `result_id` 查询 `algorithm_result`。
3. 根据 `task_id` 查询 `algorithm_task`。
4. 校验当前用户 data_scope。
5. 校验通过后生成下载响应或短期签名 URL。

禁止：

- 仅凭文件路径下载。
- 前端直接访问对象存储公开路径。
- 绕过 task/result 权限校验下载 result file。

---

## 9. 前台 Agent Chat 权限边界

前台 Agent Chat 只能读取当前账号有权限的数据摘要。

允许：

- 读取当前用户有权限的 Field Season Profile 摘要。
- 读取授权范围内的 soil summary。
- 读取授权范围内的 imagery summary。
- 读取授权范围内的 algorithm task/result 摘要。
- 基于已授权、已确认的数据解释风险和证据。

禁止：

- 绕过权限查询 `algorithm_results`。
- 读取未授权组织、农场、田块或资产。
- 通过用户自然语言指定其他组织资源后直接查询。
- 在没有真实算法结果时编造具体施肥量。
- 用大模型替代算法计算。

Agent Chat 的工具调用也必须走 backend RBAC + data_scope。

---

## 10. User Console 权限边界

User Console 只能展示当前账号有权限的数据。

规则：

- 普通 `user` 只看授权农场/田块/生育季/资产/任务/结果。
- `org_admin` 只看本组织数据。
- 列表、详情、上传、发起算法任务都必须由 backend 校验。
- 前端隐藏未授权菜单只是体验优化，不是安全边界。

示例：

- 影像资产库列表必须按 data_scope 过滤。
- RGB by `asset_id` 发起前，backend 必须校验 asset 权限。
- 任务结果展示前，backend 必须校验 task/result 权限。
- 算法任务中心列表必须按 `org_id` / `farm_id` / `field_id` / `season_id` / `asset_id` / `created_by` 过滤。
- 当前 User Console 算法任务中心使用前端 mock role 做 UI 演示，不代表真实权限已完成。

---

## 11. Admin Console 权限边界

Admin Console 只给 `platform_admin` 使用。

适用能力：

- 平台服务状态。
- 算法服务状态。
- 全局配置。
- 跨组织统计。
- 异常任务监控。
- 审计日志。
- 平台用户和组织治理。

默认限制：

- 平台管理员直接编辑业务数据必须单独定义。
- 跨组织明细查看和下载必须审计。
- 不能因为前端显示 Admin Console 就跳过 backend 权限校验。

---

## 12. API 权限实施建议

未来 backend 可引入统一依赖：

```text
current_user = Depends(get_current_user)
permission = Depends(require_permission(resource, action))
scope = build_data_scope_filter(current_user, resource)
```

每个 service 层查询都应显式接收：

- `current_user`
- `role`
- `data_scope`
- `scope_filter`

建议拆分：

- `auth_service`：认证和当前用户解析。
- `rbac_service`：角色和动作权限判断。
- `data_scope_service`：资源范围过滤条件生成。
- `audit_service`：敏感操作审计。

---

## 13. 当前阶段不做事项

本阶段只写设计文档。

不做：

- 不改代码。
- 不改算法服务。
- 不复制算法代码。
- 不改 Agent Chat。
- 不接 UAV。
- 不接卫星。
- 不新增地图。
- 不做权限中间件。
- 不改数据库结构。
