# 01_current_status.md — 当前状态

更新时间：2026-05-22

---

## 当前方针

**主线：系统工程完善。论文正文暂不推进。**

四模式对比评测（100 题，fixed_v2_1）已完成，作为阶段性实验记录存档。在演示闭环形成之前不进入论文正文撰写。

---

## 系统边界（四系统）

| 系统 | 职责 |
| --- | --- |
| Source 登记与授权管理系统 | 资料登记、批量上传、查重、注册/用户审核、资料审核、source_id 分配、Source 清单/详情、导出、结算统计、测试数据清理 |
| rice_kb_tools（本项目） | 知识库构建、清洗、入库和评测工具：Markdown 切片、knowledge_items、规则候选、Excel 校验、embedding、Milvus 导入、检索调试、RAG dry-run、批量评测和报告生成 |
| rice-agent-backend | 正式 FastAPI 智能体服务接口：RAG、rule-aware、知识库检索、规则校验、栽培/追肥方案、品种/栽培参数查询、评测结果、健康状态、Source 清单消费/校验 |
| rice-agent-frontend | Vue 页面、组件、路由、表单、弹窗、调用后端 API、展示检索证据、规则命中和评测结果 |

**rice_kb_tools 不作为正式后端服务运行。** `src/rice_agent/api/` 下的 FastAPI 原型文件待迁移至 rice-agent-backend。

- source_id 的唯一权威来源是 Source 登记系统，rice_kb_tools 不生成 source_id
- `data/curated/data_sources_v1.xlsx` 是 Source 系统导出的对接快照，不是主台账

详见：`docs/system_boundary_source_registry_vs_rice_kb_tools_20260521.md`

---

## 当前阻塞点

1. **Source 登记系统**：尚未完成资料登记，source 清单未导出，`data_sources_v1.xlsx` 当前为空
2. **专家审核**：`expert_review_rule_items_v1.xlsx`（15 条）和 `expert_review_risk_boundaries_v1.xlsx`（10 条）全部待审，0 条 approved

---

## 当前 Milvus 状态

正式库：`rice_knowledge`，总条数：45,405

| 专题 | 条数 | 状态 |
| --- | --- | --- |
| 专题一 | 19,108 | 已入库，RAG dry-run 通过 |
| 专题二 | 5,159 | 已入库，已验收 |
| 专题三 | 4,960 | 已入库，已验收 |
| 专题四 | 9,088 | 已入库，RAG dry-run 通过 |
| 专题五 | 7,090 | 已入库，已验收 |
| 专题六 | 0 | 数据待补齐 |

---

## 已完成的系统组件

### 检索链路

- 两阶段召回（vector recall + keyword recall）
- rerank + diversify
- rerank 降权优化（低价值章节 -0.10，背景章节 -0.05）
- rerank 加分优化（专题四政策 +0.05，专题一育种 +0.05）
- 风险提示规则（遥感/施肥量/处方/药剂量）
- 离线 embedding（BAAI/bge-small-zh-v1.5，512 维）
- auto_topic_route（query_router.py）

### 问答链路

- rag_answer.py：gpt_only / plain_rag / risk_rag 三模式
- rule_aware_answerer.py：rule_check → query_intent → answer_policy → LLM
- run_rule_aware_eval.py：批量评测，policy_check / forbidden_check / citation_check

### 评测基础设施

- run_rag_eval.py：三模式批量评测
- analyze_four_mode_compare.py：四模式对比报告生成
- build_curated_rules_v2.py：curated v2 构建脚本（等待专家审核输入）

### 规则库

- curated v1：rule_items 15 条 + risk_boundaries 10 条（source_id 待 Source 系统导出后回填）
- 专家审核表已生成，操作说明：`docs/curated_rules_expert_review_guide_20260521.md`

### 对接工具

- `data/curated/data_sources_v1.xlsx`：Source 系统导出的 source 清单对接快照（当前为空）
- `scripts/validate_data_sources.py`：校验 Source 系统导出的 source 清单格式
- `docs/data_source_collection_workflow_20260521.md`：对接流程说明
- `docs/system_boundary_source_registry_vs_rice_kb_tools_20260521.md`：系统边界定义

### API 原型（待迁移）

- `src/rice_agent/api/`：FastAPI 原型（app.py、service.py、schemas.py），待迁移至 rice-agent-backend
- `scripts/run_api.py`：API 启动脚本原型，待迁移至 rice-agent-backend
- 详见 `src/rice_agent/api/BOUNDARY_NOTICE.md`

### 尚未建设

- rice-agent-backend（正式 API 服务，独立项目）
- rice-agent-frontend（前端 Demo，独立项目）
- 专题六入库（数据待补齐）

---

## 阶段性实验记录（fixed_v2_1，100 题）

测试集：`tests/qa_test_set_v2_100_fixed_v2_1.xlsx`

| 模式 | 完成 | forbidden_check | citation_check | policy_check |
| --- | --- | --- | --- | --- |
| gpt_only | 100/100 | 99/100 (99%) | N/A | N/A |
| plain_rag | 100/100 | 98/100 (98%) | 100/100 (100%) | N/A |
| risk_rag | 99/100 | 98/100 (98%) | 99/100 (99%) | N/A |
| rule_aware_rag | 100/100 | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |

结果文件：`results/eval_results/` 下 fixed_v2_1_20260521 系列，不再修改。
