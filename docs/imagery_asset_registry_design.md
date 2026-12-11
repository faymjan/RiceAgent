# Imagery Asset Registry / 影像资产库设计

> 本文档用于设计 rice_agent_system 后续的影像资产库。当前仅做设计，不改后端接口、不改前端页面、不接 UAV/卫星、不影响现有 `/api/rule-aware-answer`、`/api/search`、`/api/algorithms/cultivation-plan`、`/api/algorithms/rgb-fertilizer`。

---

## 1. 背景与设计目标

当前系统已经具备：

- `FieldContext` 当前田块上下文。
- 算法 gateway。
- 栽培方案真实闭环。
- RGB GeoTIFF 上传入口。

但在本地开发链路中，927MB RGB GeoTIFF 需要经过：

`frontend -> local rice-agent-backend -> remote https://rgb.rice.vin`

这会产生二次公网 HTTPS 上传，容易出现 write timeout。这个问题说明长期不能依赖“每次对话临时上传大影像”的模式，而应升级为“影像提前上传登记，后续通过 `asset_id` 复用和调用算法”。

影像资产库的目标：

- 减少大文件重复上传，避免每次对话都重新传输 GeoTIFF。
- 降低本地开发环境通过公网二次转发造成的 timeout 风险。
- 支持同一田块多期影像管理。
- 支持 RGB 算法结果沉淀、复用和对比。
- 为后续 UAV 多光谱、卫星 AOI、地图圈地和时序可视化预留统一资产层。
- 让智能体可以通过农场、田块、日期、作物、生育期或 `asset_id` 定位影像。
- 让算法结果成为可追溯资产，而不是一次性 raw 输出。
- 支持智能体解释算法结果，但不让大模型直接读取原始影像或替代算法计算。

---

## 2. 系统层级

影像资产库应建立清晰层级：

`用户/组织 -> 农场 -> 田块 -> 生育季 -> 影像资产 -> 算法任务 -> 分析结果`

含义：

- 用户/组织：数据权限和业务归属边界。
- 农场：生产基地或经营单元。
- 田块：实际管理、调查、施肥和影像采集的空间单元。
- 生育季：同一田块在一个种植周期内的作物管理窗口。
- 影像资产：一次采集、上传或登记的 RGB/UAV/卫星相关影像或 AOI 数据。
- 算法任务：基于某个影像资产和参数发起的一次算法运行。
- 分析结果：算法任务产出的处方文件、报告、摘要、风险提示和质量追踪。

---

## 3. 存储原则

数据库只保存元信息，不保存 GeoTIFF 大文件本体。

大文件可存放在：

- 本地磁盘：适合 v0.3 MVP 和单机部署。
- 对象存储：适合生产环境和跨服务访问。
- MinIO：适合私有化部署、S3 兼容接口和内网对象存储。

数据库记录：

- 文件路径或对象存储 key。
- 文件 hash。
- 文件大小。
- 空间范围。
- 坐标系。
- 分辨率。
- 波段信息。
- 质量状态。
- 算法分析状态。

数据库不记录：

- GeoTIFF 二进制内容。
- ZIP 文件二进制内容。
- 算法输出大文件二进制内容。

---

## 4. 核心数据模型

### 4.1 Farm

农场或生产基地。

| 字段 | 类型 | 说明 |
|------|------|------|
| `farm_id` | string | 农场唯一 ID |
| `org_id` | string | 所属组织 ID |
| `farm_name` | string | 农场名称，如“南京基地” |
| `region_code` | string | 行政区划编码 |
| `region_name` | string | 行政区划名称 |
| `owner_user_id` | string | 负责人用户 ID |
| `bbox` | object | 农场空间范围，可选 |
| `crs` | string | 坐标系，可选 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

### 4.2 Field

田块。

