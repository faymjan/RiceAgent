# 前端交互设计说明 — rice-agent-frontend

> 本文档用于固定智能体工作台和后台管理页面的信息架构边界。

---

## 1. 三层信息架构

rice-agent-frontend 分为三层：

- Agent Frontstage：面向用户与智能体交互，保留对话、必要上下文、算法调用、任务状态、结果摘要、指标解释和报告入口。
- User Console：面向农场经营和数据管理，承接农场、田块、生育季、影像资产、栽培记录、算法任务、分析结果和报告中心。
- Admin Console：面向平台运维和治理，承接用户管理、全局影像资产、算法任务监控、知识库管理、智能体日志、训练数据候选和导出中心。

前台不能堆放后台数据管理组件。影像资产库属于 User Console，不属于 Agent Frontstage。

当前实现先不引入 Vue Router，由 `App.vue` 使用 `currentShell = "agent" | "console"` 切换：

- `agent`：显示前台聊天页。
- `console`：显示独立后台管理页。

前台聊天页左侧栏不能直接展示 User Console / Admin Console 大菜单，只能通过“后台管理”按钮进入后台。

当前用户第一版使用前端 mock：

```ts
currentUser = {
  id: "u_demo_001",
  name: "张三",
  role: "user", // user | org_admin | platform_admin
  consoleType: "user",
  dataScopeLabel: "已授权农场"
}
```

设置面板：

- 从前台左侧栏底部用户名旁的“设置”进入。
- 可切换张三、基地负责人、平台管理员三个模拟账号。
- 可添加前端演示账号，账号只保存到 `rice_agent_mock_accounts_v1`。
- 可模拟退出登录，退出后进入轻量登录页，登录页只能选择已有演示账号。
- 修改密码入口只展示账号安全壳层，真实密码修改需要后端 Auth API；前端不保存密码，也不把密码写入 localStorage。
- 切换账号后，前台用户名、后台顶部用户卡片和后台菜单同步变化。
- 可切换 `light`、`dark`、`system` 主题。
- 偏好写入 `rice_agent_current_user_v1`、`rice_agent_mock_accounts_v1`、`rice_agent_auth_state_v1` 和 `rice_agent_theme_preference_v1`，刷新后恢复。

当前账号系统为前端 mock 壳层，仅用于演示不同角色和后台菜单。未来真实系统必须由后端 Auth、RBAC 和数据范围接口兜底。

---

## 2. Agent Frontstage 页面边界

| 入口 | 职责 | 主要组件 |
|------|------|------|
| 首页 / 智能体工作台 | 展示工作台定位、算法服务状态和欢迎态快捷提问 | `AlgorithmHealthPanel`、`RiceAnswerPanel` |
| 智能体问答 | 基于轻量 FieldContext 隐藏上下文调用 `/api/rule-aware-answer` | `FieldContextCard`、`RiceAnswerPanel`、`RiceInputPanel` |
| 栽培方案智能体 | 使用 FieldContext + 栽培算法参数提交 cultivation 算法任务，并保留 Chat 解释能力 | `FieldContextCard`、`CultivationPlanForm`、`AlgorithmTaskCard` |
| 追肥建议智能体 | 使用 FieldContext + Chat 生成田间信息追肥建议，展示诊断路径和安全边界 | `FieldContextCard`、追肥诊断路径说明、`RiceAnswerPanel`、`RiceInputPanel` |
| 知识库检索 | 直接调用 `/api/search`，展示 evidence，不调用 LLM | `RiceAnswerPanel` |

前台不承担：

- 农场 CRUD
- 田块 CRUD
- 生育季 CRUD
- 影像资产上传登记、列表和详情管理
- RGB GeoTIFF 上传表单
- 栽培记录、施肥记录和报告库管理
- 全量算法任务记录和分析结果管理

---

## 3. User Console 页面边界

User Console 是独立后台管理页的一部分，不出现在聊天页左侧栏。它使用固定左侧导航、顶部欢迎语/搜索/通知/用户头像、白色大圆角卡片、柔和阴影、紫蓝主色和数据卡片/表格混排。

