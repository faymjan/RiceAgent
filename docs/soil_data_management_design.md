# Soil Data Management / 土壤数据管理设计

> 本文档用于设计 rice_agent_system 后续的土壤数据管理能力。当前仅做设计，不改后端接口、不改前端页面、不接 RGB by `asset_id`、不接 UAV/卫星/地图，也不改变前台和后台的职责边界。

---

## 1. 背景与设计目标

当前系统已完成 User Console / 影像资产库真实浏览器联调。下一阶段需要把土壤检测数据纳入平台的后台数据管理体系，为栽培方案、追肥建议、田块档案和 Field Season Profile 提供可追溯的数据依据。

现有三份土壤数据表中，第一版主测试表建议使用：

`土壤养分含量汇总（含行政区划编号）.xlsx`

该表适合作为第一版土壤检测数据测试样本，字段包括：

- 原始编号
- 行政区划加编号
- x
- y
- Ph
- 有机质g/kg
- 碱解氮mg/kg
- 速效钾mg/kg
- 有效磷mg/kg
- 氮g/kg
- 钾 g/kg
- 磷 g/kg
- tx
- ty

设计目标：

- 将土壤数据归入 `User Console / 农场管理 / 田块档案 / 土壤检测记录`。
- 建立以农场、田块、生育季为核心的数据绑定关系。
- 支持从 Excel 批量导入土壤检测记录和指标。
- 支持用户查看已确认的土壤摘要、肥力等级和解释摘要。
- 支持管理员查看来源文件、原始字段、质量状态、异常值和审核状态。
- 为 Field Season Profile、栽培方案、追肥建议和影像资产解释提供后台确认数据。
- 明确前台智能体只读取土壤摘要，不负责土壤数据上传、编辑或管理。

---

## 2. 职责边界

土壤数据属于后台数据管理，不属于前台 Agent Chat 的上传和编辑范围。

### 2.1 后台 User Console 负责

- 土壤检测记录导入。
- 土壤检测记录查看、筛选和审核。
- 土壤检测指标标准化。
- 异常值识别和质量状态维护。
- 土壤记录与 `farm_id`、`field_id`、`season_id` 绑定。
- 生成可供前台智能体读取的土壤摘要。

### 2.2 前台 Agent Chat 负责

- 读取后台已确认的土壤摘要。
- 基于土壤摘要解释栽培方案、追肥建议和风险提示。
- 在土壤指标缺失或未确认时提示用户补充检测或联系管理员导入数据。

### 2.3 前台 Agent Chat 不负责

- 不上传土壤 Excel。
- 不编辑土壤检测记录。
- 不管理土壤指标标准。
- 不直接读取原始 Excel 文件。
- 不编造缺失的土壤检测指标。
- 不把用户聊天中临时描述的指标直接写入正式土壤档案。

---

## 3. 系统层级与绑定关系

土壤数据应纳入现有农场管理层级：

`用户/组织 -> 农场 -> 田块 -> 生育季 -> 土壤检测记录 -> 土壤指标`

含义：

- 用户/组织：数据权限和业务归属边界。
- 农场：生产基地或经营单元，对应 `farm_id`。
- 田块：实际管理、调查、施肥和检测的空间单元，对应 `field_id`。
- 生育季：同一田块在一个种植周期内的作物管理窗口，对应 `season_id`。
- 土壤检测记录：一次采样或一次实验室检测形成的记录，对应 `soil_record_id`。
- 土壤指标：某条检测记录下的单项指标，如 pH、有机质、碱解氮、速效钾、有效磷等。

### 3.1 `farm_id` 绑定

`farm_id` 表示土壤检测记录所属农场。

绑定方式：

- 导入时由管理员选择目标农场。
- 如果 Excel 中的行政区划编码可与农场区域匹配，可作为辅助校验依据。
- 同一导入批次原则上应绑定到一个农场；跨农场数据应拆分批次导入。

### 3.2 `field_id` 绑定