| 字段 | 类型 | 说明 |
|------|------|------|
| `field_id` | string | 田块唯一 ID |
| `farm_id` | string | 所属农场 |
| `field_name` | string | 田块名称，如“1 号田” |
| `field_code` | string | 田块业务编码 |
| `area_mu` | number | 面积，亩 |
| `boundary_path` | string | 田块边界文件路径或对象 key |
| `bbox` | object | 田块范围 |
| `crs` | string | 坐标系 |
| `soil_type` | string | 土壤类型，可选 |
| `irrigation_type` | string | 灌排条件，可选 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

### 4.3 GrowingSeason

生育季或种植季。

| 字段 | 类型 | 说明 |
|------|------|------|
| `season_id` | string | 生育季唯一 ID |
| `farm_id` | string | 所属农场 |
| `field_id` | string | 所属田块 |
| `season_name` | string | 生育季名称，如“2023 单季稻” |
| `year` | int | 年份 |
| `crop` | string | 作物，默认 rice |
| `variety_name` | string | 品种名称 |
| `sowing_date` | date | 播期 |
| `transplanting_date` | date | 移栽日期 |
| `harvest_date` | date | 收获日期，可选 |
| `target_yield_kg_per_mu` | number | 目标产量 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

### 4.4 ImageryAsset

影像资产。RGB GeoTIFF、UAV 多光谱影像、卫星 AOI 派生影像都应统一登记为资产。

| 字段 | 类型 | 说明 |
|------|------|------|
| `asset_id` | string | 影像资产唯一 ID |
| `farm_id` | string | 所属农场 |
| `field_id` | string | 所属田块 |
| `season_id` | string | 所属生育季 |
| `asset_name` | string | 资产名称，如“2023-08-02 RGB 无人机影像” |
| `crop` | string | 作物 |
| `variety_name` | string | 品种名称 |
| `growth_stage` | string | 生育期 |
| `capture_date` | date | 采集日期 |
| `sensor_type` | string | `rgb_uav` / `uav_multispectral` / `satellite_sentinel2` / `other` |
| `file_type` | string | `geotiff` / `shapefile_zip` / `geojson` / `derived_zip` |
| `file_size` | int | 文件大小，bytes |
| `file_hash` | string | 文件 hash，建议 SHA-256 |
| `storage_backend` | string | `local` / `s3` / `minio` |
| `storage_path` | string | 原始文件路径或对象 key |
| `boundary_path` | string | 关联边界文件路径，可选 |
| `bbox` | object | 影像空间范围 |
| `crs` | string | 坐标系，如 EPSG:4326 / EPSG:32650 |
| `resolution` | object | 空间分辨率，如 `{ "x": 0.1, "y": 0.1, "unit": "m" }` |
| `band_info` | object | 波段信息，如 RGB 或 R/G/RE/NIR |
| `quality_status` | string | `pending` / `valid` / `warning` / `invalid` |
| `quality_notes` | string | 质量说明 |
| `analysis_status` | string | `not_analyzed` / `queued` / `running` / `finished` / `error` |
| `created_by` | string | 上传或登记用户 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

### 4.5 AlgorithmTask

算法任务。一次算法调用对应一条任务记录。

| 字段 | 类型 | 说明 |
|------|------|------|
| `task_id` | string | 算法任务唯一 ID |
| `asset_id` | string | 输入影像资产 ID |
| `farm_id` | string | 所属农场 |
| `field_id` | string | 所属田块 |
| `season_id` | string | 所属生育季 |
| `algorithm_name` | string | `rgb-fertilizer` / `cultivation-plan` / 后续算法 |
| `algorithm_version` | string | 算法版本 |
| `params` | object | 算法参数 |
| `params_hash` | string | 参数 hash |
| `cache_key` | string | 结果缓存键 |
| `status` | string | `queued` / `running` / `finished` / `error` |
| `pct` | int | 进度 0-100 |
| `message` | string | 任务消息 |
| `input_summary` | object | 输入摘要 |
| `download_urls` | string[] | 经 backend 暴露的下载链接 |
| `raw_path` | string | 下游 raw 结果落盘路径，可选 |
| `error_code` | string | 错误码 |
| `error_message` | string | 错误说明 |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

