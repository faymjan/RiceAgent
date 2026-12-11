# 后端模块说明 — rice-agent-backend

> 本文档用于工程交接和边界固定，不是论文正文。

---

## 定位

rice-agent-backend 是系统唯一的 HTTP 服务层，基于 Python FastAPI 构建。
它负责接收前端请求、执行向量检索、调用 LLM、执行规则校验，并返回结构化 JSON。

它不负责：知识库写入（由 rice_kb_tools 离线完成）、前端渲染、source_id 生成。

---

## 推荐目录结构

```
rice-agent-backend/
├── main.py                    # FastAPI 应用入口，注册路由
├── config.py                  # 配置加载（环境变量、.env）
├── requirements.txt
├── .env.example
│
├── api/                       # 路由层，只做参数校验和响应组装
│   ├── __init__.py
│   ├── health.py              # GET /api/health
│   ├── search.py              # POST /api/search
│   ├── rag.py                 # POST /api/rag-answer
│   ├── rule_check.py          # POST /api/rule-check
│   ├── rule_aware.py          # POST /api/rule-aware-answer
│   └── eval.py                # GET /api/eval-summary
│
├── services/                  # 业务逻辑层，路由调用这里
│   ├── __init__.py
│   ├── retrieval.py           # 向量检索：查询 Milvus，返回 chunks
│   ├── rag_service.py         # RAG：检索 + LLM 推理 + 来源整理
│   ├── rule_service.py        # 规则校验：查规则表，返回合规结果
│   ├── rule_aware_service.py  # 规则感知问答：rule_service + rag_service 组合
│   └── eval_service.py        # 评估摘要：统计 Milvus collection 信息
│
├── db/                        # 数据访问层
│   ├── __init__.py
│   ├── milvus_client.py       # Milvus 连接池和查询封装
│   └── rule_store.py          # 规则表读取（JSON/SQLite，视实现而定）
│
├── llm/                       # LLM 调用封装
│   ├── __init__.py
│   ├── client.py              # LLM 客户端（OpenAI / 本地模型统一接口）
│   ├── prompts.py             # Prompt 模板
│   └── streaming.py           # SSE 流式输出工具
│
├── schemas/                   # Pydantic 请求/响应模型
│   ├── __init__.py
│   ├── search.py
│   ├── rag.py
│   ├── rule_check.py
│   ├── rule_aware.py
│   └── eval.py
│
├── middleware/                # 中间件
│   ├── __init__.py
│   ├── request_id.py          # 为每个请求注入 request_id（UUID）
│   └── cors.py                # CORS 配置
│
└── tests/                     # 测试
    ├── test_health.py
    ├── test_search.py
    ├── test_rag.py
    ├── test_rule_check.py
    └── test_rule_aware.py
```

---

## 各层职责说明

### api/ — 路由层

- 只做：参数校验（Pydantic）、调用 service、组装响应、注入 request_id。
- 不做：业务逻辑、直接访问 Milvus 或 LLM。
- 每个文件对应一个路由模块，在 `main.py` 中 `include_router`。

### services/ — 业务逻辑层