`field_id` 表示土壤检测记录所属田块。

绑定方式：

- 优先由管理员在导入预览中选择或批量匹配田块。
- 可基于经纬度、投影坐标或行政区划编号辅助匹配田块。
- 当坐标无法可靠落入田块边界时，记录可先进入待匹配状态。
- 未绑定 `field_id` 的记录不应进入前台智能体的正式土壤摘要。

### 3.3 `season_id` 绑定

`season_id` 表示土壤检测记录归属的种植季。

绑定方式：

- 优先按采样日期 `sample_date` 匹配田块当前或最近生育季。
- 若原表没有采样日期，导入时由管理员选择目标生育季。
- 同一田块存在多季数据时，前台智能体默认读取当前 `season_id` 的已确认记录。
- 如果当前生育季无土壤检测记录，可读取最近一次已确认记录，并在摘要中标明检测时间和时效风险。

---

## 4. 核心数据模型

### 4.1 SoilTestRecord

`SoilTestRecord` 表示一次土壤采样或检测记录，是土壤数据的主表。

| 字段 | 类型 | 说明 |
|------|------|------|
| `soil_record_id` | string | 土壤检测记录唯一 ID |
| `farm_id` | string | 所属农场 ID |
| `field_id` | string | 所属田块 ID |
| `season_id` | string | 所属生育季 ID |
| `sample_id` | string | 原始样本编号，对应原表“原始编号” |
| `region_sample_code` | string | 行政区划加编号，对应原表“行政区划加编号” |
| `sample_date` | date | 采样日期；原表缺失时可由导入批次或管理员补充 |
| `test_date` | date | 检测日期；原表缺失时可为空 |
| `sample_depth_cm` | number | 采样深度，单位 cm；原表缺失时可为空 |
| `longitude` | number | 经度，对应原表 `x` |
| `latitude` | number | 纬度，对应原表 `y` |
| `projected_x` | number | 投影坐标 X，对应原表 `tx` |
| `projected_y` | number | 投影坐标 Y，对应原表 `ty` |
| `lab_name` | string | 检测机构或实验室名称 |
| `source_file` | string | 来源文件名或对象存储 key |
| `source_type` | string | 来源类型，如 `excel_import`、`manual_entry`、`api_import` |
| `quality_status` | string | 质量状态，如 `pending`、`valid`、`warning`、`rejected` |
| `created_at` | datetime | 创建时间 |
| `updated_at` | datetime | 更新时间 |

建议补充字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| `import_batch_id` | string | 导入批次 ID |
| `review_status` | string | 审核状态，如 `unreviewed`、`approved`、`rejected` |
| `reviewed_by` | string | 审核人 |
| `reviewed_at` | datetime | 审核时间 |
| `raw_row` | object | 原始行数据快照，供管理员追溯 |
| `coordinate_status` | string | 坐标状态，如 `valid`、`missing`、`out_of_field`、`suspected_crs_error` |

### 4.2 SoilMetric

`SoilMetric` 表示某条土壤检测记录下的单项检测指标。

| 字段 | 类型 | 说明 |
|------|------|------|
| `metric_id` | string | 指标记录唯一 ID |
| `soil_record_id` | string | 所属土壤检测记录 ID |
| `metric_code` | string | 指标编码，如 `pH`、`organic_matter_g_kg` |
| `metric_name` | string | 指标名称，如“pH”、“有机质” |
| `value` | number | 指标值 |
| `unit` | string | 单位，如 `g/kg`、`mg/kg` |
| `standard_level` | string | 标准等级或肥力等级，如 `low`、`medium`、`high` |
| `interpretation` | string | 指标解释，如“有机质偏低，需重视秸秆还田和有机肥补充” |
| `created_at` | datetime | 创建时间 |

建议的 `metric_code`：