### 4.6 AnalysisResultSummary

分析结果摘要。用于智能体解释、页面展示和结果沉淀。

| 字段 | 类型 | 说明 |
|------|------|------|
| `result_id` | string | 分析结果唯一 ID |
| `task_id` | string | 来源算法任务 |
| `asset_id` | string | 来源影像资产 |
| `farm_id` | string | 所属农场 |
| `field_id` | string | 所属田块 |
| `season_id` | string | 所属生育季 |
| `algorithm_name` | string | 算法名称 |
| `algorithm_version` | string | 算法版本 |
| `summary_text` | string | 安全摘要，不含编造施肥量 |
| `quality_summary` | object | 质量追踪摘要 |
| `risk_tags` | string[] | 风险标签 |
| `warnings` | string[] | 风险提示 |
| `blocked_actions` | string[] | 禁止操作 |
| `numeric_result_allowed` | bool | 是否允许展示数值结果，追肥遥感类默认 false |
| `result_files` | object | 处方图、ZIP、报告、预览图路径 |
| `derived_asset_ids` | string[] | 派生资产 ID |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

---

## 5. asset_id 生成规则

建议格式：

```text
img_{sensor_type}_{capture_date}_{hash8}
```

示例：

```text
img_rgb_uav_20230802_a1b2c3d4
```

生成规则：

1. `sensor_type` 归一化为短名，如 `rgb_uav`。
2. `capture_date` 使用 `YYYYMMDD`。
3. `hash8` 取文件 SHA-256 前 8 位。
4. 如果同一天同一田块存在多个不同影像，hash 自然区分。
5. 如果 hash 冲突，追加短随机后缀。

数据库仍应对 `asset_id` 建唯一索引，对 `file_hash` 建普通索引或唯一约束组合。

---

## 6. 文件目录结构

v0.3 MVP 可先使用本地磁盘结构：

```text
data/
  imagery/
    {farm_id}/
      {field_id}/
        {season_id}/
          {asset_id}/
            raw/
              original.tif
            boundary/
              boundary.zip
              boundary.geojson
            derived/
              preview.png
              thumbnail.png
              metadata.json
  algorithm-results/
    {algorithm_name}/
      {task_id}/
        raw_response.json
        summary.json
        prescription.zip
        report.pdf
        preview.png
```

原则：

- `raw/` 保存原始上传文件。
- `boundary/` 保存用户上传边界或系统转换出的边界。
- `derived/` 保存预览图、缩略图、轻量 metadata。
- `algorithm-results/` 保存任务级产物。
- 数据库记录路径，不存大文件内容。

---

## 7. Hash 去重机制

上传登记流程：

1. 接收文件流。
2. 分块计算 SHA-256。
3. 查询 `ImageryAsset.file_hash` 是否已存在。
4. 如果同组织/同农场/同田块/同生育季已有相同 hash：
   - 不重复落盘。
   - 返回已存在 asset 或创建新的引用记录，取决于业务需要。
5. 如果 hash 不存在：
   - 写入目标存储。
   - 解析元信息。
   - 创建 `ImageryAsset`。

建议索引：

- `file_hash`
- `(farm_id, field_id, season_id, capture_date, sensor_type)`
- `(field_id, capture_date)`
- `(asset_id)`

去重边界：

- 相同文件 hash 可视为同一影像文件。
- 同一原始文件可关联多个算法任务。
- 不同裁剪版本、重采样版本或云掩膜版本应登记为派生资产，不覆盖原始资产。

---

## 8. 算法结果缓存机制

缓存键：

```text
cache_key = asset_id + algorithm_name + algorithm_version + params_hash
```

其中：

