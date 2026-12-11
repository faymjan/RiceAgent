# 前端页面说明 — rice-agent-frontend

> 本文档记录当前页面信息架构和职责边界，不是论文正文。

---

## 总原则

- 前端分为三层：前台智能体 Agent Frontstage、用户后台 User Console、管理员后台 Admin Console。
- 当前不引入 Vue Router，先由 `App.vue` 使用 `currentShell = "agent" | "console"` 做内部壳切换。
- 前台聊天页左侧栏只展示新建对话、历史对话、轻量智能体能力入口和“后台管理”按钮，不直接展示 User Console / Admin Console 菜单。
- 点击“后台管理”后进入独立后台管理页，后台页再展示 User Console 和 Admin Console 导航。
- 后台导航按当前用户角色动态展示；普通用户不显示 Admin Console 菜单。
- 前台用户名旁提供设置入口，设置面板支持模拟账号切换、添加演示账号、模拟退出登录、账号安全入口和主题偏好。
- 前台只承接对话、智能体调用、必要上下文摘要、任务状态、分析结果摘要、指标解释和报告入口。
- 农场、田块、生育季、影像资产、栽培记录、施肥记录、算法任务记录、分析结果管理和报告中心属于后台数据管理。
- 前端只调用 rice-agent-backend，不直连 Milvus、LLM 或四个算法服务。
- RGB by `asset_id` 已在 User Console / 影像资产库接入；当前不接 UAV/卫星，不新增地图，不改 `/api/rule-aware-answer`。

---

## A. 前台智能体 Agent Frontstage

前台不是数据管理后台，不放农场/田块/生育季/影像资产 CRUD 表单。FieldContext 只做轻量当前上下文摘要，完整管理后续进入用户后台。

### 1. 首页 / 智能体工作台

职责：

- 展示智能体工作台定位。
- 展示算法服务健康状态。
- 提供欢迎态快捷问题。

主要组件：

- `AlgorithmHealthPanel`
- `RiceAnswerPanel`

### 2. 智能体问答

职责：

- 围绕当前田块上下文进行规则感知问答。
- 展示回答、证据、规则命中和安全提示。

主要组件：

- `FieldContextCard`：轻量摘要，不承担完整田块管理。
- `RiceAnswerPanel`
- `RiceInputPanel`

接口：

- `POST /api/rule-aware-answer`

### 3. 栽培方案智能体

职责：

- 使用当前 FieldContext 和栽培算法参数提交 cultivation 算法任务。
- 保留 Chat，用于解释报告和追问管理措施。

主要组件：

- `FieldContextCard`
- `CultivationPlanForm`
- `AlgorithmTaskCard`
- `RiceAnswerPanel`
- `RiceInputPanel`

接口：

- `POST /api/algorithms/cultivation-plan`
- `GET /api/algorithms/tasks/cultivation/{task_id}`
- `GET /api/algorithms/tasks/cultivation/{task_id}/result`
- Chat 仍调用 `POST /api/rule-aware-answer`

### 4. 追肥建议智能体

职责：

- 当前保留田间信息追肥问答、诊断路径说明和安全解释。
- 前台不再展示影像上传、影像资产列表或影像详情。
- UAV 多光谱和卫星 AOI 仍只展示后续接入说明。

主要组件：

- `FieldContextCard`
- 追肥诊断路径说明
- `RiceAnswerPanel`
- `RiceInputPanel`

安全边界：

- RGB、UAV 多光谱、卫星遥感结果均属于算法辅助诊断。
- 不能脱离田间调查、SPAD/叶色卡、土壤检测、历史施肥记录和当地农技规程直接作为最终施肥处方。
- 影像上传和影像资产管理进入后台管理页；前台后续只读取必要结果摘要和指标解释。
- 不写“上传卫星影像”。

### 5. 知识库检索

职责：

- 直接检索 Milvus 知识库，展示相关证据片段。
- 不调用 LLM，不调用算法接口。

主要组件：

- `RiceAnswerPanel`
- `RiceInputPanel`

接口：

- `POST /api/search`

---

## B. 用户后台 User Console

