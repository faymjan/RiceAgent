# 追肥管理建议真实接入设计

> 本文档用于约束追肥管理建议中 RGB、UAV 多光谱、卫星遥感三条算法路径的真实接入方式，并记录阶段状态。

---

## 1. 总体原则

追肥管理建议不是“直接生成最终施肥处方”，而是把田块上下文、智能体问答、算法诊断、规则约束和风险提示组织成一个可追踪的决策支持流程。

- `FieldContext` 提供当前田块上下文，包括地区、品种、栽培方式、生育期、播期、目标产量、苗情、叶色、茎蘖数、病虫害等信息。
- 智能体问答负责解释、引导和风险提示，帮助用户选择合适路径、补充缺失信息、理解算法结果。
- RGB、UAV 多光谱和卫星遥感算法提供辅助诊断和处方文件，例如处方图、ZIP、报告、NDVI/NDRE 诊断或 Sentinel-2 处理结果。
- 规则和风险边界限制大模型直接给出具体施肥量，避免脱离田间调查、土壤检测、地方规程和算法任务结果生成处方。
- 前端只通过 `rice-agent-backend` 调用算法服务。
- 前端不直连算法服务端口或公网域名，不访问 `18001`、`18256`、`18255`、`24255`，也不直连 `cultivation.rice.vin`、`rgb.rice.vin`、`uav.rice.vin`、`satellite.rice.vin`。

---

## 2. 当前四类路径

### 2.1 田间信息追肥建议

当前可用。

- 实现方式：Chat + `FieldContext` + `/api/rule-aware-answer`。
- 作用：基于用户描述、当前田块上下文、知识库证据和规则边界给出追肥管理解释与引导。
- 边界：不能替代算法计算，不能凭空生成最终施肥处方或具体 kg/亩 用量。

### 2.2 RGB 无人机影像处方

后续接入。

- 输入：RGB GeoTIFF。
- 可选输入：田块边界 shapefile zip。
- 输出：处方图、ZIP、报告或算法摘要。
- 作用：基于 RGB 影像进行长势诊断和变量施肥处方文件生成。

### 2.3 UAV 多光谱影像处方

后续接入。

- 输入：多光谱 TIFF，或 R/G/RE/NIR 分波段文件。
- 输出：NDVI/NDRE 诊断、处方图、ZIP、报告或算法摘要。
- 作用：基于多光谱植被指数和作物氮素诊断生成辅助处方文件。

### 2.4 卫星遥感处方

后续接入。

- 输入方式不是上传卫星影像。
- 输入：地图圈选地块生成 AOI GeoJSON，或上传 AOI GeoJSON，加日期范围和质量参数。
- 算法行为：自动获取 Sentinel-2 影像并生成诊断和处方文件。
- 输出：候选影像、质量追踪、定量/定性模式、报告或处方下载。

---

## 3. RGB 接入设计

当前状态：RGB 临时上传和 RGB by `asset_id` 已接入。前端通过 `rice-agent-backend` 上传或选择已登记 RGB GeoTIFF，backend 再以 `multipart/form-data` 转发到 `rgb_fertilizer` 下游服务；前端不直连 RGB 算法公网域名或端口。真实 RGB by `asset_id` 链路已验证可跑到 `finished`，并能写入 `algorithm_tasks`、`algorithm_results` 和 `algorithm_result_files`。

### 3.1 前端交互

用户选择“RGB 无人机影像处方”后，页面应呈现一个明确的任务式流程，而不是无效按钮或独立闲置表单。

流程：

1. 上传 RGB GeoTIFF。
2. 可选上传田块边界 shapefile zip。
3. 填写肥料类型、`Ns`、`DAT`、`crop_type`。
4. 提交任务。
5. 使用 `AlgorithmTaskCard` 展示任务状态、进度、下载链接、风险提示和必要的算法摘要。

交互约束：

- 不重复填写 `FieldContext` 中已有的地区、品种、播期、目标产量等上下文信息。
- 上传区只服务于 RGB 路径，不和 UAV、卫星路径混在同一个表单里。
- 下载链接由 backend 返回或代理，前端不拼接算法服务域名。
- 原始返回 `raw` 默认折叠。

### 3.2 后端接口

建议由 `rice-agent-backend` 提供统一网关接口：

- `POST /api/algorithms/rgb-fertilizer`
- `POST /api/algorithms/rgb-fertilizer/by-asset`
- `GET /api/algorithms/tasks/{task_id}`
- `GET /api/algorithms/tasks`
- `GET /api/algorithms/tasks/rgb/{task_id}`
- `GET /api/algorithms/tasks/rgb/{task_id}/result`
- `GET /api/algorithms/download/rgb/{task_path}`