- `asset_id` 指向稳定影像资产。
- `algorithm_name` 如 `rgb-fertilizer`。
- `algorithm_version` 来自算法 gateway 或下游算法服务版本。
- `params_hash` 由规范化参数 JSON 计算 SHA-256。

参数规范化规则：

1. 移除 `None`、空字符串和无意义默认空字段。
2. 对 JSON key 排序。
3. 数值类型统一格式，如 `100` 与 `100.0` 归一。
4. 不把 request_id、时间戳、临时路径放入 hash。

缓存命中时：

- 不重复调用下游算法。
- 返回已有 `AlgorithmTask` 或 `AnalysisResultSummary`。
- 前端提示“使用已缓存分析结果”。

缓存失效条件：

- 算法版本变化。
- 参数变化。
- 原始资产 hash 变化。
- 用户显式要求重新分析。

---

## 9. RGB 算法双入口设计

### 9.1 临时上传入口

保留现有入口：

```text
POST /api/algorithms/rgb-fertilizer
```

用途：

- 小文件快速测试。
- Demo 场景。
- 用户还没有资产库时的临时任务。

边界：

- 不适合作为长期大文件工作流。
- 大文件通过本地 backend 转发到远程服务可能 timeout。
- 不沉淀为长期资产，除非后续增加“临时任务转资产”能力。

### 9.2 资产调用入口

当前第一阶段已新增后端入口：

```text
POST /api/algorithms/rgb-fertilizer/by-asset
```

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

第一阶段处理流程：

1. 根据 `asset_id` 查询 `ImageryAsset`。
2. 校验 asset 是否存在。
3. 校验 `sensor_type` 是否为 RGB 资产。
4. 校验 `storage_path` 指向的 raw 文件是否存在。
5. 读取 `storage_path` 对应文件。
6. 复用现有 RGB multipart gateway 转发逻辑，把文件作为 `image` 调用 RGB 算法。
7. 写入平台级 `algorithm_tasks`，记录 `asset_id`、`farm_id`、`field_id`、`season_id`。
8. 任务完成后，结果查询接口可读取真实 `result_metadata.json`，或从下游 progress 返回的真实 `raw_progress_json.data.result.stats` / `download_*` 沉淀结果，并写入 `algorithm_results` / `algorithm_result_files`。
9. 返回统一 `AlgorithmResponse`。

优势：

- 不需要用户重复上传大文件。
- 算法服务可以在同机或内网读取文件。
- 结果可追踪、可复用、可解释。

第一阶段边界：

- 不保存 `AnalysisResultSummary`。
- 不做多期对比。
- 不做下载代理。
- 不接 UAV。
- 不接卫星。
- 不新增地图。
- 不改变前台/后台边界。

### 9.2.1 RGB Gateway 真实链路契约

RGB by `asset_id` 已通过真实 RGB GeoTIFF finished 联调。该链路的关键不是重新上传临时文件，而是让 backend multipart 转发与线上 RGB 网页成功请求完全等价：

- 下游 URL：`POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription`。
- 文件字段：`image`。
- `.tif` / `.tiff` 使用 `image/tiff`。
- 路径文件使用流式转发，避免一次性读入 927MB 级大文件。
- 默认字段：`fertilizer_type=urea`、`Ns=100`、`DAT=30`、`levels=3`、`x_mode=r-b`、`pnc_scale=10.0`、`veg_index_mode=exg`、`crop_variety=general`、`level_ranges=`。
- `Ns` / `DAT` / `levels` 整数值必须序列化为 `100` / `30` / `3`，不能序列化为 `100.0` / `30.0` / `3.0`。
- `fertilizer_type=urea` 等非 custom 肥料不转发 `nitrogen_percent`。
- `crop_type` 是平台上下文，不转发给 RGB 下游。

结果沉淀：

