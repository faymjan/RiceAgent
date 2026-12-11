# CLAUDE.md — Claude 工作入口（rice_kb_tools）

你正在协助维护 rice_kb_tools 项目。

请不要依赖聊天历史。每次开始工作前，优先读取以下文件：

- [tasks/00_project_context.md](tasks/00_project_context.md)
- [tasks/01_current_status.md](tasks/01_current_status.md)
- [tasks/02_next_actions.md](tasks/02_next_actions.md)
- [tasks/03_claude_work_rules.md](tasks/03_claude_work_rules.md)
- 当前任务文件，例如 [tasks/task_20260519_topic3_topic5_final_patch.md](tasks/task_20260519_topic3_topic5_final_patch.md)

---

## 当前项目目标

rice_kb_tools 的职责是**知识库构建、清洗、入库和评测工具**：

> Markdown 文献 → Excel 知识切片 → embedding → Milvus → TopK 检索 → RAG dry-run → 批量评测 → 报告生成

**rice_kb_tools 不作为正式后端服务运行。** 正式 API 服务由独立的 rice-agent-backend 项目负责。

**论文正文暂不推进。** 在系统版本和数据版本冻结、演示闭环形成之前，不进入论文正文撰写。已有的论文草稿（`docs/paper_chapter_*.md`）仅作为暂存材料。

---

## 当前 Milvus

| 项目 | 值 |
|---|---|
| host | `127.0.0.1` |
| port | `19530` |
| 正式库 | `rice_knowledge` |
| 测试库 | `rice_knowledge_test` |

---

## 重要原则

- 不要随意删除或重建正式库 `rice_knowledge`
- 小批量测试必须使用 `rice_knowledge_test`
- 修改 `search_milvus.py` 后必须跑对应专题回归
- 涉及 NDVI、遥感、模型、施肥量的问题必须保留风险提示
- 涉及施肥量、药剂量、处方的问题不能直接生成确定处方，只能返回证据并提示进入规则库/审核流程
- 不要修改 `.venv/`、`output/`、`regression_results/`，除非用户明确要求
- 不要移动现有 Python 脚本，除非用户明确要求重构目录
- 输出文件统一使用 UTF-8 编码
- **不要继续撰写论文正文章节**。论文相关内容只保留实验记录、评测报告、阶段总结和工程过程材料。
- **不要修改已有评测结果文件**（`results/eval_results/` 下的 xlsx/md）。
- **不要在 rice_kb_tools 中分配或生成 source_id**。source_id 由"水稻资料 Source 登记与授权管理系统"统一授权，rice_kb_tools 只校验和引用。`data/curated/data_sources_v1.xlsx` 是 Source 系统导出的对接快照，不是主台账，不允许在 rice_kb_tools 侧手动维护 source 台账。系统边界详见 `docs/system_boundary_source_registry_vs_rice_kb_tools_20260521.md`。
- **不要在 rice_kb_tools 中实现或运行正式 API 服务**。`src/rice_agent/api/` 下的文件是待迁移至 rice-agent-backend 的原型，不作为正式服务使用。正式 API 由 rice-agent-backend 项目负责。

---

## 环境信息

| 项目 | 值 |
|---|---|
| Python 虚拟环境 | `.venv/Scripts/python.exe` |
| Docker Compose 目录 | `G:\milvus` |
| Embedding 模型 | `BAAI/bge-small-zh-v1.5`（离线，512 维） |
| Excel 知识切片 | `output/knowledge_items_from_markdown.xlsx` |

---

详细状态和规则见 [tasks/](tasks/) 目录。