- `retrieval.py`：接收查询文本和过滤条件，调用 `db/milvus_client.py` 执行向量检索，返回 chunk 列表。
- `rag_service.py`：调用 `retrieval.py` 获取 chunks，构建 Prompt，调用 `llm/client.py`，整理来源引用。
- `rule_service.py`：接收品种×地区×季别，查询 `db/rule_store.py`，返回合规结果（不调用 LLM）。
- `rule_aware_service.py`：先调用 `rule_service.py`，将规则结果注入 Prompt，再调用 `rag_service.py`。
- `eval_service.py`：查询 Milvus collection 统计信息，返回摘要数据。
- `algorithm_service.py`：algorithms gateway 业务层。负责参数整理、下游状态映射、下载链接规整、安全边界和四个算法服务健康状态聚合；当前支持 RGB by `asset_id` 第一阶段，通过 imagery registry 定位已登记 raw 文件后复用 RGB multipart gateway；并在 cultivation、RGB 临时上传、RGB by asset 提交时写入平台级 algorithm_tasks；不执行遥感/农学算法本体，不调用 LLM 代替算法计算。
- `algorithm_registry_service.py`：Algorithm Task Registry MVP 业务层。负责同步 algorithm_services、创建本地 algorithm_tasks、查询本地任务、提供任务列表筛选分页、按 downstream_task_id 刷新进度并统一状态。
- `algorithm_results_service.py`：Algorithm Results Registry MVP 业务层。负责按本地 task_id 查询结果、解析 result metadata、写入 algorithm_results 和 algorithm_result_files，并执行 numeric_result_allowed 安全边界。
- `imagery_service.py`：Imagery Asset Registry MVP 业务层。负责 Farm、Field、GrowingSeason、ImageryAsset 的轻量 JSON index 管理、本地文件保存、asset_id 生成和 hash 去重；当前作为 RGB by `asset_id` 的资产查询来源，不接 UAV/卫星。

### adapters/ — 外部算法/数据客户端

- `milvus_client.py`：封装 Milvus 连接（pymilvus），提供 `search(query_vector, top_k, filters)` 方法。
- `algorithm_client.py`：外部算法 HTTP client，通过 httpx 调用四个独立 FastAPI 算法服务及其 `/api/health`，并把 timeout、服务不可用、非 2xx 响应转为 service 可处理的结构化结果。
- `algorithm_registry_store.py`：本地 JSON store adapter，保存 `data/algorithm_registry/services.json`、`tasks.json`、`results.json` 和 `result_files.json`。
- `local_storage.py`：本地文件存储辅助模块，用于影像资产上传时按 chunk 写入文件、计算 SHA-256 和创建目录。当前仅服务 v0.3 Imagery Asset Registry MVP，后续可替换为 MinIO/S3 adapter。

#### RGB Gateway 转发契约

`algorithm_client.py` 中的 RGB multipart gateway 必须保持与线上 RGB 网页成功请求一致：

- 下游 URL：`POST {RGB_FERTILIZER_BASE_URL}/api/start-prescription`。
- 文件字段固定为 `image`。
- `.tif` / `.tiff` 路径文件以 `image/tiff` 发送。
- 路径文件使用流式文件对象 multipart 转发，避免一次性 `read_bytes()` 读取 927MB 级大文件。
- 默认补齐 `levels=3`、`x_mode=r-b`、`pnc_scale=10.0`、`veg_index_mode=exg`、`crop_variety=general`、`level_ranges=`。
- `Ns`、`DAT`、`levels` 若为整数值，必须序列化为网页表单格式 `100` / `30` / `3`，不能改成 `100.0` / `30.0` / `3.0`。
- `fertilizer_type=urea` 等非 custom 肥料不转发 `nitrogen_percent`。
- `crop_type` 是平台上下文字段，不下发给 RGB 算法服务。

`algorithm_results_service.py` 对 RGB finished 任务的结果沉淀来源是真实下游返回：

- `result_metadata_json` / `result_metadata` / metadata 路径。
- 或 `raw_progress_json.data.result.stats`、`download_groups`、`zip_urls`、`zip_bundles` 等 raw result 元数据。

不得伪造 `result_metadata.json`。遥感追肥算法即使 finished，当前仍默认 `numeric_result_allowed=false`，表示需要田间调查、SPAD、土壤检测、历史施肥和当地规程复核，不表示任务失败。

### db/ — 数据访问层

- `milvus_client.py`：封装 Milvus 连接（pymilvus），提供 `search(query_vector, top_k, filters)` 方法。连接池在应用启动时初始化。
- `rule_store.py`：读取规则数据（v0.1 可用 JSON 文件，v0.2 迁移到 SQLite 或 PostgreSQL）。

### llm/ — LLM 调用封装

