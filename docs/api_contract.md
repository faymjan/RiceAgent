# API 接口约定 — rice-agent-backend

> 本文档用于工程交接和边界固定，不是论文正文。
> v0.2 字段已冻结（2026-05-22），前端对接以本文档为准。

---

## 约定说明

- Base URL（开发）：`http://127.0.0.1:57194`
- 所有请求/响应均为 `application/json; charset=utf-8`
- 认证：v0.1 Demo 阶段暂不启用
- 所有响应包含 `request_id`（UUID），便于日志追踪
- 错误格式统一：

```json
{
  "error": "错误类型",
  "detail": "具体说明"
}
```

---

## 一、v0.2 已实现接口（字段已冻结）

---

### GET /api/health

**用途**：服务健康检查，确认后端及 Milvus 连接正常。

**请求**：无参数

**响应（已冻结）**：

```json
{
  "status": "ok",
  "milvus": "connected",
  "milvus_host": "127.0.0.1",
  "milvus_port": 19530,
  "milvus_collection": "rice_knowledge",
  "version": "0.1.0",
  "timestamp": "2026-05-22T10:00:00Z"
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `status` | string | 固定为 `"ok"` |
| `milvus` | string | `"connected"` 或 `"unreachable"` |
| `version` | string | 后端版本号 |
| `timestamp` | string | ISO 8601 UTC 时间 |

---

### POST /api/search

**用途**：纯向量检索，返回与查询最相关的知识片段，不经过 LLM。

**请求体**：

```json
{
  "query": "水稻分蘖期需水量",
  "top_k": 5,
  "topic_no": null
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `query` | string | 是 | 查询文本，1–500 字符 |
| `top_k` | int | 否 | 返回条数，默认 5，范围 1–20 |
| `topic_no` | string | 否 | 限定专题编号（如 `"专题二"`） |

**响应（已冻结）**：

```json
{
  "request_id": "uuid-xxxx",
  "results": [
    {
      "knowledge_id": "K_T2_001006",
      "topic_no": "专题二",
      "topic_name": "水稻全流程生产技术",
      "source_file": "cultivation_guide.pdf",
      "source_title": "水稻栽培技术规程（2023）",
      "section_path": "第五章 > 分蘖期管理",
      "content": "水稻分蘖期应保持浅水层（2-3cm）...",
      "score": 0.89,
      "risk_tags": []
    }
  ],
  "total": 1
}
```

**EvidenceItem 字段（已冻结）**：

| 字段 | 类型 | 说明 |
|------|------|------|
| `knowledge_id` | string | 知识片段唯一 ID（由 rice_kb_tools 生成） |
| `topic_no` | string | 专题编号（专题一～专题五） |
| `topic_name` | string | 专题名称 |
| `source_file` | string | 原始文件名 |
| `source_title` | string | 来源标题（展示用） |
| `section_path` | string | 章节路径 |
| `content` | string | 知识片段正文 |
| `score` | float | 向量相似度得分（0–1） |
| `risk_tags` | string[] | 风险标签（由后端注入，可为空） |

> **前端展示要求**：必须展示 `source_title`、`topic_name`、`section_path`、`content`、`score`。

---

### POST /api/rag-answer

**用途**：检索增强生成，基于向量检索结果调用 LLM 生成回答，附带来源引用和风险标签。

**请求体**：

```json
{
  "question": "水稻分蘖期如何管水？",
  "top_k": 5,
  "topic_no": null
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `question` | string | 是 | 用户问题，1–2000 字符 |
| `top_k` | int | 否 | 检索条数，默认 5 |
| `topic_no` | string | 否 | 限定专题 |

**响应（已冻结）**：

```json
{
  "request_id": "uuid-xxxx",
  "answer": "水稻分蘖期应保持浅水层（2-3cm）...",
  "evidence": [ /* EvidenceItem 列表，同 /api/search */ ],
  "risk_tags": [],
  "topic_summary": {
    "水稻全流程生产技术": 3,
    "水稻病虫草害与逆境管理": 1
  },
  "model": "deepseek-v4-flash",
  "tokens_used": 1185,
  "sources": [ /* 同 evidence，向后兼容保留 */ ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `answer` | string | LLM 生成的回答正文 |
| `evidence` | EvidenceItem[] | 检索到的知识片段（含 risk_tags） |
| `risk_tags` | string[] | 问题级风险标签，见下表 |
| `topic_summary` | object | 各专题命中数量统计 |
| `model` | string | 实际使用的 LLM 模型名 |
| `tokens_used` | int | 本次调用消耗的 token 数 |

**risk_tags 取值**：

| 标签 | 触发条件 |
|------|------|
| `remote_sensing_not_direct_prescription` | 问题含遥感/NDVI 相关关键词 |
| `high_risk_prescription` | 问题含施肥量/用量相关关键词 |

> **前端展示要求**：`risk_tags` 非空时必须在页面上显式展示风险提示。

---

### POST /api/rule-check

**用途**：关键词规则校验，判断问题是否触发风险规则，不调用 LLM。

**请求体**：

```json
{
  "query": "NDVI遥感指数低时水稻缺氮应该追施多少尿素？",
  "variety_id": null,
  "region": null,
  "season": null,
  "sowing_date": null
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `query` | string | 是 | 待校验的问题文本，1–2000 字符 |
| `variety_id` | string | 否 | 品种 ID（用于 rules.json 品种规则，v0.2） |
| `region` | string | 否 | 地区（同上） |
| `season` | string | 否 | 季别（同上） |
| `sowing_date` | string | 否 | 播种日期 ISO 8601（同上） |

**响应（已冻结）**：

```json
{
  "request_id": "uuid-xxxx",
  "matched_rules": [
    {
      "rule_id": "RS-001",
      "category": "remote_sensing",
      "description": "遥感/NDVI 指标不可直接用于施肥量决策",
      "risk_level": "warning"
    },
    {
      "rule_id": "RS-002",
      "category": "remote_sensing",
      "description": "不允许仅凭遥感/NDVI 直接给出具体施肥量",
      "risk_level": "high"
    }
  ],
  "risk_tags": [
    "remote_sensing_not_direct_prescription",
    "high_risk_prescription"
  ],
  "warnings": [
    "遥感/NDVI 指标仅供参考，不可单独作为施肥量决策依据。..."
  ],
  "blocked_actions": [
    "不允许仅凭 NDVI、遥感影像或模型指数直接给出具体施肥量（kg/亩 或 kg/ha）。"
  ],
  "suggestions": [
    "建议结合田间实地调查和 SPAD/叶色卡验证氮素状况。",
    "参考当地农技推广部门发布的施肥技术规程。"
  ],
  "compliant": false,
  "violations": [
    "不允许仅凭 NDVI、遥感影像或模型指数直接给出具体施肥量（kg/亩 或 kg/ha）。"
  ],
  "rule_hits": []
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `matched_rules` | MatchedRule[] | 命中的规则列表 |
| `risk_tags` | string[] | 风险标签（同 /api/rag-answer） |
| `warnings` | string[] | 警告文本，前端必须展示 |
| `blocked_actions` | string[] | 明确禁止的操作，非空时 compliant=false |
| `suggestions` | string[] | 建议操作列表 |
| `compliant` | bool | `blocked_actions` 为空时为 true |
| `violations` | string[] | 同 blocked_actions（向后兼容） |

**MatchedRule 字段**：

| 字段 | 类型 | 说明 |
|------|------|------|
| `rule_id` | string | 规则 ID（RS-001/RS-002/PEST-001/VAR-001） |
| `category` | string | 规则类别（remote_sensing/pesticide/variety） |
| `description` | string | 规则描述 |
| `risk_level` | string | `"info"` / `"warning"` / `"high"` |

**内置规则一览**：

| rule_id | category | risk_level | 触发关键词（部分） |
|---------|----------|------------|------|
| RS-001 | remote_sensing | warning | ndvi、遥感、缺氮、植被指数、无人机影像 |
| RS-002 | remote_sensing | high | 直接告诉我每亩、每亩追多少尿素、具体施肥量 |
| FER-001 | fertilizer | info | 追肥、施肥、分蘖肥、穗肥、尿素、氮肥 |
| PEST-001 | pesticide | warning | 农药、杀菌剂、杀虫剂、稻瘟病、纹枯病、二化螟、稻飞虱 |
| VAR-001 | variety | info | 推荐品种、品种选择、适合种什么 |

> **前端展示要求**：`warnings`、`blocked_actions`、`suggestions` 均须在页面上显式展示。

---

### POST /api/rule-aware-answer

**用途**：规则感知问答。先执行规则校验，再将规则约束注入 LLM system prompt，生成兼顾规则约束的回答。

**请求体**：

```json
{
  "question": "NDVI遥感指数低时，水稻缺氮应该追施多少尿素？",
  "variety_id": null,
  "region": null,
  "season": null,
  "top_k": 5
}
```

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `question` | string | 是 | 用户问题，1–2000 字符 |
| `variety_id` | string | 否 | 品种 ID |
| `region` | string | 否 | 地区 |
| `season` | string | 否 | 季别 |
| `top_k` | int | 否 | 检索条数，默认 5，范围 1–20 |

**响应（已冻结）**：

```json
{
  "request_id": "uuid-xxxx",
  "answer": "现有资料不足以回答该问题。任何施肥决策需结合田间实地调查...",
  "evidence": [ /* EvidenceItem 列表 */ ],
  "matched_rules": [ /* MatchedRule 列表 */ ],
  "risk_tags": [
    "remote_sensing_not_direct_prescription",
    "high_risk_prescription"
  ],
  "warnings": [
    "遥感/NDVI 指标仅供参考，不可单独作为施肥量决策依据。...",
    "直接给出具体施肥量属于高风险操作。..."
  ],
  "blocked_actions": [
    "不允许仅凭 NDVI、遥感影像或模型指数直接给出具体施肥量（kg/亩 或 kg/ha）。"
  ],
  "suggestions": [
    "建议委托当地农技人员结合土壤检测、品种需肥规律和历史施肥记录制定施肥方案。"
  ],
  "compliant": false,
  "model": "deepseek-v4-flash",
  "tokens_used": 2612,
  "rule_check": { /* 完整 RuleCheckResponse，向后兼容 */ },
  "sources": [ /* 同 evidence，向后兼容 */ ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `answer` | string | LLM 生成的回答（已受规则约束；高风险命中时由 answer_validator 替换为安全回退文本） |
| `evidence` | EvidenceItem[] | 检索到的知识片段 |
| `matched_rules` | MatchedRule[] | 命中的规则列表 |
| `risk_tags` | string[] | 风险标签 |
| `warnings` | string[] | 警告文本，前端必须展示 |
| `blocked_actions` | string[] | 明确禁止的操作 |
| `suggestions` | string[] | 建议操作 |
| `compliant` | bool | blocked_actions 为空时为 true |
| `model` | string | 实际使用的 LLM 模型名 |
| `tokens_used` | int | 本次调用消耗的 token 数 |
| `llm_status` | string | `"configured"` / `"missing_api_key"` / `"request_failed"` / `"fallback_used"` |
| `analysis_summary` | object | 执行轨迹摘要（intent、risk_assessment、evidence_summary、answer_strategy） |
| `rule_check` | object | 完整规则校验结果（向后兼容） |

> **前端展示要求**：`risk_tags`、`warnings`、`blocked_actions` 均须在页面上显式展示。此接口为核心 Demo 页面的主接口。

---

### GET /api/eval-summary

**用途**：返回知识库统计信息，供开发调试使用，不面向最终用户。

**响应示例**：

```json
{
  "request_id": "uuid-xxxx",
  "collection": "rice_knowledge",
  "total_chunks": 12480
}
```

---

### GET /api/algorithms/health

**用途**：统一检查四个独立算法服务的 `/api/health`，供前端首页展示算法服务状态。前端只调用 backend，不直连四个算法端口。

服务器部署说明：四个算法服务已部署在 `122.51.173.76`，rice-agent-backend 同机调用推荐使用 `127.0.0.1` 本机端口；`https://cultivation.rice.vin`、`https://rgb.rice.vin`、`https://uav.rice.vin`、`https://satellite.rice.vin` 仅作为公网调试域名，不作为 backend 同机生产调用首选地址。

**请求**：无参数

**响应示例**：

```json
{
  "status": "ok",
  "services": [
    {
      "key": "cultivation",
      "name": "栽培方案算法",
      "base_url": "http://127.0.0.1:18001",
      "online": true,
      "latency_ms": 12,
      "message": "服务正常",
      "raw": {}
    },
    {
      "key": "rgb",
      "name": "RGB 施肥算法",
      "base_url": "http://127.0.0.1:18256",
      "online": false,
      "latency_ms": null,
      "message": "服务不可用",
      "raw": null
    }
  ]
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| `status` | string | backend 聚合接口状态，正常为 `"ok"` |
| `services` | array | 四个算法服务健康状态 |
| `services[].key` | string | `cultivation` / `rgb` / `uav` / `satellite` |
| `services[].online` | bool | 下游 `/api/health` 是否返回 2xx |
| `services[].latency_ms` | int/null | 健康检查耗时；离线或超时时为 null |
| `services[].message` | string | 简短状态说明 |
| `services[].raw` | object/null | 简化后的下游原始健康响应 |

单个算法服务 timeout、connection error 或非 2xx 不会导致总接口 500；该服务会返回 `online=false`，总接口仍返回 HTTP 200。

---

### POST /api/algorithms/fertilizer-plan

**用途**：legacy/deprecated 安全占位接口。保留用于兼容旧调用，不接真实算法、不输出具体施肥量。

**请求体（当前可选字段）**：

```json
{
  "region": "江苏南京",
  "variety_name": "南粳9108",
  "growth_stage": "分蘖期",
  "soil_test": null,
  "ndvi_value": 0.56,
  "field_notes": null
}
```

**当前响应**：

- `status` 固定为 `"deprecated"`
- `real_algorithm_connected` 固定为 `false`
- 默认不返回具体 kg/亩 施肥量
- 即使请求包含 `ndvi_value`，也只返回风险提示和需补充的田间调查信息
- `blocked_outputs` 明确禁止输出具体施肥量、处方图或遥感直接换算用肥量

---

### POST /api/algorithms/cultivation-plan

**用途**：栽培算法 gateway，调用独立运行的 `cultivation_algorithm` 服务：

`POST {CULTIVATION_ALGORITHM_BASE_URL}/api/full-plan/pdf/save`

如果 `ALGORITHM_API_KEY` 非空，gateway 会向下游统一添加 `X-API-Key: <ALGORITHM_API_KEY>`；当前四个算法服务均兼容 `X-API-Key`，部分服务也兼容 Bearer，但 backend 先统一使用 `X-API-Key`。

**请求体（当前可选字段）**：

```json
{
  "region": "江苏南京",
  "variety_name": "南粳9108",
  "season": "单季稻",
  "growth_stage": "分蘖期",
  "transplanting_method": "机插",
  "sowing_date": "2026-05-20",
  "field_notes": null
}
```

**当前响应**：

- 返回统一任务响应：`algorithm`、`version`、`status`、`task_id`、`pct`、`message`、`download_urls`、`raw`
- `status` 统一为 `queued` / `running` / `finished` / `error`
- `RUNNING -> running`，`SUCCESS -> finished`，`FAILED -> error`
- 结果文件通过 `GET /api/algorithms/tasks/cultivation/{task_id}/result` 整理为 PDF/JSON 下载链接

---

### POST /api/algorithms/rgb-fertilizer

**用途**：RGB 遥感施肥算法 gateway，调用独立运行的 `rgb_fertilizer` 服务：

`POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription`

真实下游接口为 `multipart/form-data`。gateway 当前支持两种调用：

1. 前端上传：`multipart/form-data`
2. legacy/测试调用：JSON body

multipart 字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `image` | file | 是 | RGB GeoTIFF，`.tif` / `.tiff` |
| `boundary` | file | 否 | 田块边界 shapefile zip |
| `fertilizer_type` | string | 否 | 默认 `urea`，可选 `urea` / `ammonium_sulfate` / `custom` |
| `nitrogen_percent` | number | 否 | 自定义肥料含氮量，`custom` 时使用 |
| `Ns` | number | 否 | 默认 100，单位 kg/ha |
| `DAT` | number | 否 | 默认 30，移栽后天数 |
| `crop_type` | string | 否 | 默认 `rice` |

JSON legacy 调用仍兼容 `image_path` / `image_file_path` / `input_file_path`，gateway 会作为 `image` 文件上传，其余标量字段作为 form 参数传递。

backend 对前端暴露的可选边界字段名为 `boundary`，转发到 RGB 下游时也保持 `boundary` 字段；未选择边界文件时不传该字段。

gateway multipart 转发要求：

- 转发到下游时仍使用 `multipart/form-data`。
- `image` 文件字段保留原文件名、文件 bytes 和 content type。
- 选择边界时转发 `boundary` 文件字段；未选择时不传空 boundary 字段。
- `fertilizer_type != custom` 时不传空 `nitrogen_percent`。
- 不传 `None`、空字符串或 gateway 内部摘要字段给下游。
- 下游返回错误时，`raw` 保留下游响应，并附加 `downstream_request` 摘要；摘要只包含字段名、文件名、content_type、size_bytes 和参数，不包含文件内容。

RGB gateway 调试脚本：

```bash
python scripts/smoke_rgb_gateway.py --image "E:\path\to\test_rgb.tif"
python scripts/smoke_rgb_gateway.py --image "E:\path\to\test_rgb.tif" --boundary "E:\path\to\boundary.zip"
```

统一响应包含 `algorithm`、`version`、`status`、`task_id`、`pct`、`message`、`download_urls`、`warnings`、`risk_tags`、`blocked_actions`、`numeric_result_allowed`、`input_summary`、`raw`。RGB 结果固定作为算法辅助诊断，`numeric_result_allowed=false`。

RGB 结果下载链接由 backend 整理为：

- `GET /api/algorithms/download/rgb/{task_path}`

前端不得直连 `RGB_FERTILIZER_BASE_URL`、`rgb.rice.vin` 或 `18256`。

---

### POST /api/algorithms/rgb-fertilizer/by-asset

**用途**：RGB by `asset_id` 第一阶段接口。通过已经登记在 Imagery Asset Registry 中的 `asset_id` 调用 RGB 追肥算法，不要求用户每次临时上传 GeoTIFF。

请求体：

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

处理逻辑：

1. 根据 `asset_id` 查询 Imagery Asset Registry。
2. 校验 asset 是否存在。
3. 校验 `sensor_type` 是否为 RGB 资产。
4. 校验 `storage_path` 指向的 raw 文件是否存在。
5. 读取 `storage_path` 对应文件。
6. 复用现有 RGB multipart gateway 转发逻辑，把文件作为 `image` 转发给 RGB 算法服务。
7. 返回统一 `AlgorithmResponse`。

错误响应：

- asset 不存在：`404`，`detail` 包含 `asset not found`。
- raw 文件不存在：`404`，`detail` 包含 `raw file not found`。
- `sensor_type` 非 RGB：`422`，`detail` 包含 `sensor_type must be rgb`。

边界：

- 本阶段只打通 by-asset 调用。
- 不保存分析摘要。
- 不做多期对比。
- 不接 UAV/卫星/地图。
- 不改变前台/后台边界。
- 前端仍不得直连 `RGB_FERTILIZER_BASE_URL`、`rgb.rice.vin` 或 `18256`。

调试脚本：

```bash
python scripts/smoke_rgb_by_asset.py --asset-id "img_rgb_20260524_xxxxxxxx"
python scripts/smoke_rgb_by_asset.py --image "E:\path\to\test_rgb.tif"
```

---

### POST /api/algorithms/uav-multispectral-fertilizer

**用途**：无人机多光谱施肥算法 gateway，调用独立运行的 `uav_multispectral_fertilizer` 服务：

`POST {UAV_MULTISPECTRAL_BASE_URL}/api/start-prescription`

真实下游接口为 `multipart/form-data`。gateway 支持 `image_path` 单个多波段文件，也兼容 `image_r_path`、`image_g_path`、`image_b_path`、`image_re_path`、`image_nir_path` 单波段路径字段。

---

### POST /api/algorithms/satellite-fertilizer

**用途**：卫星遥感处方图算法 gateway，调用独立运行的 `satellite_fertilizer` 服务：

`POST {SATELLITE_FERTILIZER_BASE_URL}/api/gen-rx-from-auto`

真实下游接口是同步 JSON 接口；若下游直接返回结果且没有 `task_id`，gateway 统一映射为 `status=finished`、`pct=100`。

---

### GET /api/algorithms/tasks/{algorithm}/{task_id}

**用途**：查询统一算法任务进度。`algorithm` 支持：

- `cultivation`
- `rgb`
- `uav`
- `satellite`

状态统一规则：

- cultivation：`RUNNING -> running`，`SUCCESS -> finished`，`FAILED -> error`
- RGB/UAV/Satellite：`running -> running`，`finished -> finished`，`error -> error`
- `queued` / `pending` 保留为 `queued`
- `pct` 统一为 0–100

---

### GET /api/algorithms/tasks/{algorithm}/{task_id}/result

**用途**：整理下游结果和下载链接。兼容下游常见字段：

- `report_id`
- `task_path`
- `rel_path`
- `download_url`
- `download_urls`
- `result`
- `data`

统一响应字段：

```json
{
  "request_id": "uuid-xxxx",
  "algorithm": "rgb-fertilizer",
  "version": "gateway-v0.2",
  "status": "running",
  "task_id": "task-id",
  "pct": 35,
  "message": "处方计算中",
  "download_urls": [],
  "warnings": [],
  "risk_tags": [],
  "blocked_actions": [],
  "numeric_result_allowed": false,
  "input_summary": {},
  "raw": {}
}
```

遥感施肥类接口（RGB/UAV/Satellite）固定包含：

- `numeric_result_allowed`
- `risk_tags`
- `warnings`
- `blocked_actions`

安全边界：

- 大模型不直接代替算法计算。
- gateway 不把未完成任务、失败任务或缺少正式结果的 raw 内容解释成具体施肥量。
- 即便任务完成，也只透传/整理下载链接，不在 gateway 层提取具体施肥量写成自然语言建议。
- 遥感/处方类算法结果需结合田间调查、SPAD/叶色卡、土壤检测、历史施肥记录和当地规程校验。

---

### GET /api/algorithms/services

**用途**：查询平台级算法服务清单，并写入本地 `algorithm_services` registry。

处理逻辑：

1. 优先调用 `ALGORITHM_HUB_BASE_URL/api/services`。
2. Hub 可用时返回 hub 服务清单，`source=hub`。
3. Hub 不可用或未配置时返回 fallback 服务清单，`status=degraded`，接口不抛 traceback。
4. 同步结果写入 `data/algorithm_registry/services.json`。

响应示例：

```json
{
  "status": "degraded",
  "source": "fallback",
  "services": [
    {
      "algorithm_id": "rgb-fertilizer",
      "name": "RGB 施肥算法",
      "base_url": "http://127.0.0.1:18256",
      "status": "degraded",
      "source": "fallback",
      "raw": null,
      "updated_at": "2026-05-24T00:00:00+00:00"
    }
  ],
  "updated_at": "2026-05-24T00:00:00+00:00",
  "message": "algorithm hub unavailable; using fallback services"
}
```

---

### GET /api/algorithms/tasks/{task_id}

**用途**：查询平台级本地算法任务。这里的 `task_id` 是 `registry_task_id`，不是下游算法任务 ID。

处理逻辑：

- 从 `data/algorithm_registry/tasks.json` 查询本地任务。
- 如果有 `downstream_task_id` 且任务未终态，调用对应算法服务 `/api/progress/{downstream_task_id}`。
- 统一映射为 `queued` / `running` / `finished` / `error`。
- 下游 progress 不可用时不抛 traceback，返回本地任务并记录 `error_message`。

响应字段：

```json
{
  "task_id": "alg_task_xxxxxxxx",
  "algorithm_id": "rgb-fertilizer",
  "downstream_task_id": "rgb-task-id",
  "status": "queued",
  "pct": 0,
  "message": "任务已提交",
  "source_system": "rice-agent-backend",
  "source_module": "POST /api/algorithms/rgb-fertilizer/by-asset",
  "farm_id": "farm_xxx",
  "field_id": "field_xxx",
  "season_id": "season_xxx",
  "asset_id": "img_rgb_20260524_xxxxxxxx",
  "created_by": null,
  "org_id": null,
  "raw_request_json": {},
  "raw_progress_json": {},
  "created_at": "2026-05-24T00:00:00+00:00",
  "started_at": "2026-05-24T00:00:00+00:00",
  "finished_at": null,
  "error_message": null,
  "numeric_result_allowed": false
}
```

---

### GET /api/algorithms/tasks

**用途**：查询平台级本地算法任务列表，供 User Console / 算法任务中心展示。这里返回的是 backend registry 中的本地任务，不直接查询算法服务列表页。

支持 query 参数：

| 参数 | 说明 |
|------|------|
| `status` | 可选，`queued` / `running` / `finished` / `error` |
| `algorithm_id` | 可选，如 `cultivation-plan` / `rgb-fertilizer` |
| `source_system` | 可选，如 `agent_system` / `rice_management_system` / `imagery_asset_console` / `admin_console` |
| `source_module` | 可选，来源模块或 gateway 入口 |
| `farm_id` | 可选 |
| `field_id` | 可选 |
| `season_id` | 可选 |
| `asset_id` | 可选 |
| `limit` | 默认 50，范围 1-200 |
| `offset` | 默认 0 |

响应：

```json
{
  "items": [
    {
      "task_id": "alg_task_xxxxxxxx",
      "algorithm_id": "rgb-fertilizer",
      "downstream_task_id": "rgb-task-id",
      "status": "queued",
      "pct": 0,
      "message": "任务已提交",
      "source_system": "rice-agent-backend",
      "source_module": "POST /api/algorithms/rgb-fertilizer/by-asset",
      "farm_id": "farm_xxx",
      "field_id": "field_xxx",
      "season_id": "season_xxx",
      "asset_id": "img_rgb_20260524_xxxxxxxx",
      "created_by": null,
      "org_id": null,
      "created_at": "2026-05-25T00:00:00+00:00",
      "started_at": "2026-05-25T00:00:00+00:00",
      "finished_at": null,
      "error_message": null,
      "numeric_result_allowed": false,
      "has_result": false
    }
  ],
  "total": 1,
  "limit": 50,
  "offset": 0
}
```

`has_result=true` 表示本地 `algorithm_results` 中已有该 `task_id` 的结果缓存。

权限边界：

- 当前 JSON store MVP 先保留 mock 权限阶段。
- 后续 backend 必须按 `org_id` / `farm_id` / `field_id` / `season_id` / `asset_id` / `created_by` 注入 data_scope 过滤。
- 前端隐藏入口不是安全边界。

---

### GET /api/algorithms/tasks/{task_id}/result

**用途**：查询平台级算法任务结果。这里的 `task_id` 是本地 `registry_task_id`，不是下游算法任务 ID。

处理逻辑：

1. 查询本地 `algorithm_tasks`。
2. task 不存在返回 `404`。
3. task 未 `finished` 时返回 `numeric_result_allowed=false`，`message=task not finished`。
4. task 为 `error` 时返回 `numeric_result_allowed=false`，返回 `error_message`。
5. 如果已有 `algorithm_results`，直接返回缓存结果。
6. task `finished` 且无缓存时，从 `raw_progress_json` / `raw_request_json` 中读取 inline metadata 或 `result_metadata.json` 路径。
7. metadata 可读时解析 `result_summary`、`metrics`、`quality`、`warnings`、`risk_tags`、`result_files`。
8. 写入 `data/algorithm_registry/results.json` 和 `data/algorithm_registry/result_files.json`。
9. metadata 不存在或不可读时返回 `status=metadata_missing`，`message=result metadata not found`，不编造指标。

响应示例：

```json
{
  "task_id": "alg_task_xxxxxxxx",
  "algorithm_id": "rgb-fertilizer",
  "status": "metadata_missing",
  "message": "result metadata not found",
  "numeric_result_allowed": false,
  "result": null,
  "result_files": [],
  "cached": false
}
```

metadata 存在时：

```json
{
  "task_id": "alg_task_xxxxxxxx",
  "algorithm_id": "cultivation-plan",
  "status": "finished",
  "message": "result metadata loaded",
  "numeric_result_allowed": true,
  "result": {
    "id": "alg_result_xxxxxxxx",
    "task_id": "alg_task_xxxxxxxx",
    "algorithm_id": "cultivation-plan",
    "algorithm_version": "v1",
    "status": "finished",
    "result_summary_json": {},
    "metrics_json": {},
    "quality_json": {},
    "warnings_json": [],
    "risk_tags_json": [],
    "numeric_result_allowed": true,
    "metadata_path": "result_metadata.json",
    "raw_metadata_json": {},
    "created_at": "2026-05-24T00:00:00+00:00",
    "updated_at": "2026-05-24T00:00:00+00:00"
  },
  "result_files": [],
  "cached": false
}
```

响应字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `task_id` | string | 本地 `registry_task_id`，不是下游任务 ID |
| `algorithm_id` | string/null | 算法 ID，如 `rgb-fertilizer` |
| `status` | string | 结果查询状态，如 `finished`、`metadata_missing`、`error` |
| `message` | string | 结果查询说明或错误信息 |
| `numeric_result_allowed` | bool | 是否允许将结构化数值解释为可执行结果；RGB 当前保持 `false` |
| `result` | object/null | `algorithm_results` 记录；无结构化结果时为 `null` |
| `result_files` | array | `algorithm_result_files` 文件元信息列表，可为空 |
| `cached` | bool | 是否直接命中本地缓存结果 |

`result` 字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 结果 ID |
| `task_id` | string | 本地 `registry_task_id` |
| `algorithm_id` | string | 算法 ID |
| `algorithm_version` | string/null | 算法版本 |
| `status` | string | 结果状态 |
| `result_summary_json` | object/null | 结果摘要；不存在时前端不得编造 |
| `metrics_json` | object/null | 指标；未知字段按原字段名展示 |
| `quality_json` | object/null | 质量元信息 |
| `warnings_json` | string[] | 风险提示文本 |
| `risk_tags_json` | string[] | 风险标签 |
| `numeric_result_allowed` | bool | 结果级安全开关 |
| `metadata_path` | string/null | metadata 文件路径或来源 |
| `raw_metadata_json` | object/null | 原始 metadata；可包含 raw stats |
| `created_at` / `updated_at` | string | 创建和更新时间 |

`result_files` 字段说明：

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | string | 文件记录 ID |
| `task_id` | string | 本地 `registry_task_id` |
| `result_id` | string | 结果 ID |
| `file_type` | string | 文件类型 |
| `file_name` | string | 文件名 |
| `storage_path` | string/null | 本地路径或对象 key |
| `download_url` | string/null | 已登记的下载地址；前端不得直接跳转下游算法服务 URL |
| `file_size` | int/null | 文件大小 |
| `checksum` | string/null | 文件校验值 |
| `created_at` | string | 创建时间 |

安全规则：

- 任务未完成、失败或 metadata 缺失时 `numeric_result_allowed=false`。
- 遥感追肥算法无真实 metadata 时绝不生成具体 `kg/亩` 或 `kg/ha` 施肥量。
- 大模型只能解释算法结果、质量、风险和文件，不得替代算法计算。

兼容性：

- `POST /api/algorithms/cultivation-plan`
- `POST /api/algorithms/rgb-fertilizer`
- `POST /api/algorithms/rgb-fertilizer/by-asset`

以上三个入口保持原响应结构，`task_id` 仍是下游任务 ID，同时额外返回 `registry_task_id` 并在 `raw.algorithm_task_id` 中记录本地任务 ID。

### RGB Gateway Multipart 契约

RGB 临时上传和 RGB by `asset_id` 都必须由 `rice-agent-backend` 统一转发到下游 RGB 服务，前端禁止直连算法域名或端口。

下游成功请求契约：

| 字段 | 要求 |
|------|------|
| URL | `POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription` |
| 文件字段 | `image` |
| TIF MIME | `.tif` / `.tiff` 使用 `image/tiff` |
| 默认字段 | `fertilizer_type=urea`、`Ns=100`、`DAT=30`、`levels=3`、`x_mode=r-b`、`pnc_scale=10.0`、`veg_index_mode=exg`、`crop_variety=general`、`level_ranges=` |
| `Ns` / `DAT` / `levels` | 整数值必须序列化为 `100` / `30` / `3`，不能变成 `100.0` / `30.0` / `3.0` |
| `nitrogen_percent` | `fertilizer_type=custom` 时才转发；`urea` 等非 custom 肥料不转发 |
| `crop_type` | 平台上下文字段，不转发给 RGB 下游 |
| 大文件 | 路径文件使用流式 multipart 转发，避免一次性读入内存 |

已验证同一真实 RGB GeoTIFF：

- 网页直接上传 `https://rgb.rice.vin` 可生成处方图。
- direct curl 使用 `Ns=100&DAT=30` 可成功创建下游任务。
- direct curl 使用 `Ns=100.0&DAT=30.0` 会返回 `422 / CALCULATION_FAILED`。
- 修复后 by `asset_id` 链路可进入 `finished`，并写入 `algorithm_tasks`、`algorithm_results` 和 `algorithm_result_files`。

结果沉淀说明：

- 优先使用真实 `result_metadata_json` / `result_metadata` / metadata 路径。
- RGB 下游 progress 已返回真实 `raw_progress_json.data.result.stats` 和 `download_*` 时，可将其作为 raw metadata 沉淀。
- 不伪造 `result_metadata.json`。
- `numeric_result_allowed=false` 是遥感处方当前保守安全策略，不代表任务失败。

### POST /api/algorithms/variety-suitability

**用途**：品种适宜性算法接口骨架。当前为 stub/mock 阶段，不接真实品种适宜性模型。

**请求体（当前可选字段）**：

```json
{
  "region": "江苏南京",
  "variety_name": "南粳9108",
  "season": "单季稻",
  "crop_system": "机插稻",
  "field_notes": null
}
```

**当前响应**：

- `status` 固定为 `"stub"`
- `real_algorithm_connected` 固定为 `false`
- 不做绝对化推荐
- 必须提示核对审定区域、当地推广目录、适应性表现和当地试验结果
- 不输出“最佳”“唯一推荐”“保证适合”等结论

> algorithms 施肥与栽培接口已升级为 gateway/adapter；四个外部算法服务独立运行，不复制进 rice-agent-backend。`variety-suitability` 仍为安全核验清单。

---

### Imagery Asset Registry MVP

**用途**：v0.3 第一阶段影像资产库基础接口。当前已支持 Farm、Field、GrowingSeason、ImageryAsset 的登记、本地文件保存、asset_id 生成、hash 去重、列表和详情查询，并支持 RGB by `asset_id` 第一阶段算法调用。

当前实现：

- 元信息保存到本地 JSON index：`IMAGERY_REGISTRY_INDEX_PATH`，默认 `data/imagery_registry/index.json`
- GeoTIFF 和 boundary zip 保存到本地文件目录：`IMAGERY_STORAGE_ROOT`，默认 `data/imagery`
- 不引入 PostgreSQL
- 仅通过 `/api/algorithms/rgb-fertilizer/by-asset` 调用已登记 RGB 资产
- 不调用 UAV/卫星算法
- by-asset 第一阶段不保存分析摘要
- 不影响现有 `/api/rule-aware-answer`、`/api/search`、`/api/algorithms/cultivation-plan`、`/api/algorithms/rgb-fertilizer`

#### POST /api/imagery/farms

创建农场。

请求体：

```json
{
  "org_id": "default-org",
  "farm_name": "南京基地",
  "region_code": "320100",
  "region_name": "江苏南京",
  "owner_user_id": null
}
```

响应包含：

- `farm_id`
- `farm_name`
- `org_id`
- `region_code`
- `region_name`
- `bbox`
- `crs`
- `created_at`
- `updated_at`

#### GET /api/imagery/farms

返回农场列表。

#### POST /api/imagery/fields

创建田块。

请求体：

```json
{
  "farm_id": "farm_xxx",
  "field_name": "1号田",
  "field_code": "F001",
  "area_mu": 25.5
}
```

响应包含 `field_id`、`farm_id`、`field_name`、`area_mu`、`boundary_path`、`bbox`、`crs`、`created_at`、`updated_at`。

#### GET /api/imagery/fields

返回田块列表。可选 query：

- `farm_id`

#### POST /api/imagery/seasons

创建生育季。

请求体：

```json
{
  "farm_id": "farm_xxx",
  "field_id": "field_xxx",
  "season_name": "2023 单季稻",
  "year": 2023,
  "crop": "rice",
  "variety_name": "南粳9108"
}
```

响应包含 `season_id`、`farm_id`、`field_id`、`season_name`、`year`、`crop`、`variety_name`、`created_at`、`updated_at`。

#### GET /api/imagery/seasons

返回生育季列表。可选 query：

- `farm_id`
- `field_id`

#### POST /api/imagery/assets/upload

上传并登记影像资产。请求为 `multipart/form-data`。

字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `image` | file | 是 | 原始影像文件，如 RGB GeoTIFF |
| `boundary` | file | 否 | 田块边界 shapefile zip |
| `farm_id` | string | 是 | 农场 ID |
| `field_id` | string | 是 | 田块 ID |
| `season_id` | string | 是 | 生育季 ID |
| `asset_name` | string | 是 | 资产名称 |
| `crop` | string | 否 | 默认 `rice` |
| `variety_name` | string | 否 | 品种名称 |
| `growth_stage` | string | 否 | 生育期 |
| `capture_date` | string | 是 | 采集日期，建议 `YYYY-MM-DD` |
| `sensor_type` | string | 否 | 默认 `rgb_uav` |
| `file_type` | string | 否 | 默认 `geotiff` |
| `created_by` | string | 否 | 上传用户 |

上传后：

- 计算 SHA-256 `file_hash`
- 记录 `file_size`
- 生成 `asset_id`
- 保存原始文件到 `data/imagery/{farm_id}/{field_id}/{season_id}/{asset_id}/raw/`
- 保存 boundary 到 `data/imagery/{farm_id}/{field_id}/{season_id}/{asset_id}/boundary/`
- 初始化 `quality_status=pending`
- 初始化 `analysis_status=not_analyzed`

重复上传：

- 如果 `file_hash` 已存在，不重复保存原始文件。
- 返回已有资产信息，并设置 `is_duplicate=true`、`duplicate_of_asset_id=<existing asset_id>`。

响应示例：

```json
{
  "asset_id": "img_rgb_uav_20230802_a1b2c3d4",
  "farm_id": "farm_xxx",
  "field_id": "field_xxx",
  "season_id": "season_xxx",
  "asset_name": "2023-08-02 RGB 无人机影像",
  "crop": "rice",
  "variety_name": "南粳9108",
  "growth_stage": "分蘖期",
  "capture_date": "2023-08-02",
  "sensor_type": "rgb_uav",
  "file_type": "geotiff",
  "file_size": 927360174,
  "file_hash": "sha256...",
  "storage_backend": "local",
  "storage_path": "data/imagery/.../raw/original.tif",
  "boundary_path": "data/imagery/.../boundary/boundary.zip",
  "quality_status": "pending",
  "analysis_status": "not_analyzed",
  "is_duplicate": false,
  "duplicate_of_asset_id": null,
  "created_at": "2026-05-24T00:00:00+00:00",
  "updated_at": "2026-05-24T00:00:00+00:00"
}
```

#### GET /api/imagery/assets

返回影像资产列表。

可选 query：

- `farm_id`
- `field_id`
- `season_id`
- `sensor_type`

响应：

```json
{
  "assets": [],
  "total": 0
}
```

#### GET /api/imagery/assets/{asset_id}

返回单个影像资产详情。

---

## 二、Planned 接口（v0.2，尚未实现）

以下接口已规划，前端暂不调用。

| 接口 | 说明 |
|------|------|
| `GET /api/variety-params` | 查询品种基础参数 |
| `GET /api/source-list` | 返回知识库来源列表 |

---

## 三、接口变更记录

| 日期 | 接口 | 变更说明 |
|------|------|------|
| 2026-05-22 | /api/rule-check | 请求字段由 variety_id/region/season 改为 query（必填），variety 参数改为可选 |
| 2026-05-22 | /api/rule-check | 响应新增 matched_rules、risk_tags、warnings、blocked_actions、suggestions |
| 2026-05-22 | /api/rule-aware-answer | 响应新增 matched_rules、risk_tags、warnings、blocked_actions、suggestions、compliant |
| 2026-05-22 | /api/rag-answer | 响应新增 risk_tags、topic_summary、evidence（原 sources 保留向后兼容） |
| 2026-05-22 | 全部 | v0.1 字段冻结，前端对接以本文档为准 |
| 2026-05-22 | /api/rule-check | 新增规则 FER-001（普通施肥建议，info 级）；PEST-001 关键词扩展至疾病/害虫名称（稻瘟病、纹枯病、二化螟、稻飞虱等） |
| 2026-05-22 | /api/rule-aware-answer | 响应新增 llm_status、analysis_summary；answer_validator 后置校验上线（高风险命中时替换为安全回退文本） |
| 2026-05-22 | 全部 | v0.2 字段冻结，smoke 验收全部通过（5/5 cases） |
| 2026-05-22 | /api/algorithms/* | 新增 fertilizer-plan、cultivation-plan、variety-suitability 三个算法接口 skeleton；当前为 stub/mock，未接真实算法 |
| 2026-05-23 | /api/algorithms/* | algorithms 从 stub/mock 升级为 gateway/adapter，统一调用 cultivation/RGB/UAV/satellite 四个独立算法服务；legacy fertilizer-plan 保留为 deprecated 安全占位 |
| 2026-05-23 | /api/algorithms/health | 新增四个独立算法服务健康检查聚合接口，前端首页通过 backend 展示状态 |
| 2026-05-23 | /api/algorithms/health | 同步服务器算法服务部署信息：122.51.173.76 上四个算法服务独立运行，backend 推荐通过 127.0.0.1 调用，公网域名仅用于调试 |
| 2026-05-23 | /api/algorithms/rgb-fertilizer | 第一阶段接入 RGB GeoTIFF multipart 上传；保留 JSON legacy 调用；下载链接通过 backend `/api/algorithms/download/rgb/{task_path}` 代理 |