接口职责：

- 接收前端上传文件和参数。
- 调用远程 RGB 算法服务。
- 维护任务状态、进度、message、warnings、risk_tags、blocked_actions。
- 标准化结果下载链接和算法摘要。
- 结果下载链接返回 backend 相对路径，避免前端直连下游算法服务。
- 在算法失败时返回可展示错误，不影响 Chat 主流程。

### 3.3 RGB by asset_id 第一阶段

当前新增后端接口：

```text
POST /api/algorithms/rgb-fertilizer/by-asset
```

用途：

- 根据 Imagery Asset Registry 中的 `asset_id` 定位已登记 RGB GeoTIFF。
- 校验 asset 存在、`sensor_type` 为 RGB、raw 文件存在。
- 读取 `asset.storage_path`，复用现有 RGB multipart gateway 转发到 RGB 算法服务。
- 返回统一 `AlgorithmResponse`。
- 写入平台级 `algorithm_tasks`，记录 `algorithm_id`、`downstream_task_id`、来源入口、状态、进度和上下文。
- 任务完成后，平台结果查询接口可读取真实 `result_metadata.json`，或从下游 progress 返回的真实 `raw_progress_json.data.result.stats` / `download_*` 中沉淀结构化结果，写入 `algorithm_results` / `algorithm_result_files`。

请求示例：

```json
{
  "asset_id": "img_rgb_20260524_xxxxxxxx",
  "fertilizer_type": "urea",
  "nitrogen_percent": 46,
  "Ns": 120,
  "DAT": 45,
  "crop_type": "rice",
  "boundary_asset_id": null
}
```

本阶段边界：

- 不做前端页面。
- 不做多期对比。
- 不做下载代理。
- 不接 UAV。
- 不接卫星。
- 不新增地图。
- 不改 `/api/rule-aware-answer`。
- 不改变前台/后台边界。

### 3.4 RGB gateway 调试要求

当同一张 RGB GeoTIFF 在 `rgb_fertilizer` 算法端直接调用成功，但经 `rice-agent-backend` gateway 失败时，优先排查 gateway multipart 转发是否与 direct 调用等价，不应先归因于影像质量。

必须使用同一张算法端可跑通影像做 direct vs gateway 对照：

- direct：`POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription`
- gateway：`POST /api/algorithms/rgb-fertilizer`

两次调用应保持：

- 文件字段名为 `image`。
- 上传文件名保持原文件名。
- 上传 `content_type` 保持浏览器或脚本传入值，缺省时才使用 `application/octet-stream`。
- 文件 bytes 完整转发，不转 JSON、不转 base64。
- 可选边界字段为 `boundary`，未选择时不得传空 boundary 字段。
- `fertilizer_type`、`Ns`、`DAT` 与 direct 调用一致。
- 网页成功请求默认字段必须补齐：`levels=3`、`x_mode=r-b`、`pnc_scale=10.0`、`veg_index_mode=exg`、`crop_variety=general`、`level_ranges=`。
- `Ns` / `DAT` / `levels` 的整数值必须按 `100` / `30` / `3` 发送，不能序列化为 `100.0` / `30.0` / `3.0`。该格式差异已验证会导致下游 `422 / CALCULATION_FAILED`。
- `fertilizer_type=urea` 等非 custom 肥料不得转发 `nitrogen_percent`。
- `crop_type` 是平台上下文字段，不转发给 RGB 下游。
- `.tif` / `.tiff` 使用 `image/tiff`。
- 大文件使用流式 multipart 转发，避免一次性读入内存。

backend gateway 在下游返回 `CALCULATION_FAILED` 等错误时，`raw` 中应保留：

- 下游原始响应。
- `downstream_request` 摘要，包括文件字段名、文件名、content_type、size_bytes 和参数列表。

不得记录或输出文件内容。

真实回归结论：

- 同一真实 RGB GeoTIFF 在网页直接上传可生成处方图。
- direct curl 使用 `Ns=100&DAT=30` 成功；使用 `Ns=100.0&DAT=30.0` 失败。
- backend 修复上述 multipart 契约后，by `asset_id` 已拿到 `downstream_task_id` 并最终 `finished`。
- `numeric_result_allowed=false` 是遥感处方保守安全策略，不代表算法任务失败。

调试脚本：

```bash
python scripts/smoke_rgb_gateway.py --image "E:\path\to\test_rgb.tif"
python scripts/smoke_rgb_gateway.py --image "E:\path\to\test_rgb.tif" --boundary "E:\path\to\boundary.zip"
```

### 3.5 安全边界