- 不伪造 `result_metadata.json`。
- 优先使用真实 result metadata；当下游 progress 已包含真实 `result.stats`、`download_groups`、`zip_urls`、`zip_bundles` 时，可沉淀为 `algorithm_results` / `algorithm_result_files`。
- `numeric_result_allowed=false` 是遥感处方安全边界，表示不能直接作为最终施肥量使用，不代表任务失败。

---

## 9.3 User Console 第一阶段接入

RGB by `asset_id` 前端第一阶段只进入 User Console，不进入前台 Agent Chat。

接入位置：

```text
User Console / 影像资产库 / 资产详情页
```

交互：

1. 用户在影像资产列表选择资产。
2. 如果 `sensor_type=rgb`，资产详情页显示“发起 RGB 分析”入口。
3. 点击后展示参数表单：`fertilizer_type`、`nitrogen_percent`、`Ns`、`DAT`、`crop_type`。
4. 提交后调用 `POST /api/algorithms/rgb-fertilizer/by-asset`。
5. 返回后复用 `AlgorithmTaskCard` 展示任务状态、进度、风险提示和下载链接。

非 RGB 资产：

- 不显示“发起 RGB 分析”按钮，或显示不可用说明。
- 不发起 by-asset 请求。

错误提示：

- `asset not found`：提示刷新资产列表或确认资产是否存在。
- `raw file not found`：提示原始影像文件不存在，需要检查存储路径或重新登记影像。
- `sensor_type must be rgb`：提示当前资产不是 RGB 影像。

边界：

- 前端只调用 rice-agent-backend。
- 不直连 `rgb.rice.vin` 或算法服务端口。
- 不保存分析摘要。
- 不做多期对比。
- 不接 UAV/卫星/地图。
- 不改变前台/后台边界。

---

## 10. 前端后续页面

### 10.1 影像上传中心

职责：

- 上传 RGB GeoTIFF。
- 可选上传 boundary zip。
- 选择农场、田块、生育季、采集日期、生育期。
- 显示上传进度、文件大小、hash 计算状态和登记结果。
- 大文件提示本地开发链路可能较慢。

### 10.2 影像资产列表

职责：

- 按农场、田块、生育季、日期、传感器类型筛选资产。
- 展示资产名称、文件大小、采集日期、质量状态、分析状态。
- 支持进入详情、发起 RGB 分析、查看结果。

### 10.3 影像详情页

职责：

- 展示资产元信息。
- 展示预览图或缩略图。
- 展示 boundary、bbox、crs、resolution、band_info。
- 对 `sensor_type=rgb` 的资产展示 RGB by `asset_id` 分析入口。
- 展示当前发起的 RGB 算法任务状态。
- 历史算法任务和结果摘要后续接入。

### 10.4 RGB 分析结果页

职责：

- 展示 RGB 算法任务状态。
- 展示风险提示、质量追踪和下载链接。
- 展示 `numeric_result_allowed=false` 边界。
- raw 默认折叠。

### 10.5 算法任务中心

职责：

- 通过 `GET /api/algorithms/tasks` 查看由影像资产库、前台栽培算法或其他 backend gateway 创建的本地 registry 任务。
- 支持按状态、算法类型和来源模块筛选。
- 点击任务进入详情，调用 `GET /api/algorithms/tasks/{task_id}`。
- 任务完成或已有缓存结果时，调用 `GET /api/algorithms/tasks/{task_id}/result` 展示结果元信息。

边界：

- 只展示任务和结果 metadata，不做文件下载。
- 不展示地图。
- 不做多期对比。
- 当前 mock role 只是 UI 展示；真实权限过滤后续由 backend RBAC + data_scope 执行。

### 10.6 多期对比页

职责：

- 对同一田块多期 RGB 影像进行时间线管理。
- 展示多期质量状态和分析结果摘要。
- 支持后续时序图、长势变化图和处方变化对比。

---

## 11. 智能体调用方式

用户可以自然表达：

> 分析南京基地 1 号田 2023-08-02 的 RGB 影像。

智能体应执行：