- `client.py`：统一接口，屏蔽底层模型差异（OpenAI API / 本地 Ollama 等），通过 `config.py` 切换。
- `prompts.py`：集中管理所有 Prompt 模板，不散落在 service 文件中。
- `streaming.py`：封装 SSE 流式输出，供 `rag.py` 路由使用。

### schemas/ — 数据模型

- 所有请求体和响应体用 Pydantic v2 定义，集中在此目录。
- 路由层和 service 层均使用这些模型，不用裸 dict。

### middleware/

- `request_id.py`：每个请求生成 UUID，写入响应头 `X-Request-ID`，同时注入响应体 `request_id` 字段。
- `cors.py`：开发阶段允许所有来源，生产阶段限定前端域名。

---

## 配置项（config.py / .env）

| 变量 | 说明 | 默认值 |
|------|------|------|
| `MILVUS_HOST` | Milvus 地址 | `localhost` |
| `MILVUS_PORT` | Milvus 端口 | `19530` |
| `MILVUS_COLLECTION` | Collection 名 | `rice_kb` |
| `OPENAI_API_KEY` | LLM API Key | — |
| `LLM_MODEL` | 使用的模型 | `gpt-4o` |
| `EMBEDDING_MODEL` | Embedding 模型 | `text-embedding-ada-002` |
| `RULE_STORE_PATH` | 规则文件路径 | `data/rules.json` |
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `CULTIVATION_ALGORITHM_BASE_URL` | cultivation_algorithm 服务地址 | `http://127.0.0.1:18001` |
| `RGB_FERTILIZER_BASE_URL` | rgb_fertilizer 服务地址 | `http://127.0.0.1:18256` |
| `UAV_MULTISPECTRAL_BASE_URL` | uav_multispectral_fertilizer 服务地址 | `http://127.0.0.1:18255` |
| `SATELLITE_FERTILIZER_BASE_URL` | satellite_fertilizer 服务地址 | `http://127.0.0.1:24255` |
| `ALGORITHM_API_KEY` | 外部算法服务统一 API Key；为空不加认证头 | — |
| `ALGORITHM_TIMEOUT_SECONDS` | 下游算法 HTTP 请求超时 | `30` |
| `ALGORITHM_POLL_INTERVAL_SECONDS` | 建议轮询间隔 | `2` |
| `ALGORITHM_HUB_BASE_URL` | Algorithm Hub 服务地址；为空时 services 接口走 fallback | — |
| `ALGORITHM_REGISTRY_SERVICES_PATH` | 算法服务 registry JSON 路径 | `data/algorithm_registry/services.json` |
| `ALGORITHM_REGISTRY_TASKS_PATH` | 算法任务 registry JSON 路径 | `data/algorithm_registry/tasks.json` |
| `ALGORITHM_REGISTRY_RESULTS_PATH` | 算法结果 registry JSON 路径 | `data/algorithm_registry/results.json` |
| `ALGORITHM_REGISTRY_RESULT_FILES_PATH` | 算法结果文件 registry JSON 路径 | `data/algorithm_registry/result_files.json` |
| `IMAGERY_STORAGE_ROOT` | 影像资产本地文件存储根目录 | `data/imagery` |
| `IMAGERY_REGISTRY_INDEX_PATH` | 影像资产库 JSON index 路径 | `data/imagery_registry/index.json` |

---

## 启动方式

```bash
# 开发
uvicorn main:app --reload --host 0.0.0.0 --port 8000

# 生产
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4
```

---

## 依赖（requirements.txt 核心项）

```
fastapi>=0.111.0
uvicorn[standard]>=0.29.0
pydantic>=2.7.0
pymilvus>=2.4.0
openai>=1.30.0
langchain>=0.2.0
langchain-openai>=0.1.0
python-dotenv>=1.0.0
httpx>=0.27.0
```

---

## 与其他部分的边界