- 不在前端解析具体 kg/亩。
- 前端仅展示下载结果、算法摘要、风险提示和任务状态。
- `numeric_result_allowed=false` 时，不得把数值展示为最终处方。
- RGB 结果只能作为辅助诊断，仍需结合田间调查、叶色/SPAD、土壤检测、历史施肥和当地规程。
- RGB 任务没有真实 metadata 时，后端不得生成或推断具体施肥量。

### 3.6 User Console 算法任务中心

RGB by `asset_id`、RGB 临时上传和 cultivation 任务都会写入 backend Algorithm Task Registry。User Console / 算法任务中心通过 `GET /api/algorithms/tasks` 展示任务列表，并通过 `GET /api/algorithms/tasks/{task_id}` 与 `GET /api/algorithms/tasks/{task_id}/result` 查看详情和结果元信息。

边界：

- 任务中心只调用 rice-agent-backend。
- 不下载结果文件。
- 不展示地图或处方图可视化。
- `numeric_result_allowed=false` 时只显示风险提示，不把遥感结果解释为直接施肥量。

---

## 4. UAV 多光谱接入设计

### 4.1 前端交互

用户选择“UAV 多光谱影像处方”后，支持两种输入方式：

1. 上传多波段 GeoTIFF。
2. 上传 R/G/RE/NIR 四个分波段文件。

流程：

1. 选择输入方式。
2. 上传对应文件。
3. 填写 `fertilizer_type`、`Ns`、`DAT`、`crop_type`、`region_code`。
4. 提交任务。
5. 使用 `AlgorithmTaskCard` 展示状态、进度、风险提示、下载链接和结果摘要。

交互约束：

- 多波段 GeoTIFF 和分波段文件是互斥输入方式。
- 分波段文件必须明确标注 R、G、RE、NIR，避免用户上传后无法判断波段语义。
- 不把 NDVI/NDRE 图层直接写成最终施肥量。
- raw 结果默认折叠，优先展示任务状态、质量提示和下载入口。

### 4.2 后端接口

建议由 `rice-agent-backend` 提供统一网关接口：

- `POST /api/algorithms/uav-multispectral-fertilizer`
- `GET /api/algorithms/tasks/uav/{task_id}`
- `GET /api/algorithms/tasks/uav/{task_id}/result`

接口职责：

- 接收多波段 GeoTIFF 或 R/G/RE/NIR 分波段文件。
- 校验输入方式和必要参数。
- 调用远程 UAV 多光谱算法服务。
- 标准化 NDVI/NDRE 诊断、处方文件、报告下载、warnings 和 risk_tags。

### 4.3 安全边界

- NDVI/NDRE 不能单独作为最终施肥依据。
- 必须提示用户结合田间调查、SPAD、土壤检测、历史施肥记录和当地规程校验。
- `numeric_result_allowed=false` 时，不得把任何数值解释为最终处方。
- 多光谱影像质量、波段缺失或区域不匹配时，应提示结果低可信或不可用。

---

## 5. 卫星遥感接入设计

### 5.1 核心原则

卫星算法不是上传影像。

卫星路径的输入应是 AOI、日期范围和质量约束，由算法自动获取 Sentinel-2 影像，再完成影像筛选、质量追踪、诊断和处方文件生成。

### 5.2 前端交互

完整目标流程：

1. 地图圈选地块，生成 AOI GeoJSON；或上传 AOI GeoJSON。
2. 选择 `date_start` / `date_end`。
3. 设置 `max_cloud_cover`。
4. 设置 `target_fertilization_date`。
5. 设置 `max_scene_age_days`。
6. 填写 `fertilizer_type`、`Ns`、`DAT`、`crop_type`、`region_code`、`push_mode`。
7. 提交任务。
8. 展示候选影像、质量追踪、定量/定性模式、报告下载和处方下载。

第一阶段可先支持：

- AOI GeoJSON 上传。
- 日期范围参数。

第二阶段再做：

- 地图圈地块。
- 行政区划定位。
- 候选 Sentinel-2 影像预览。

交互约束：

- 页面文案不得出现“上传卫星影像”。
- 当前不新增地图时，只能提供 AOI GeoJSON 上传设计，不实现地图圈选。
- 候选影像、云量、影像日期和质量追踪应作为结果可解释性的一部分展示。
- 定量/定性模式必须清晰标识，低质量影像不得伪装成可用定量处方。

### 5.3 后端接口

建议由 `rice-agent-backend` 提供统一网关接口：

- `POST /api/algorithms/satellite-fertilizer`
- `GET /api/algorithms/tasks/satellite/{task_id}`
- `GET /api/algorithms/tasks/satellite/{task_id}/result`

接口职责：

