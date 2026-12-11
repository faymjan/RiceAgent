# API 文件边界说明

**日期**：2026-05-22  
**状态**：待迁移

---

## 本目录的定位

`src/rice_agent/api/` 下的文件（`app.py`、`service.py`、`schemas.py`）以及 `scripts/run_api.py` 是在 rice_kb_tools 内临时开发的 FastAPI 服务原型。

**这些文件不属于 rice_kb_tools 的正式边界。**

rice_kb_tools 的职责是：知识库构建、清洗、入库和评测工具（Markdown 切片、knowledge_items、规则候选、Excel 校验、embedding、Milvus 导入、检索调试、RAG dry-run、批量评测和报告生成）。

正式 FastAPI 智能体服务接口（RAG、rule-aware、知识库检索、规则校验、栽培/追肥方案、品种/栽培参数查询、评测结果、健康状态）应放入独立的 **rice-agent-backend** 项目。

---

## 迁移计划

本目录文件在 rice-agent-backend 项目建立后迁移，迁移时：

1. `src/rice_agent/api/app.py` → `rice-agent-backend/src/api/app.py`
2. `src/rice_agent/api/service.py` → `rice-agent-backend/src/api/service.py`
3. `src/rice_agent/api/schemas.py` → `rice-agent-backend/src/api/schemas.py`
4. `scripts/run_api.py` → `rice-agent-backend/scripts/run_api.py`

迁移完成后，本目录下的 `.py` 文件可从 rice_kb_tools 删除。

---

## 当前状态

暂时保留在 rice_kb_tools 作为参考实现，**不作为正式服务运行**。
