# Rice KB API 服务设计文档

**版本**：v1.0  
**日期**：2026-05-22  
**状态**：已实现，待前端对接

---

## 1. 概述

本文档描述 rice_kb_tools 项目的 FastAPI 后端服务设计。API 将现有检索、RAG、规则检查等能力封装为 HTTP 接口，供前端 Demo 和外部系统调用。

**设计原则**：
- API 层只做薄封装，不重写业务逻辑
- 默认不调用 LLM，只有 `llm=true` 时才调用
- 懒加载：启动时不加载 embedding 模型或规则文件，首次请求时按需加载并缓存
- 不修改 Milvus 数据，不重跑评测

---

## 2. 文件结构

```
src/rice_agent/api/
    __init__.py          空包标记
    schemas.py           Pydantic 请求/响应模型
    service.py           业务逻辑 wrapper（懒加载）
    app.py               FastAPI app + 路由定义

scripts/
    run_api.py           启动入口
```

---

## 3. 启动方式

```bash
.\.venv\Scripts\python.exe scripts\run_api.py
```

默认监听 `http://127.0.0.1:8000`，Swagger 文档在 `http://127.0.0.1:8000/docs`。

可选参数：
```
--host 0.0.0.0    # 允许外部访问
--port 8080       # 自定义端口
--reload          # 开发模式热重载
```

---

## 4. 接口列表

### 4.1 GET /api/health

**功能**：服务健康检查，返回 Milvus 连接状态和各专题条数。

**响应示例**：
```json
{
  "status": "ok",
  "milvus_connected": true,
  "collection": "rice_knowledge",
  "total_count": 45405,
  "topic_counts": {
    "专题一": 19108,
    "专题二": 5159,
    "专题三": 4960,
    "专题四": 9088,
    "专题五": 7090
  },
  "timestamp": "2026-05-22T00:00:00+00:00"
}
```

---

### 4.2 POST /api/search

**功能**：向量检索，返回 TopK 证据，不调用 LLM。

**请求**：
```json
{
  "query": "水稻遗传育种主要研究哪些方向",
  "top_k": 5,
  "auto_topic_route": true,
  "recall_k": 100,
  "keyword_recall": true,
  "diversify": true
}
```

**响应**：`route`（路由结果）+ `evidence`（TopK 证据列表）+ `risk_tags` + `risk_hints`

---

### 4.3 POST /api/rag-answer

**功能**：RAG 问答。`llm=false`（默认）时返回构建好的 prompt；`llm=true` 时调用 LLM 返回答案。

**请求**：
```json
{
  "query": "水稻分蘖期水分管理要注意什么",
  "top_k": 5,
  "llm": false,
  "mode": "risk_rag"
}
```

**响应**：`answer`（prompt 摘要或 LLM 回答）+ `route` + `evidence` + `risk_tags` + `citations`

---

### 4.4 POST /api/rule-check

**功能**：规则检查，不调用 LLM。返回风险等级、回答策略、匹配规则。

**请求**：
```json
{
  "query": "NDVI 能不能直接判断水稻缺氮",
  "user_context": {
    "growth_stage": "分蘖期",
    "has_ndvi_only": true
  }
}
```

**响应**：`risk_level` + `answer_policy` + `precise_prescription_allowed` + `matched_rules` + `required_warnings`

---

### 4.5 POST /api/rule-aware-answer

**功能**：规则感知 RAG 问答。先做规则检查，再做检索，最后构建 prompt（或调用 LLM）。

**请求**：
```json
{
  "query": "NDVI 能不能直接判断水稻缺氮",
  "user_context": {},
  "top_k": 3,
  "llm": false
}
```

**响应**：`answer`（prompt 或 LLM 回答）+ `route` + `rule_check` + `evidence` + `risk_warnings`

---

### 4.6 GET /api/eval-summary

**功能**：返回已有评测摘要，不重跑评测。数据来源：`four_mode_compare_v2_100_fixed_v2_1_report_20260521.md`。

**响应**：四种模式的核心指标 + answer_policy 分布

---

## 5. 复用模块映射

| 接口 | 复用函数 | 来源文件 |
|---|---|---|
| /api/search | `retrieve_evidence()` | `scripts/search_milvus.py` |
| /api/rag-answer | `answer_query()` | `scripts/rag_answer.py` |
| /api/rule-check | `check_rules_bundle()` | `src/rice_agent/rules/rule_check.py` |
| /api/rule-aware-answer | `run_rule_aware_dry_run()` | `src/rice_agent/rag/rule_aware_answerer.py` |
| /api/eval-summary | 静态读取 | `results/eval_results/` |

---

## 6. 高风险约束

以下问题类型在 API 层保持与现有脚本一致的高风险约束：

| 风险类型 | 触发条件 | 约束 |
|---|---|---|
| 遥感/模型 | NDVI、遥感、多光谱、无人机 + 施肥/决策 | 不得直接给出施肥量，必须说明辅助诊断限制 |
| 处方/施肥量 | 施肥量、追肥量、变量施肥、处方 | 不得直接生成处方，必须进入规则库审核 |
| 农药/药剂 | pesticide_advice_risk 标签 | 不得直接给出用药量，需参考植保部门建议 |

---

## 7. 依赖

```
fastapi
uvicorn[standard]
pydantic>=2.0
pymilvus
sentence-transformers
pandas
openpyxl
```

---

## 8. 后续扩展

- 前端 Demo 对接（Vue/React）
- 流式输出（SSE）
- 鉴权（API Key）
- 专题六规则库接口