- 接收 AOI GeoJSON、日期范围、云量约束、目标追肥日期、影像时效参数和农学参数。
- 调用远程卫星遥感算法服务。
- 标准化候选影像、质量追踪、定量/定性模式、报告下载和处方下载。
- 对低质量影像返回清晰 warnings、risk_tags 或 blocked_actions。

### 5.4 安全边界

- 不允许把卫星结果直接解释为最终施肥量。
- 必须显示云量、影像日期、质量追踪、定量/定性模式。
- 低质量影像只能给定性建议或提示不可用。
- 当无可用 Sentinel-2 影像时，应提示用户调整日期范围、云量阈值或补充地面观测，而不是生成替代处方。

---

## 6. 智能体如何参与

智能体不是旁边的聊天框，而应参与追肥算法路径的调度、解释和安全控制。

智能体职责：

- 识别用户意图。
- 推荐合适路径。
- 检查 `FieldContext` 缺失项。
- 解释算法结果。
- 根据规则提示风险。
- 引导用户补充文件、AOI、日期或田间观测。
- 不替代算法计算。

示例：

- 用户说“我有 RGB 图想追肥”：智能体应推荐 RGB 路径，提示上传 RGB GeoTIFF，并说明可选上传田块边界 shapefile zip。
- 用户说“没有无人机图，能不能用卫星”：智能体应推荐卫星路径，提示圈地块或上传 AOI GeoJSON，并补充日期范围和云量约束。
- 用户说“这张 NDVI 能不能直接算施肥量”：智能体应提示 NDVI/NDRE 不能单独作为最终施肥依据，需要结合田间调查、SPAD、土壤检测和当地规程。
- 用户上传算法结果后追问“这个结果能直接用吗”：智能体应解释 `numeric_result_allowed`、warnings、risk_tags、影像质量和规则边界，而不是把 raw 改写成最终处方。

---

## 7. 分阶段开发计划

### 阶段 1：RGB 上传接入

原因：输入相对简单，单文件 GeoTIFF 为主。

目标：

- 跑通上传、任务创建、进度轮询和结果下载。
- 使用 `AlgorithmTaskCard` 展示状态、风险提示和下载链接。
- 不解析具体 kg/亩，不展示最终处方。

状态：已完成第一阶段前后端接入；UAV 多光谱和卫星遥感仍未接入。

### 阶段 2：UAV 多光谱接入

原因：多文件/多波段输入更复杂，需要处理输入方式互斥、波段语义和质量提示。

目标：

- 支持多波段 TIFF。
- 支持 R/G/RE/NIR 分波段上传。
- 展示 NDVI/NDRE 诊断和处方文件下载。
- 明确提示多光谱结果需要田间调查、SPAD、土壤检测和当地规程校验。

### 阶段 3：卫星 AOI GeoJSON 接入

原因：不涉及地图 SDK，先用上传 GeoJSON 跑通任务。

目标：

- 支持 AOI GeoJSON + 日期范围 + 云量约束。
- 由算法自动获取 Sentinel-2 影像。
- 展示候选影像、质量追踪、定量/定性模式、报告和处方下载。

### 阶段 4：卫星地图圈地

原因：交互复杂，涉及地图 SDK、GeoJSON 生成、AOI 校验和影像预览。

目标：

- 地图画多边形。
- AOI 校验。
- 日期选择。
- 候选 Sentinel-2 影像展示。
- 行政区划定位和地块定位能力可在此阶段评估接入。

---

## 8. 需要避免的设计错误

- 不要把卫星算法做成上传卫星影像。
- 不要把 RGB/UAV/卫星做成三个无效按钮。
- 不要让前端直连算法服务。
- 不要让大模型编造算法结果。
- 不要把算法结果叫最终处方。
- 不要在没有 finished 结果时展示处方。
- 不要重复填写 `FieldContext`。
- 不要把 raw 默认展开。
- 不要让算法错误影响 Chat 主流程。

---

## 9. 与现有文档联动

本文档与以下文档共同约束追肥管理建议后续开发：

- `docs/frontend_interaction_design.md`：负责说明智能体工作台的交互边界、组件职责和算法任务展示原则。
- `docs/frontend_pages.md`：负责说明追肥管理建议页面当前结构、四类路径和后续接入顺序。

后续进入开发阶段时，应先对齐本文档，再修改前后端接口和页面交互。

---

## 10. 验证

本轮只改 docs，不改后端业务代码、不改前端业务代码、不改四个算法项目。

因此不需要运行 `pytest` 或 `npm run build`。后续进入功能接入阶段时，再按实际改动范围补充后端接口测试、前端构建和必要的浏览器交互验证。