| 指标 | `metric_code` | 单位 |
|------|---------------|------|
| pH | `pH` | 无量纲 |
| 有机质 | `organic_matter_g_kg` | `g/kg` |
| 碱解氮 | `alkali_hydrolyzable_n_mg_kg` | `mg/kg` |
| 速效钾 | `available_k_mg_kg` | `mg/kg` |
| 有效磷 | `available_p_mg_kg` | `mg/kg` |
| 氮 | `total_n_g_kg` 或 `nitrogen_g_kg` | `g/kg` |
| 钾 | `total_k_g_kg` 或 `potassium_g_kg` | `g/kg` |
| 磷 | `total_p_g_kg` 或 `phosphorus_g_kg` | `g/kg` |

其中“氮g/kg”、“钾 g/kg”、“磷 g/kg”的检测口径待确认。若检测报告明确为全氮、全钾、全磷，建议使用 `total_n_g_kg`、`total_k_g_kg`、`total_p_g_kg`；若只是原表未注明形态的元素含量，建议先使用 `nitrogen_g_kg`、`potassium_g_kg`、`phosphorus_g_kg` 并标记为待确认口径。

---

## 5. Excel 字段映射

主测试表：

`土壤养分含量汇总（含行政区划编号）.xlsx`

字段映射：

| 原始字段 | 目标字段 / 指标编码 | 说明 |
|----------|--------------------|------|
| 原始编号 | `sample_id` | 样本原始编号 |
| 行政区划加编号 | `region_sample_code` | 行政区划加样本编号 |
| x | `longitude` | 经度 |
| y | `latitude` | 纬度 |
| Ph | `pH` | pH 指标；建议导入时统一大小写为 `pH` |
| 有机质g/kg | `organic_matter_g_kg` | 有机质，单位 `g/kg` |
| 碱解氮mg/kg | `alkali_hydrolyzable_n_mg_kg` | 碱解氮，单位 `mg/kg` |
| 速效钾mg/kg | `available_k_mg_kg` | 速效钾，单位 `mg/kg` |
| 有效磷mg/kg | `available_p_mg_kg` | 有效磷，单位 `mg/kg` |
| 氮g/kg | `total_n_g_kg` 或 `nitrogen_g_kg` | 检测口径待确认 |
| 钾 g/kg | `total_k_g_kg` 或 `potassium_g_kg` | 检测口径待确认；注意字段名中存在空格 |
| 磷 g/kg | `total_p_g_kg` 或 `phosphorus_g_kg` | 检测口径待确认；注意字段名中存在空格 |
| tx | `projected_x` | 投影坐标 X |
| ty | `projected_y` | 投影坐标 Y |

导入规范：

- 坐标字段 `x`、`y` 暂按经纬度处理，导入前应抽样校验数值范围。
- `tx`、`ty` 暂按投影坐标保存，不在 MVP 阶段做地图渲染。
- 指标字段统一拆分为多条 `SoilMetric`，不把所有养分指标硬塞进 `SoilTestRecord`。
- 原始字段和原始行应为管理员保留追溯能力。
- 空值、非数字、异常范围值应标记质量状态，不应静默写入有效摘要。

---

## 6. 用户可见字段与管理员可见字段

### 6.1 用户可见字段

用户在 `User Console / 农场管理 / 田块档案 / 土壤检测记录` 中可见：

- pH
- 有机质
- 碱解氮
- 速效钾
- 有效磷
- 肥力等级
- 解释摘要

用户视图应强调农业解释，而不是原始数据治理细节。

示例摘要：

- pH：6.3，适宜。
- 有机质：偏低，建议结合秸秆还田和有机肥改良。
- 碱解氮：中等，可结合苗情和目标产量调整追肥。
- 速效钾：偏低，后续追肥建议关注钾肥补充。
- 有效磷：中等，基肥阶段维持常规磷肥投入。

### 6.2 管理员可见字段

管理员视图应额外可见：

- `source_file`
- 原始字段
- 导入批次
- 质量状态
- 异常值
- 坐标字段
- 审核状态
- `source_type`
- `lab_name`
- `sample_id`
- `region_sample_code`
- `raw_row`
- 坐标匹配结果
- 田块和生育季绑定状态