| 方向 | 说明 |
|------|------|
| ← rice_kb_tools | 只读 Milvus 中已写入的数据，不调用 rice_kb_tools 的任何函数 |
| → 前端 | 通过 HTTP JSON API 交互，不共享代码或数据库连接 |
| → Milvus | 只读（search），不写入、不删除 collection |
| → LLM | 通过 `llm/client.py` 调用，不在路由层直接调用；LLM 不直接代替算法计算 |
| → rice-algorithms | 只通过 HTTP 调用独立服务，不复制四个算法项目进 backend |

---

## Planned 模块（v0.2）

| 文件 | 说明 |
|------|------|
| `api/variety_params.py` | GET /api/variety-params 路由 |
| `api/source_list.py` | GET /api/source-list 路由 |
| `db/variety_store.py` | 品种参数数据访问 |

---

## imagery 模块（v0.3 MVP）

新增文件：

| 文件 | 说明 |
|------|------|
| `app/routers/imagery.py` | 注册影像资产库基础路由 |
| `app/services/imagery_service.py` | Farm、Field、GrowingSeason、ImageryAsset 业务逻辑，本地 JSON index 管理和 hash 去重 |
| `app/adapters/local_storage.py` | 本地文件写入、目录创建和 SHA-256 计算 |
| `app/schemas/imagery.py` | 影像资产库 Pydantic 请求/响应模型 |
| `tests/test_imagery_assets.py` | 影像资产库 MVP 测试 |

对外接口：

- `POST /api/imagery/farms`
- `GET /api/imagery/farms`
- `POST /api/imagery/fields`
- `GET /api/imagery/fields`
- `POST /api/imagery/seasons`
- `GET /api/imagery/seasons`
- `POST /api/imagery/assets/upload`
- `GET /api/imagery/assets`
- `GET /api/imagery/assets/{asset_id}`

存储方式：

- 第一版不引入 PostgreSQL。
- 元信息保存在 `IMAGERY_REGISTRY_INDEX_PATH` 指向的 JSON index。
- GeoTIFF 和 boundary zip 保存在 `IMAGERY_STORAGE_ROOT` 下。
- 本地 JSON index 是 MVP 方案，后续可迁移到 SQLite/PostgreSQL，文件存储可迁移到 MinIO/S3。

边界：

- imagery 模块只做资产登记和本地文件存储。
- RGB by `asset_id` 第一阶段由 algorithms 模块读取 imagery registry 并调用 RGB gateway。
- 当前不保存分析摘要。
- 不接 UAV/卫星。
- 不影响 `/api/rule-aware-answer`、`/api/search`、`/api/algorithms/cultivation-plan`、`/api/algorithms/rgb-fertilizer`。

---

## algorithms 模块（v0.2 gateway/adapter）

新增文件：

| 文件 | 说明 |
|------|------|
| `app/routers/algorithms.py` | 注册统一 algorithms gateway 路由 |
| `app/services/algorithm_service.py` | 参数整理、状态映射、下载链接规整、安全边界和响应组装 |
| `app/services/algorithm_registry_service.py` | 平台级算法服务和任务登记、进度刷新、状态统一 |
| `app/services/algorithm_results_service.py` | 平台级算法结果 metadata 解析、结果和结果文件登记 |
| `app/adapters/algorithm_client.py` | httpx 客户端，调用四个独立 FastAPI 算法服务 |
| `app/adapters/algorithm_registry_store.py` | 本地 JSON store，保存 algorithm_services、algorithm_tasks、algorithm_results 和 algorithm_result_files |
| `app/schemas/algorithms.py` | legacy/stub 兼容请求模型、gateway 请求模型和统一响应模型 |
| `app/schemas/algorithm_registry.py` | Algorithm Task/Results Registry 请求/响应模型 |
| `tests/test_algorithms.py` | gateway mock 行为测试，不依赖真实下游服务 |
| `tests/test_algorithm_registry.py` | Algorithm Task Registry MVP 测试 |

