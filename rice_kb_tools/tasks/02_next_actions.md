# 02_next_actions.md — 下一步任务

更新时间：2026-05-22

---

## 当前方针

**主线：系统工程完善。论文正文暂不推进。**

rice_kb_tools 只负责知识库构建、清洗、入库和评测工具。正式 API 服务由 rice-agent-backend 负责，前端由 rice-agent-frontend 负责。rice_kb_tools 不作为正式后端服务运行。

---

## rice_kb_tools 内部任务（按优先级）

### 1. 等待 Source 系统导出 source 清单（当前阻塞点之一）

Source 登记系统完成资料登记和 source_id 授权后，导出 source 清单，放入 `data/curated/data_sources_v1.xlsx`，然后运行：

```bash
.venv\Scripts\python.exe scripts\validate_data_sources.py
```

### 2. 将 source_id 回填到 expert_review 表

接收 source 清单后，将对应 source_id 回填到：

- `data/curated/expert_review_rule_items_v1.xlsx`
- `data/curated/expert_review_risk_boundaries_v1.xlsx`

### 3. curated 规则专家审核（当前阻塞点之二）

审核文件：

- `data/curated/expert_review_rule_items_v1.xlsx`（15 条，全部待审）
- `data/curated/expert_review_risk_boundaries_v1.xlsx`（10 条，全部待审）

操作说明：`docs/curated_rules_expert_review_guide_20260521.md`

当前状态：0 条 approved，等待专家填写。

### 4. 生成 curated v2 规则库

依赖：专家审核完成，至少有 1 条 `review_status=approved` + `approved_for_v2=yes`。

```bash
.venv\Scripts\python.exe scripts\build_curated_rules_v2.py
```

输出：`data/curated/curated_rule_items_v2.xlsx`、`data/curated/curated_risk_boundaries_v2.xlsx`

### 5. 使用 curated v2 重跑 rule_aware_eval

依赖：curated v2 生成完成，系统规则路径更新。测试集沿用 `tests/qa_test_set_v2_100_fixed_v2_1.xlsx`。

---

## 独立项目任务（不在 rice_kb_tools 内实现）

### 6. 建设 rice-agent-backend（正式 API 服务）

独立项目。将 `src/rice_agent/api/` 下的 FastAPI 原型迁移过去，实现正式服务接口。

参考：`src/rice_agent/api/BOUNDARY_NOTICE.md`、`docs/api_service_design_20260521.md`

### 7. 建设 rice-agent-frontend（前端 Demo）

独立项目。Vue 页面，调用 rice-agent-backend API，展示检索证据、规则命中和评测结果。

### 8. 系统联调与演示闭环

依赖 6、7 完成后，端到端联调：前端 → rice-agent-backend → rice_kb_tools 知识库 → LLM → 回答。

---

## 已完成（归档参考）

- 专题一/二/三/四/五 全量入库（45,405 条）
- 五专题 RAG dry-run 通过，rerank 降权/加分优化完成
- 两阶段召回 + rerank + diversify
- 风险提示规则（遥感/施肥量/处方/药剂量）
- 离线 embedding + Windows 编码修复
- 回归测试基础设施
- 生产库保护机制
- 项目文档整理（README / CLAUDE / PROJECT_STATUS / tasks）
- 轻量规则版 query_router.py 完成（支持五专题，16 条路由测试全部通过）
- rag_answer.py 完成，正式 LLM 调用 5 条测试全部通过（2026-05-19）
- run_rag_eval.py 完成，30/30 通过（2026-05-19）
- 三模式对比评测完成（2026-05-19）
- rule_aware_rag 完成，100 题四模式评测通过（2026-05-21）
- curated v1 规则库整理完成，专家审核表已生成（2026-05-21）
- 系统边界说明文档生成，data_sources_v1.xlsx 对接表已建立（2026-05-21）
- FastAPI 原型开发完成，已加边界声明，待迁移至 rice-agent-backend（2026-05-22）
- 四系统边界最终确定，rice_kb_tools 恢复为纯知识库工具边界（2026-05-22）