管理员视图用于数据治理、导入校验、异常处理和审核发布。

---

## 7. 质量状态与审核规则

土壤记录进入前台智能体摘要前，至少需要满足：

- 已绑定 `farm_id`。
- 已绑定 `field_id`。
- 已绑定或明确关联 `season_id`。
- `quality_status = valid`。
- 审核状态为已确认或等价状态。
- 核心指标至少包含 pH、有机质、碱解氮、速效钾、有效磷中的一部分。

建议质量状态：

| 状态 | 说明 |
|------|------|
| `pending` | 已导入，待校验或待绑定 |
| `valid` | 已校验，可用于摘要和智能体引用 |
| `warning` | 存在异常但未完全拒绝，如坐标可疑或个别指标异常 |
| `rejected` | 不进入正式档案和前台摘要 |

常见异常：

- 缺少样本编号。
- 缺少田块绑定。
- 经纬度超出合理范围。
- 坐标不在目标田块附近。
- 指标值非数字。
- pH 超出合理农田土壤范围。
- 同一样本编号重复导入。
- 同一田块同一生育季存在多条冲突检测记录。

---

## 8. 与业务能力的联动

### 8.1 与栽培方案联动

栽培方案生成时可读取当前 `field_id`、`season_id` 下已确认的土壤摘要，用于解释：

- 土壤酸碱度对品种和栽培管理的影响。
- 有机质水平对基肥、有机肥、秸秆还田建议的影响。
- 碱解氮、速效钾、有效磷对肥料结构的影响。
- 土壤肥力等级对目标产量风险的影响。

栽培方案不应在缺少土壤检测记录时伪造土壤基础。

### 8.2 与追肥建议联动

追肥建议可将土壤摘要作为背景约束，与苗情、叶色、茎蘖数、生育期和算法诊断结果共同解释。

联动方式：

- pH 异常时提示肥料选择和土壤改良风险。
- 有机质偏低时提示长期培肥措施。
- 碱解氮偏低时提示氮素供应风险，但具体追肥量仍需结合苗情、地方规程和算法结果。
- 速效钾偏低时提示分蘖期、拔节期或后期钾素风险。
- 有效磷偏低时提示基肥和早期根系发育风险。

追肥建议仍应遵守规则边界：不能仅凭土壤指标直接生成最终施肥处方。

### 8.3 与影像资产联动

土壤数据不属于影像资产，也不替代影像算法结果。

联动方式：

- 影像资产用于描述田块长势、空间差异和算法任务结果。
- 土壤摘要用于解释潜在养分背景和地力基础。
- 当影像显示长势差异时，可提示管理员或农技人员结合土壤采样点、历史土壤记录和田间调查判断原因。
- MVP 阶段不接地图、不做采样点空间可视化、不接 UAV/卫星，也不通过 `asset_id` 触发土壤逻辑。

### 8.4 与 Field Season Profile 联动

Field Season Profile 应增加只读土壤摘要区，用于聚合当前田块当前生育季的已确认土壤信息。

建议摘要字段：

- `soil_summary_status`
- `latest_soil_record_id`
- `sample_date`
- `test_date`
- `pH`
- `organic_matter_g_kg`
- `alkali_hydrolyzable_n_mg_kg`
- `available_k_mg_kg`
- `available_p_mg_kg`
- `fertility_level`
- `soil_interpretation_summary`
- `missing_soil_metrics`

当当前生育季无土壤记录时：

- 可显示“暂无本季土壤检测记录”。
- 若存在历史已确认记录，可显示“最近一次检测记录”，并标记非本季数据。
- 前台智能体引用时必须说明检测时效。

---

## 9. 前台智能体读取土壤摘要规则

前台智能体只读取后台已确认的土壤摘要，不直接管理土壤数据。

读取原则：