对外统一接口：

- `POST /api/algorithms/cultivation-plan`
- `POST /api/algorithms/rgb-fertilizer`
- `POST /api/algorithms/rgb-fertilizer/by-asset`
- `GET /api/algorithms/services`
- `GET /api/algorithms/tasks`
- `GET /api/algorithms/tasks/{task_id}`
- `GET /api/algorithms/tasks/{task_id}/result`
- `POST /api/algorithms/uav-multispectral-fertilizer`
- `POST /api/algorithms/satellite-fertilizer`
- `GET /api/algorithms/health`
- `GET /api/algorithms/tasks/{algorithm}/{task_id}`
- `GET /api/algorithms/tasks/{algorithm}/{task_id}/result`

下游服务：

| 服务 | 默认地址 | 真实入口 |
|------|------|------|
| cultivation_algorithm | `http://127.0.0.1:18001` | `POST /api/full-plan/pdf/save` |
| rgb_fertilizer | `http://127.0.0.1:18256` | `POST /api/start-prescription` |
| uav_multispectral_fertilizer | `http://127.0.0.1:18255` | `POST /api/start-prescription` |
| satellite_fertilizer | `http://127.0.0.1:24255` | `POST /api/gen-rx-from-auto` |

健康检查：

- `GET /api/algorithms/health` 会由 backend 分别调用四个下游服务的 `/api/health`。
- `ALGORITHM_API_KEY` 非空时，backend 对下游健康检查同样添加 `X-API-Key`。
- 单个下游服务 timeout、connection error 或非 2xx 时，仅该服务标记为 `online=false`，总接口仍返回 HTTP 200。
- 前端只通过 backend 查看算法服务状态，不直接请求 `18001`、`18256`、`18255`、`24255`。

服务器部署快照（122.51.173.76）：

- 算法目录：`/opt/rice-algorithms/cultivation_algorithm`、`/opt/rice-algorithms/rgb_fertilizer`、`/opt/rice-algorithms/uav_multispectral_fertilizer`、`/opt/rice-algorithms/satellite_fertilizer`
- 环境变量：`/etc/rice-algorithms/*.env`
- 运行数据：`/data/rice-algorithms/*`
- systemd：`rice-algorithm-cultivation.service`、`rice-algorithm-rgb-fertilizer.service`、`rice-algorithm-uav-fertilizer.service`、`rice-algorithm-satellite-fertilizer.service`
- 公网调试域名：`https://cultivation.rice.vin`、`https://rgb.rice.vin`、`https://uav.rice.vin`、`https://satellite.rice.vin`
- rice-agent-backend 同机部署时推荐通过 `127.0.0.1` 调用四个算法服务；公网域名仅用于外部调试。
- 前端不直连算法服务；所有算法状态、任务提交、任务轮询和结果查询均通过 rice-agent-backend。

统一响应字段：

- `algorithm`
- `version`
- `status`：`queued` / `running` / `finished` / `error`
- `task_id`
- `pct`：0–100
- `message`
- `download_urls`
- `warnings`
- `risk_tags`
- `blocked_actions`
- `numeric_result_allowed`
- `input_summary`
- `raw`

当前边界：

- 不复制、不重构四个算法本体，backend 只做 HTTP gateway、字段规整和安全边界。
- `fertilizer-plan` legacy 接口保留为 deprecated 安全占位，不返回具体施肥量。
- RGB/UAV/Satellite 遥感施肥接口始终返回 `numeric_result_allowed`、`risk_tags`、`warnings`、`blocked_actions`。
- 未完成任务、失败任务或 raw 中没有正式结果时，不允许给出具体施肥量。
- 即便下游任务完成，gateway 也只整理下载链接，不把处方量提取成自然语言建议。
- `variety-suitability` 不做绝对化推荐，仍提示审定区域、推广目录、适应性和当地试验。
- 不修改、不替代 `/api/rule-aware-answer` 主链路。