导航规则：

- `user`：只显示农场总览、农场管理、田块管理、生育季管理、影像资产库、栽培记录、算法任务、分析结果、报告中心。
- `org_admin`：显示 User Console，并增加组织成员入口。
- `platform_admin`：不显示普通 User Console，进入 Admin Console。

当前页面：

- 农场总览：已实现前端展示，优先使用 imagery API 获取农场、田块、生育季和影像资产统计；暂无真实接口的数据标注后续接入。
- 影像资产库：已实现上传中心、资产列表和资产详情。
- 算法任务中心：已实现任务列表、状态/算法/来源模块筛选、任务详情和结果元信息查看。

后续占位：

- 农场管理
- 田块管理
- 生育季管理
- 栽培记录
- 分析结果
- 报告中心

影像资产库交互：

- 用户先选择或新建农场、田块、生育季。
- 再填写影像名称、作物、品种、生育期、采集日期、传感器类型和文件类型。
- 上传 RGB GeoTIFF 使用 `multipart/form-data` 的 `image` 字段；可选边界文件使用 `boundary` 字段。
- 选择文件后显示文件名和文件大小；对 500MB 以上文件显示温和提示。
- 上传成功后显示 `asset_id`、`file_hash`、`storage_path`、`is_duplicate`、`duplicate_of_asset_id`，其中技术字段弱化展示或折叠。
- 详情页分为基础信息、农业上下文、文件信息、去重信息和后续分析状态。

---

## 4. Admin Console 页面边界

Admin Console 只在独立后台管理页展示，且仅 `platform_admin` 可见。当前只保留信息架构和占位入口，不新增后端接口：

- 用户管理
- 组织管理
- 全局影像资产
- 算法任务监控
- 知识库管理
- 智能体日志
- 训练数据候选
- 导出中心
- 审计日志

这些页面不应混入前台智能体对话，也不应伪装为已完成能力。

如果普通用户通过内部状态或未来路由尝试访问 admin 页面，前端应跳回可访问的控制台首页并显示无权限提示。前端隐藏菜单只是体验层控制，后续必须由后端 RBAC/API 权限校验兜底。

模拟账号：

- 张三：`user`，数据范围为已授权农场。
- 基地负责人：`org_admin`，数据范围为组织内农场。
- 平台管理员：`platform_admin`，数据范围为全平台数据。

---

## 5. FieldContext 的作用

FieldContext 在前台表示“当前分析上下文”，不是完整田块管理表单。

- 前台默认只显示轻量摘要。
- 完整农场、田块、生育季和影像资产管理进入 User Console。
- 发送给 `/api/rule-aware-answer` 的问题可隐藏拼接 FieldContext；用户气泡仍只显示原始问题。
- 后续如果需要切换分析对象，应通过后台选择或智能体自动定位，不在对话页上方堆管理表单。

---

## 6. 智能体问答和算法任务

智能体问答和算法任务是并列能力，不互相替代：

- Chat 输入框调用 `/api/rule-aware-answer`。
- 栽培算法任务调用 `/api/algorithms/cultivation-plan`。
- 算法任务结果作为辅助诊断卡片展示；用户可继续用 Chat 追问解释。
- 算法失败只影响 `AlgorithmTaskCard`，不影响 Chat 主流程。

---

## 7. AlgorithmTaskCard 的作用

`AlgorithmTaskCard` 用于展示算法任务状态，而不是生成自然语言农学结论。

- 默认展示任务状态、进度、message、warnings、risk_tags 和下载链接。
- `raw` 原始返回默认折叠。
- `blocked_actions` 存在时展示，但不作为页面主体。
- `numeric_result_allowed=false` 时展示“算法辅助诊断，不能直接作为最终施肥处方”。
- 下载链接优先经由 backend 展示，前端不主动请求算法服务域名。

---

## 8. User Console 算法任务中心

算法任务中心用于查看 backend registry 已记录的任务，不进入前台聊天页。

交互：