- 只引用后台已确认的 `SoilTestRecord` 和 `SoilMetric`。
- 优先引用当前 `farm_id`、`field_id`、`season_id` 的土壤摘要。
- 不读取原始 Excel 文件。
- 不展示管理员字段。
- 不编造缺失指标。
- 不把聊天中用户临时输入的指标当作正式检测记录。
- 土壤指标缺失时，提示补充检测或联系管理员导入检测数据。
- 指标存在但质量状态不是 `valid` 时，提示数据仍待确认，不作为正式依据。

示例响应规则：

- 有 pH、有机质、碱解氮、速效钾、有效磷：可以做综合土壤肥力解释。
- 缺少速效钾：解释中不得推断钾素水平，只能提示“当前缺少速效钾检测值”。
- 当前生育季无记录但有历史记录：可以引用历史记录，但必须说明检测日期和时效风险。
- 记录未审核：不得作为正式建议依据，只可提示“后台已有待审核记录”。

---

## 10. MVP 接口规划

以下接口为后续开发规划，本步骤不实现。

### 10.1 `POST /api/soil/records`

创建单条土壤检测记录。

用途：

- 后台管理员手工录入。
- 后续 API 导入。
- 调试单条记录写入。

建议输入：

- `farm_id`
- `field_id`
- `season_id`
- `sample_id`
- `region_sample_code`
- `sample_date`
- `test_date`
- `sample_depth_cm`
- `longitude`
- `latitude`
- `projected_x`
- `projected_y`
- `lab_name`
- `metrics`

### 10.2 `GET /api/soil/records`

查询土壤检测记录列表。

用途：

- User Console 土壤检测记录列表。
- 按农场、田块、生育季、质量状态、审核状态筛选。

建议查询参数：

- `farm_id`
- `field_id`
- `season_id`
- `quality_status`
- `review_status`
- `sample_date_from`
- `sample_date_to`
- `page`
- `page_size`

### 10.3 `GET /api/soil/records/{soil_record_id}`

查询单条土壤检测记录详情。

用途：

- 用户查看土壤检测摘要。
- 管理员查看原始字段、质量状态和指标明细。

返回内容应根据角色区分：

- 普通用户：返回用户可见字段和解释摘要。
- 管理员：返回来源文件、原始字段、导入批次、异常值和审核状态。

### 10.4 `POST /api/soil/records/import`

批量导入土壤检测记录。

用途：

- 上传 `土壤养分含量汇总（含行政区划编号）.xlsx`。
- 执行字段识别、导入预览、质量校验和批次写入。

建议流程：

1. 上传 Excel。
2. 解析表头并匹配字段映射。
3. 生成导入预览。
4. 管理员选择 `farm_id`、默认 `season_id` 和田块匹配策略。
5. 执行质量校验。
6. 写入 `SoilTestRecord` 和 `SoilMetric`。
7. 返回导入批次、成功数量、警告数量、失败数量和异常明细。

---

## 11. 后续开发顺序

建议按以下顺序推进：

1. 字段设计文档。
2. 后端土壤记录 MVP。
3. 前端 User Console 土壤检测记录页面。
4. 土壤摘要进入 Field Season Profile。
5. 前台智能体引用土壤摘要做栽培/追肥解释。

阶段边界：

- 当前阶段只完成设计文档。
- 后端土壤记录 MVP 再实现模型、接口、导入和基础校验。
- 前端页面阶段再实现 User Console 的列表、详情、导入入口和角色可见字段。
- Field Season Profile 阶段再定义摘要聚合结构。
- 前台智能体阶段再接入只读土壤摘要，不新增土壤管理能力。

---

## 12. 当前阶段不做事项

本阶段明确不做：

- 不改后端接口。
- 不改前端页面。
- 不接 RGB by `asset_id`。
- 不接 UAV。
- 不接卫星。
- 不接地图。
- 不做采样点空间可视化。
- 不调整前台 Agent Chat 与后台 User Console 的职责边界。
- 不让前台智能体上传、编辑或管理土壤数据。