1. 识别意图：RGB 追肥分析。
2. 提取实体：农场“南京基地”、田块“1 号田”、日期“2023-08-02”、传感器“RGB”。
3. 查询资产库：按 farm/field/date/sensor_type 定位 `ImageryAsset`。
4. 如果唯一命中：推荐调用 `rgb-fertilizer/by-asset`。
5. 如果多条命中：让用户选择具体 asset。
6. 如果未命中：提示先到影像上传中心登记影像。
7. 任务完成后：解释结果摘要、风险提示和下载链接。

用户也可以直接说：

> 用 asset_id=img_rgb_uav_20230802_a1b2c3d4 跑 RGB 追肥分析。

此时系统应直接按 `asset_id` 定位影像，不要求重新上传。

---

## 12. 大模型边界

大模型可以做：

- 意图识别。
- 资产定位。
- 任务调度建议。
- FieldContext 缺失项检查。
- 算法结果解释。
- 风险提醒。
- 引导用户补充影像、AOI、日期或田间观测。

大模型不可以做：

- 直接读取原始 GeoTIFF 大文件。
- 替代 RGB/UAV/卫星算法计算。
- 编造算法结果。
- 编造具体施肥量。
- 把遥感结果称为最终施肥处方。
- 绕过规则、安全边界和当地农技规程。

追肥遥感类结果默认：

```text
numeric_result_allowed=false
```

前端和智能体都应提示：

```text
算法结果属于辅助诊断，需结合田间调查、SPAD/叶色卡、土壤检测、历史施肥记录和当地农技规程校验。
```

---

## 13. v0.3 MVP 开发顺序

### 第一阶段：后端资产数据模型和本地文件存储

- 新增 Farm、Field、GrowingSeason、ImageryAsset、AlgorithmTask、AnalysisResultSummary 模型。
- 先使用本地 `data/imagery/` 和 `data/algorithm-results/`。
- 建立 asset_id、file_hash、field/date/sensor 索引。

### 第二阶段：影像上传登记接口

- 新增影像上传登记 API。
- 分块计算 hash。
- 保存文件到资产目录。
- 解析 GeoTIFF 基础元信息。
- 不调用 RGB 算法。

### 第三阶段：前端影像上传中心

- 支持上传 RGB GeoTIFF 和可选 boundary zip。
- 选择农场、田块、生育季、采集日期和生育期。
- 展示文件大小、上传进度、登记状态。

### 第四阶段：RGB by asset_id 调用

- 已新增 `POST /api/algorithms/rgb-fertilizer/by-asset`。
- 通过 `asset_id` 查找文件路径。
- 调用 RGB 算法。
- 保持前端不直连算法服务。

### 第五阶段：保存 RGB 分析摘要

- 任务完成后保存 `AnalysisResultSummary`。
- 保存下载链接、结果文件路径、warnings、risk_tags、blocked_actions。
- raw 落盘，不默认展开。

### 第六阶段：多期 RGB 对比

- 同一田块按日期聚合 RGB 资产。
- 展示多期分析状态、质量状态和结果摘要。
- 支持后续变化趋势解释。

### 第七阶段：再接 UAV、卫星 AOI、地图圈地和时序可视化

- 在资产库模型稳定后，再接 UAV 多光谱资产。
- 再接卫星 AOI 和 Sentinel-2 自动获取。
- 最后接地图圈地、候选影像展示和时序可视化。

---

## 14. 当前边界

本文档定义影像资产库设计，并记录当前 RGB by `asset_id` 第一阶段后端接入状态。

本阶段不做：

- 不修改前端页面。
- 不保存分析摘要。
- 不做多期 RGB 对比。
- 不接 UAV。
- 不接卫星。
- 不新增地图。
- 不改 `/api/rule-aware-answer`。
- 不改 `/api/search`。
- 不改 `/api/algorithms/cultivation-plan`。
- 不改 `/api/algorithms/rgb-fertilizer`。
