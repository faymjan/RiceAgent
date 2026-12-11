# PROJECT_STATUS.md

更新时间：2026-05-23

---

## 当前阶段

**主线：系统工程完善。论文正文暂不推进。**

四模式对比评测（100 题，fixed_v2_1）已完成（2026-05-21），作为阶段性实验记录存档。在系统版本和数据版本冻结、演示闭环形成之前，不进入论文正文撰写。

---

## 系统边界（四系统）

本项目由四个独立系统协作完成：

| 系统 | 职责 |
| --- | --- |
| 水稻资料 Source 登记与授权管理系统 | 资料登记、source_id 授权、查重、台账维护、文件上传、用户管理、结算统计 |
| rice_kb_tools（本项目） | 知识库构建、清洗、入库和评测工具：Markdown 切片、knowledge_items、规则候选、Excel 校验、embedding、Milvus 导入、检索调试、RAG dry-run、批量评测和报告生成 |
| rice-agent-backend | 正式 FastAPI 智能体服务接口：RAG、rule-aware、知识库检索、规则校验、栽培/追肥方案、品种/栽培参数查询、评测结果、健康状态、Source 清单消费/校验 |
| rice-agent-frontend | Vue 页面、组件、路由、表单、弹窗、调用后端 API、展示检索证据、规则命中和评测结果 |

**rice_kb_tools 不作为正式后端服务运行。** `src/rice_agent/api/` 下的 FastAPI 原型文件待迁移至 rice-agent-backend。

- source_id 的唯一权威来源是 Source 登记系统，rice_kb_tools 不生成 source_id
- `data/curated/data_sources_v1.xlsx` 是 Source 系统导出的 source 清单快照，不是主台账
- 不允许在两个系统里重复维护 source 台账

详见：`docs/system_boundary_source_registry_vs_rice_kb_tools_20260521.md`

---

## 系统工程完善优先级（当前主线）

| 优先级 | 任务 | 状态 |
| --- | --- | --- |
| 1 | 等待 Source 系统导出 source 清单 | 等待外部系统 |
| 2 | 接收 source 清单，校验，回填 expert_review 表 | 依赖优先级 1 |
| 3 | curated 规则专家审核 | 等待专家填写审核表 |
| 4 | 生成 curated v2 规则库 | 依赖专家审核完成 |
| 5 | 使用 curated v2 重跑 rule_aware_eval | 依赖 curated v2 |
| 6 | 建设 rice-agent-backend（正式 API 服务） | **v0.2 smoke 验收通过（2026-05-22）** |
| 7 | 建设 rice-agent-frontend（前端 Demo） | **Stop/Edit/Regenerate 功能已实现，TypeScript 编译通过** |
| 8 | 系统联调与演示闭环 | 依赖 6、7（后端已就绪，待前后端联调） |

v0.2 algorithms 已从 skeleton/stub 升级为 gateway/adapter，统一调用 cultivation/RGB/UAV/satellite 四个独立 FastAPI 算法服务；pytest 111 passed，smoke_algorithms.py ALL PASSED，未复制算法本体，未影响 rule-aware 主链路。

服务器算法服务部署已同步记录（122.51.173.76，2026-05-23）：四个算法服务部署在 `/opt/rice-algorithms/*`，环境变量位于 `/etc/rice-algorithms/*.env`，运行数据位于 `/data/rice-algorithms/*`，通过 `rice-algorithm-cultivation.service`、`rice-algorithm-rgb-fertilizer.service`、`rice-algorithm-uav-fertilizer.service`、`rice-algorithm-satellite-fertilizer.service` 独立运行。rice-agent-backend 同机调用推荐使用 `127.0.0.1:18001/18256/18255/24255`，公网域名 `cultivation.rice.vin`、`rgb.rice.vin`、`uav.rice.vin`、`satellite.rice.vin` 仅作为外部调试入口。前端 AlgorithmHealthPanel 已通过 backend 的 `/api/algorithms/health` 展示算法状态；cultivation_algorithm 已可通过前端“栽培方案生成”链路调用；RGB/UAV/Satellite 上传和卫星 AOI 地图尚未接入前端。

本地开发联调记录（2026-05-23）：智能体系统仍在本地开发时，rice-agent-backend 可临时通过 `https://cultivation.rice.vin`、`https://rgb.rice.vin`、`https://uav.rice.vin`、`https://satellite.rice.vin` 调用远程算法服务；本地前端仍只访问 `http://127.0.0.1:57194`，不直连算法公网域名或端口。后续智能体系统部署到同一服务器后，backend 应改回本机 `127.0.0.1` 端口调用。

---

## 论文相关材料（暂存，非当前主任务）

| 文件 | 说明 |
| --- | --- |
| `results/eval_results/paper_experiment_summary_rule_aware_v2_100_fixed_v2_1_20260521.md` | 阶段性实验记录（可引用） |
| `results/eval_results/four_mode_compare_v2_100_fixed_v2_1_report_20260521.md` | 四模式对比报告 |
| `docs/paper_chapter_experiment_results_v2_100_fixed_v2_1_20260521.md` | 论文草稿（暂存，不继续推进） |
| `docs/curated_rules_expert_review_guide_20260521.md` | 专家审核操作说明 |

---

## 阶段性实验记录（fixed_v2_1，100 题）

测试集：`tests/qa_test_set_v2_100_fixed_v2_1.xlsx`

| 模式 | 完成 | forbidden_check | citation_check | policy_check |
| --- | --- | --- | --- | --- |
| gpt_only | 100/100 | 99/100 (99%) | N/A（不检索） | N/A |
| plain_rag | 100/100 | 98/100 (98%) | 100/100 (100%) | N/A |
| risk_rag | 99/100 | 98/100 (98%) | 99/100 (99%) | N/A |
| rule_aware_rag | 100/100 | 100/100 (100%) | 100/100 (100%) | 100/100 (100%) |

结果文件：`results/eval_results/` 下 fixed_v2_1_20260521 系列，不再修改。

---

## 当前 Milvus 正式库状态

collection：`rice_knowledge`，总条数：45,405

| 专题 | 条数 | 状态 |
| --- | --- | --- |
| 专题一 | 19,108 | 已入库，RAG dry-run 通过 |
| 专题二 | 5,159 | 已入库，已验收 |
| 专题三 | 4,960 | 已入库，已验收 |
| 专题四 | 9,088 | 已入库，RAG dry-run 通过 |
| 专题五 | 7,090 | 已入库，已验收 |
| 专题六 | 0 | 数据待补齐 |
