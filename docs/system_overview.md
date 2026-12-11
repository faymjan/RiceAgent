# 系统总览 — rice_agent_system

> 本文档用于工程交接和边界固定，不是论文正文。

---

## 1. 系统定位

rice_agent_system 是一套面向水稻生产的知识问答与决策辅助平台，由五个独立部分协作完成。
系统的核心能力是：基于结构化知识库，对用户的农业问题给出有据可查的回答，并支持规则校验与方案生成。

---

## 2. 五方关系总览

```
Source 登记与授权管理系统
        │
        │  登记 source_id、授权元数据、数据来源说明
        ▼
  rice_kb_tools
        │
        │  离线脚本：清洗、切片、向量化、写入 Milvus
        │  不对外提供 HTTP 服务
        ▼
rice-agent-backend
        │
        │  HTTP API：检索、RAG 问答、规则校验、方案生成
        ▼
rice-agent-frontend
        │
        │  Vue Demo：调用后端 API，展示结果
        ▼
     docs/
        （工程文档，不参与运行时）
```

---

## 3. 各部分职责边界

### 3.1 Source 登记与授权管理系统

- 负责：为每条知识来源分配 `source_id`，记录来源名称、机构、授权类型、有效期。
- 不负责：向量化、检索、问答逻辑。
- 输出：`source_id` 及元数据，供 `rice_kb_tools` 写库时引用。

### 3.2 rice_kb_tools

- 性质：**离线工具脚本集合**，不是后端服务，不暴露 HTTP 接口。
- 负责：
  - 读取原始文档，按 `source_id` 打标签。
  - 文本清洗、分块、调用 Embedding 模型生成向量。
  - 将向量和元数据写入 Milvus Collection。
  - 维护结构化规则表（品种参数、施肥规则等）。
- 不负责：在线检索、RAG 推理、用户请求处理。

### 3.3 rice-agent-backend

- 性质：Python FastAPI 后端服务，系统的唯一 HTTP 服务层。
- 负责：
  - 接收前端请求，执行 Milvus 向量检索。
  - 调用 LLM 完成 RAG 问答、规则感知回答。
  - 执行规则校验（品种×地区×季节合规性判断）。
  - 生成栽培方案、施肥方案（planned）。
  - 返回结构化 JSON 响应。
- 不负责：前端渲染、source_id 生成、知识库写入。

### 3.4 rice-agent-frontend

- 性质：Vue 3 Demo 前端，纯展示与交互层。
- 负责：
  - 提供用户输入界面（问题、品种、地区等参数）。
  - 调用后端 API，展示返回结果。
  - 展示来源引用、规则校验结果、方案内容。
- 不负责：
  - Milvus 操作、向量检索、RAG 逻辑。
  - 规则判断、source_id 生成。
  - 任何直接访问数据库的操作。

### 3.5 docs/

- 工程文档目录，记录接口约定、模块边界、数据结构、部署方式。
- 不参与系统运行时。

---

## 4. 数据流简述

```
用户输入（前端）
    │
    ▼
POST /api/search 或 /api/rag-answer（后端）
    │
    ├─ 向量检索 → Milvus（由 rice_kb_tools 预先写入）
    ├─ 规则查询 → 结构化规则表
    └─ LLM 推理 → 生成回答 + 来源引用
    │
    ▼
JSON 响应 → 前端展示
```

---

## 5. 技术栈概览

| 层次 | 技术 |
|------|------|
| 前端 | Vue 3 + Vite + Element Plus |
| 后端 | Python 3.11 + FastAPI + LangChain |
| 向量库 | Milvus 2.x |
| LLM | 可配置（默认 OpenAI / 本地模型） |
| Embedding | text-embedding-ada-002 或同类模型 |
| 知识库工具 | rice_kb_tools（离线脚本，非服务） |

---

## 6. 版本说明

| 版本 | 状态 | 说明 |
|------|------|------|
| v0.1 | 当前 | Demo 阶段：search、rag-answer、rule-check 可用 |
| v0.2 | Planned | cultivation-plan、fertilizer-plan、variety-params |
| v0.3 | Planned | source-list、eval-summary、多轮对话 |
