# task_20260519_topic6_data_templates.md — 专题六数据模板包设计

创建时间：2026-05-19

---

## 背景

三模式对比评测已完成，论文实验材料已整理。下一阶段进入专题六（水稻栽培追肥决策规则库）的数据结构设计。

本任务只做数据目录、Excel 模板和 mock 测试数据，不写规则代码，不修改 RAG 主流程。

---

## 目标

1. 建立 data/ 目录结构（templates / mock / raw / curated）
2. 设计 12 个数据模板，覆盖品种、栽培、土壤、施肥、规则、风险、案例、来源、观测、遥感、气象、处方
3. 每个模板包含 data sheet（示例数据）和 dictionary sheet（字段定义）
4. 生成 5 个 mock 数据文件用于后续工程测试
5. 编写 data/README_data.md 说明文档

---

## 完成状态

### 目录结构

- [x] data/templates/
- [x] data/mock/
- [x] data/raw/
- [x] data/curated/

### 模板文件（12 个）

- [x] variety_params_template.xlsx — 品种参数
- [x] cultivation_params_template.xlsx — 栽培参数
- [x] soil_thresholds_template.xlsx — 土壤阈值
- [x] fertilizer_params_template.xlsx — 施肥参数
- [x] rule_items_template.xlsx — 规则条目
- [x] risk_boundaries_template.xlsx — 风险边界
- [x] case_items_template.xlsx — 案例条目
- [x] data_sources_template.xlsx — 数据来源
- [x] field_observation_schema_template.xlsx — 田间观测模式
- [x] remote_sensing_params_template.xlsx — 遥感参数
- [x] weather_risk_thresholds_template.xlsx — 气象风险阈值
- [x] prescription_log_template.xlsx — 处方日志

### Mock 数据文件（5 个）

- [x] mock_variety_params.xlsx
- [x] mock_cultivation_params.xlsx
- [x] mock_rule_items.xlsx
- [x] mock_risk_boundaries.xlsx
- [x] mock_case_items.xlsx

### 文档

- [x] data/README_data.md

---

## 设计原则

1. 每个模板的 dictionary sheet 包含：field_name, field_label, description, required, data_type, allowed_values, example, notes
2. 所有数据文件包含 data_status 字段（template / mock / verified / production）
3. mock 数据仅用于工程测试，不能用于真实农业处方或论文结论
4. 模板覆盖专题六规则引擎所需的全部输入数据类型

---

## 约束

- 不修改 rag_answer.py / search_milvus.py / query_router.py / run_rag_eval.py
- 不调用 OpenAI API
- 不修改 Milvus
- 不覆盖原始评测文件

---

## 后续计划

1. 专家填写真实数据到 raw/ 目录
2. 数据清洗脚本（待开发）
3. 规则引擎原型（待开发）
4. 规则引擎与 RAG 系统集成（待开发）