用户后台承接农场管理、田块管理、生育季管理、影像资产库、栽培记录、算法任务、分析结果和报告中心。它只在独立后台管理页中展示，不混入聊天页左侧栏。视觉采用轻量 SaaS dashboard 风格：浅灰蓝背景、白色大圆角卡片、柔和阴影、紫蓝主色和后台顶部操作栏。

导航权限：

- `role=user`：只显示 User Console。
- `role=org_admin`：显示 User Console，并增加组织成员等组织管理入口。
- `role=platform_admin`：只显示 Admin Console。

当前角色由前端 mock `currentUser` 提供；这只是 UI 层控制，未来必须由后端 RBAC 和 API 权限校验兜底。

账号和设置偏好：

- 当前账号保存到 `rice_agent_current_user_v1`。
- 自定义演示账号保存到 `rice_agent_mock_accounts_v1`。
- 登录状态保存到 `rice_agent_auth_state_v1`。
- 主题偏好保存到 `rice_agent_theme_preference_v1`。
- 主题支持 `light`、`dark`、`system`，通过 `html[data-theme]` 生效。
- 当前账号系统仅为前端 mock 壳层。添加账号只添加演示账号，不接真实注册；修改密码只是账号安全入口，不保存真实密码；未来必须接入后端 Auth API、RBAC 和数据范围控制。

### 1. 农场总览

职责：

- 作为用户后台入口，汇总农场、田块、生育季、影像资产和分析状态。
- 第一版优先使用 imagery registry API 获取农场、田块、生育季和影像资产数量。
- 暂无真实接口的数据明确标注“后续接入”。

主要组件：

- `UserConsoleOverview`

### 2. 影像资产库

归属：

- 属于用户后台 / 农场管理，不属于前台智能体入口。

职责：

- 创建或选择农场、田块、生育季。
- 上传登记 RGB GeoTIFF 和可选 boundary zip。
- 浏览影像资产列表和影像详情。
- 在 RGB 资产详情页发起 RGB by `asset_id` 追肥分析。
- 解决大文件重复上传、超时和多期影像管理问题。

主要组件：

- `ImageryUploadCenter`
- `ImageryAssetList`
- `ImageryAssetDetail`

接口：

- `POST /api/imagery/farms`
- `GET /api/imagery/farms`
- `POST /api/imagery/fields`
- `GET /api/imagery/fields`
- `POST /api/imagery/seasons`
- `GET /api/imagery/seasons`
- `POST /api/imagery/assets/upload`
- `GET /api/imagery/assets`
- `GET /api/imagery/assets/{asset_id}`
- `POST /api/algorithms/rgb-fertilizer/by-asset`
- `GET /api/algorithms/tasks/rgb/{task_id}`
- `GET /api/algorithms/tasks/rgb/{task_id}/result`

边界：

- 上传使用 `multipart/form-data`，字段名为 `image` 和可选 `boundary`。
- 技术字段如 `asset_id`、`file_hash`、`storage_path` 不抢占主视觉，长路径默认折叠。
- RGB by `asset_id` 入口只在 User Console / 影像资产库 / 资产详情页展示。
- 仅 `sensor_type=rgb` 的资产显示“发起 RGB 分析”入口；非 RGB 资产显示不可用说明或不显示入口。
- 本阶段不保存分析摘要，不做多期对比，不接 UAV/卫星，不新增地图。
- 前台 Agent Chat 不出现资产管理或分析按钮。

### 3. 算法任务中心

归属：

- 属于 User Console 后台能力，不属于前台 Agent Chat。

职责：

- 展示 backend Algorithm Task Registry 中记录的任务列表。
- 支持按状态、算法类型和来源模块筛选。
- 点击任务查看本地 `registry_task_id` 的任务详情。
- 任务 `finished` 或已有缓存结果时，可查看 Algorithm Results Registry 元信息。

主要组件：

- `AlgorithmTaskCenter`
- `AlgorithmTaskDetail`

接口：

- `GET /api/algorithms/tasks`
- `GET /api/algorithms/tasks/{task_id}`
- `GET /api/algorithms/tasks/{task_id}/result`

展示内容：