- 列表调用 `GET /api/algorithms/tasks`。
- 支持按 `status`、`algorithm_id`、`source_module` 筛选。
- 点击任务后调用 `GET /api/algorithms/tasks/{task_id}` 查看详情。
- 任务 `finished` 或已有 `has_result=true` 时显示“查看结果”，调用 `GET /api/algorithms/tasks/{task_id}/result`。
- 结果区域只展示 metadata：`result_summary`、`metrics`、`quality`、`warnings`、`risk_tags`、`result_files` 和 `numeric_result_allowed`。
- 选中或刷新 `finished` 任务后，可读取本地 registry result 并展示结果详情；这里的 `task_id` 始终是本地 `registry_task_id`，不是 `downstream_task_id`。

任务详情状态：

- 未完成任务：展示任务概览、执行状态和“任务尚未完成，暂无结果”，不要求结果接口成功。
- 失败任务：展示 `error_message` 或任务消息，结果区域不作为主流程依赖。
- 已完成且有结果：展示结果状态、结果 ID、摘要、指标或 raw stats、质量、warnings、risk_tags 和文件元信息。
- 已完成但 `result=null`：展示“暂无结构化结果”，不编造摘要、指标或施肥量。
- `result_files=[]`：展示“暂无结果文件”，页面继续正常显示其他结果元信息。
- 结果接口异常：展示友好错误提示，详情页不白屏。

安全边界：

- 不做文件下载。
- 不展示地图或处方图可视化。
- `numeric_result_allowed=false` 时必须提示不能直接作为具体施肥量使用，需要结合田间调查、SPAD、土壤检测、历史施肥记录和当地农技规程复核。
- 文件记录中的 `download_url` 只显示已登记或未登记；下载代理未接入前不跳转下游算法服务 URL。
- 当前 mock role 只控制 UI 展示；真实安全边界必须由 backend RBAC + data_scope 按 `org_id` / `farm_id` / `field_id` / `season_id` / `asset_id` / `created_by` 过滤。
- platform_admin 的跨组织任务查看后续进入 Admin Console，不混入普通 User Console。

---

## 9. RGB/UAV/Satellite 接入原则

- RGB 临时上传：当前前台不展示上传表单；影像上传和资产管理归入 User Console。
- RGB by `asset_id`：第一阶段只在 User Console / 影像资产库 / 资产详情页接入。
- RGB by `asset_id` 入口仅对 `sensor_type=rgb` 的资产展示；非 RGB 资产不显示按钮或显示不可用说明。
- RGB by `asset_id` 参数表单包含 `fertilizer_type`、`nitrogen_percent`、`Ns`、`DAT`、`crop_type`。
- RGB by `asset_id` 调用 `POST /api/algorithms/rgb-fertilizer/by-asset`，返回后复用 `AlgorithmTaskCard` 展示任务状态。
- asset 不存在、raw 文件不存在、sensor_type 非 RGB 时，页面需要给出清晰提示。
- 本阶段不保存分析摘要，不做多期对比。
- UAV 多光谱：当前不接。
- 卫星遥感：当前不接，不新增地图圈地。
- 卫星遥感后续不是上传卫星影像，而是 AOI + 日期范围 + Sentinel-2 自动获取。

---

## 10. 前端不直连算法服务

前端只能调用 rice-agent-backend：

- `/api/rule-aware-answer`
- `/api/search`
- `/api/algorithms/health`
- `/api/algorithms/cultivation-plan`
- `/api/algorithms/rgb-fertilizer`
- `/api/algorithms/rgb-fertilizer/by-asset`
- `/api/algorithms/tasks`
- `/api/algorithms/tasks/{task_id}`
- `/api/algorithms/tasks/{task_id}/result`
- `/api/algorithms/tasks/{algorithm}/{task_id}`
- `/api/algorithms/tasks/{algorithm}/{task_id}/result`
- `/api/imagery/*`

前端不得直连 `18001`、`18256`、`18255`、`24255`，也不得直连 `cultivation.rice.vin`、`rgb.rice.vin`、`uav.rice.vin`、`satellite.rice.vin`。
