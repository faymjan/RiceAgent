# 00_project_context.md — 项目背景与架构

## 项目定位

本项目是"基于大模型智能体的水稻数字稻田与栽培追肥决策系统"的知识库工程部分。

系统不是普通聊天机器人，也不是普通文献库，而是由两部分组成：

**系统业务模块**负责：
- 数字稻田
- 全域稻情
- 栽培方案
- 追肥方案
- 结构化业务功能

**大模型智能体模块**负责：
- 知识问答
- 方案解释
- 风险提醒
- 缺失信息提示
- 自然语言交互
- RAG 证据整合
- 高风险回答控制

---

## 知识库专题结构

前五个专题主要作为向量知识库，用于 RAG 检索、知识问答和方案解释。

专题六后续主要做成规则库、案例库和风险边界库，用于方案生成、追肥决策和高风险回答控制。

| 专题 | 主题 | 用途 | 状态 |
|---|---|---|---|
| 专题一 | 水稻基础科学与遗传育种 | 向量知识库 | 未入库 |
| 专题二 | 水稻全流程生产技术 | 向量知识库 | ✅ 已入库 |
| 专题三 | 水稻病虫草害与逆境管理 | 向量知识库 | ✅ 已入库 |
| 专题四 | 水稻产业经济与政策法规 | 向量知识库 | 未入库 |
| 专题五 | 水稻数据、模型与智慧农业 | 向量知识库 | ✅ 已入库 |
| 专题六 | 水稻栽培处方规则与案例库 | 规则库/案例库 | 未建设 |

---

## 数据源

| 路径 | 说明 |
|---|---|
| `E:\AAA-Markdown` | 原始 Markdown 文献 |
| `E:\A-PL\rice_kb_tools` | 知识库工具目录 |
| `E:\A-PL\rice_kb_tools\output\knowledge_items_from_markdown.xlsx` | 知识切片 Excel |

---

## 知识切片 Excel 字段

| 字段 | 说明 |
|---|---|
| `knowledge_id` | 唯一 ID |
| `topic_no` | 专题编号（专题二/三/五等） |
| `topic_name` | 专题名称 |
| `source_file` | 来源文件名 |
| `source_title` | 来源文献标题 |
| `section_path` | 章节路径 |
| `section_title` | 章节标题 |
| `content` | 知识切片正文 |
| `content_length` | 正文字符数 |
| `reliability_level` | 可靠性等级 |
| `can_be_used_for_prescription` | 是否可用于处方 |
| `need_manual_review` | 是否需要人工审核 |
| `keywords` | 关键词列表 |
| `embedding_text` | 用于 embedding 的文本 |

---

## Milvus 部署

Milvus 使用 Docker Compose 本地部署。

| 项目 | 值 |
|---|---|
| Docker Compose 目录 | `G:\milvus` |
| 数据目录 | `E:\milvus_data` |
| host | `127.0.0.1` |
| port | `19530` |
| WebUI | `http://127.0.0.1:9091/webui/` |
| 正式库 | `rice_knowledge` |
| 测试库 | `rice_knowledge_test` |

---

## Embedding 模型

| 项目 | 值 |
|---|---|
| 模型 | `BAAI/bge-small-zh-v1.5` |
| 向量维度 | 512 |
| 相似度 | COSINE |
| normalize_embeddings | True |
| 加载方式 | 离线（`HF_HUB_OFFLINE=1`，`local_files_only=True`） |

查询和入库必须使用同一个模型。

---

## 数据流水线

```
E:\AAA-Markdown（原始 Markdown 文献）
    ↓ scan_md_to_knowledge_items.py
output/knowledge_items_from_markdown.xlsx（知识切片）
    ↓ import_knowledge_to_milvus.py
rice_knowledge（Milvus 正式库）
    ↓ search_milvus.py
TopK 检索结果（含 risk_hint）
    ↓ [后续]
RAG 证据 → 水稻智能体问答
```