- 任务状态：`queued` / `running` / `finished` / `error`
- 算法类型：`cultivation-plan` / `rgb-fertilizer`
- 来源模块：`imagery_asset_console`、`agent_system`、`rice_management_system`、`admin_console` 或 gateway 入口
- 上下文：`farm_id`、`field_id`、`season_id`、`asset_id`
- 时间：`created_at`、`finished_at`
- 结果元信息：`result_summary`、`metrics`、`quality`、`warnings`、`risk_tags`、`result_files`、`numeric_result_allowed`
- 任务详情页现在按卡片展示任务概览、结果状态、结果摘要、指标或 raw stats、质量与风险、结果文件元信息和 `numeric_result_allowed` 安全提示。
- `finished` 且存在 `algorithm_results` / `algorithm_result_files` 时，页面展示已沉淀结果；`result=null` 时只提示暂无结构化结果，不编造摘要或指标。
- 结果文件列表只展示 `file_type`、`filename`、`size`、`checksum`、`download_url` 是否已登记等元信息；下载代理未接入前不提供直接下载按钮。

边界：

- 不做文件下载。
- 不展示地图。
- 不做处方图可视化。
- 不直连四个算法服务域名或端口。
- `numeric_result_allowed=false` 时必须提示不能直接作为具体施肥量使用，需结合田间调查、SPAD、土壤检测、历史施肥记录和当地农技规程复核。
- 当前前端 mock role 仅用于 UI 展示；真实过滤必须由后端 RBAC + data_scope 执行。

### 4. 后续用户后台页面

以下页面已在导航中分组展示，当前为轻量占位卡片，不新增后端接口：

- 农场管理
- 田块管理
- 生育季管理
- 栽培记录
- 分析结果
- 报告中心

---

## C. 管理员后台 Admin Console

管理员后台承接跨组织和平台级治理能力，只在独立后台管理页展示，且仅 `platform_admin` 可见。当前全部为轻量占位卡片，不新增后端接口：

- 用户管理
- 组织管理
- 全局影像资产
- 算法任务监控
- 知识库管理
- 智能体日志
- 训练数据候选
- 导出中心
- 审计日志

---

## 公共组件职责

| 组件 | 职责 |
|------|------|
| `RiceSidebar` | 前台聊天页侧栏：新建对话、搜索、历史对话、后台管理按钮、用户名和设置入口 |
| `UserSettingsPanel` | 前台设置抽屉：当前账号、模拟账号切换、添加演示账号、模拟退出、账号安全入口、主题偏好和权限说明 |
| `ConsoleDashboard` | 独立后台管理页，展示 User Console / Admin Console 导航和后台内容 |
| `FieldContextCard` | 前台轻量当前田块上下文摘要 |
| `RiceInputPanel` | 前台纯 Chat 输入 |
| `RiceAnswerPanel` | 前台欢迎态、消息流、证据、规则、回答操作 |
| `CultivationPlanForm` | 前台栽培算法参数和任务提交 |
| `AlgorithmTaskCard` | 前台算法任务状态、进度、风险提示、下载链接和 raw 折叠 |
| `AlgorithmHealthPanel` | 前台首页算法服务在线状态和刷新 |
| `UserConsoleOverview` | 用户后台农场总览 |
| `ConsolePlaceholder` | 用户后台和管理员后台的后续接入占位页 |
| `ImageryUploadCenter` | 用户后台影像上传登记 |
| `ImageryAssetList` | 用户后台影像资产列表 |
| `ImageryAssetDetail` | 用户后台影像资产详情 |
| `AlgorithmTaskCenter` | 用户后台算法任务列表、筛选和任务详情入口 |
| `AlgorithmTaskDetail` | 用户后台算法任务详情和结果元信息展示 |

---

## API 调用边界

所有 API 调用集中在 `src/api/`：

- `src/api/client.ts`
- `src/api/ruleAware.ts`
- `src/api/search.ts`
- `src/api/algorithms.ts`
- `src/api/imagery.ts`

Base URL 从 `VITE_API_BASE_URL` 读取。前端不得直连算法服务本机端口或公网调试域名。
