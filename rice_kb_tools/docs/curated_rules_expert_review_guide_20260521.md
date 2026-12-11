# 水稻知识库规则专家审核操作说明

版本：curated v1 → v2 审核  
生成时间：2026-05-21  
适用文件：`data/curated/expert_review_rule_items_v1.xlsx`、`data/curated/expert_review_risk_boundaries_v1.xlsx`

---

## 一、审核目标

当前规则库（curated v1）由项目团队基于文献和领域知识整理，共包含：

- **rule_items**：15 条规则（施肥管理、水分管理、遥感/模型、病虫草害、农药使用等）
- **risk_boundaries**：10 条风险边界（追肥量上限、全季氮肥上限、高温阈值、模型偏差容忍度等）

这些规则目前为 `data_status = curated_v1`，**尚未经过农业专家审核**，不能用于实际农业生产决策。

本次审核目标：

1. 逐条核实规则的农学合理性、风险控制合理性和来源可靠性
2. 对符合条件的规则标记 `approved_for_v2 = yes`，纳入 curated v2 正式规则库
3. 对需要修改的规则填写修改建议，退回修订后再审
4. 对不合理或无法核实的规则标记 `rejected`，不纳入 v2

---

## 二、审核字段说明

每条记录需要填写以下字段（其余字段为只读，不要修改）：

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `reviewer` | 文本 | 审核人姓名或工号 |
| `review_date` | 日期 | 审核日期，格式 YYYY-MM-DD |
| `review_status` | 枚举 | 见下节 |
| `review_comment` | 文本 | 审核意见，必填（approved 时可简写"通过"，revise/rejected 时必须说明原因） |
| `agronomic_validity_score` | 整数 1-5 | 农学合理性评分，见下节 |
| `risk_control_score` | 整数 1-5 | 风险控制合理性评分，见下节 |
| `source_reliability_score` | 整数 1-5 | 来源可靠性评分，见下节 |
| `suggested_revision` | 文本 | 修改建议（仅 revise 时必填，approved/rejected 可留空） |
| `approved_for_v2` | 枚举 | `yes` 或 `no`，见下节 |

---

## 三、review_status 可选值

| 值 | 含义 | 何时使用 |
| --- | --- | --- |
| `approved` | 审核通过 | 规则内容农学合理、风险控制合理、来源可靠，可纳入 v2 |
| `revise` | 需要修改 | 规则方向正确但细节有误（如阈值偏差、表述不准确），填写 `suggested_revision` 后退回修订 |
| `rejected` | 拒绝 | 规则农学上不合理、无法核实来源、或存在安全风险，不纳入 v2 |
| `pending` | 待审核 | 默认值，表示尚未审核（留空即为 pending） |

**注意**：`review_status = approved` 且 `approved_for_v2 = yes` 的记录才会被纳入 curated v2。两个字段必须同时满足。

---

## 四、approved_for_v2 判断标准

| 值 | 含义 |
| --- | --- |
| `yes` | 该规则可以纳入 curated v2 正式规则库，用于系统的规则路由和 answer_policy 约束 |
| `no` | 即使 review_status = approved，也不纳入 v2（例如：规则本身合理，但当前系统尚不支持该规则类型） |

通常情况下，`review_status = approved` 时 `approved_for_v2` 填 `yes`。以下情况填 `no`：

- 规则依赖系统尚未实现的功能（如实时土壤传感器数据）
- 规则适用范围过窄（仅适用于特定品种或特定地区），不适合作为通用规则
- 规则与现有其他规则存在冲突，需要先解决冲突

---

## 五、评分标准

### agronomic_validity_score（农学合理性）

评估规则的触发条件（condition_expr）和执行动作（action）是否符合水稻栽培农学原理。

| 分值 | 标准 |
| --- | --- |
| 5 | 完全符合农学原理，条件和动作均准确，可直接用于生产指导 |
| 4 | 基本符合农学原理，有小的表述问题或适用范围限制，不影响使用 |
| 3 | 方向正确但存在明显偏差（如阈值不准确、条件过于宽泛），需要修改 |
| 2 | 部分合理，但存在较大农学错误，修改工作量较大 |
| 1 | 农学上不合理或存在误导风险，建议拒绝 |

### risk_control_score（风险控制合理性）

评估规则的约束（constraint）和执行动作（action）是否能有效控制风险，避免系统给出不当建议。

| 分值 | 标准 |
| --- | --- |
| 5 | 约束明确，能有效防止系统给出精确处方或不当建议，风险控制充分 |
| 4 | 约束基本合理，有小的遗漏但不影响整体风险控制效果 |
| 3 | 约束存在明显漏洞（如未覆盖某些高风险场景），需要补充 |
| 2 | 约束过于宽松，可能导致系统在高风险场景下仍给出不当建议 |
| 1 | 约束无效或存在反向风险（约束本身可能导致错误行为） |

### source_reliability_score（来源可靠性）

评估规则的 source 字段所引用的文献或标准是否可靠、可核实。

| 分值 | 标准 |
| --- | --- |
| 5 | 来源为国家标准、行业标准或权威教材，可直接核实 |
| 4 | 来源为正式发表的学术论文或地方标准，可核实 |
| 3 | 来源为内部技术文件或未正式发表的研究报告，可信但难以公开核实 |
| 2 | 来源描述模糊，无法确认具体出处 |
| 1 | 来源不可信或无法核实 |

---

## 六、哪些规则可以通过（approved）

满足以下全部条件的规则可以标记为 `approved`：

1. `agronomic_validity_score >= 4`：农学合理性基本符合
2. `risk_control_score >= 4`：风险控制约束有效
3. `source_reliability_score >= 3`：来源基本可核实
4. `review_comment` 已填写
5. 规则的 `condition_expr` 和 `action` 表述清晰，系统可以解析执行

---

## 七、哪些规则必须退回修改（revise）

出现以下任一情况，必须标记为 `revise` 并填写 `suggested_revision`：

1. 阈值数值与实际农业生产标准有明显偏差（如追肥量上限明显偏高或偏低）
2. 触发条件（condition_expr）表述不准确，可能导致误触发或漏触发
3. 执行动作（action）表述模糊，系统无法明确执行
4. 来源引用不准确，需要更换为更可靠的来源
5. 规则与其他已通过规则存在逻辑冲突

---

## 八、哪些规则应该拒绝（rejected）

出现以下任一情况，标记为 `rejected`：

1. `agronomic_validity_score <= 2`：农学上存在明显错误
2. `risk_control_score <= 2`：约束无效，可能导致系统给出危险建议
3. 规则内容存在误导农民的风险
4. 来源完全无法核实（`source_reliability_score = 1`）
5. 规则适用范围极度有限，不适合作为通用规则

---

## 九、当前待审核规则清单

### rule_items（15 条）

| rule_id | risk_level | priority | 类别 |
| --- | --- | --- | --- |
| R001 | high | 1 | 施肥管理 |
| R002 | high | 1 | 施肥管理 |
| R003 | high | 1 | 遥感/模型管理 |
| R004 | high | 1 | 病虫草害管理 |
| R005 | high | 1 | 水分管理/高温 |
| R006 | low | 2 | 水分管理/晒田 |
| R007 | medium | 2 | 农药使用管理 |
| R008 | high | 1 | 模型决策管理 |
| R009 | high | 1 | 缺失信息/处方管理 |
| R010 | low | 2 | 水分管理/浅水 |
| R011 | high | 1 | 施肥管理/总量 |
| R012 | medium | 2 | 病虫草害/纹枯病 |
| R013 | medium | 2 | 病虫草害/稻飞虱 |
| R014 | high | 1 | 施肥管理/高产品种 |
| R015 | high | 1 | 遥感/变量施肥 |

### risk_boundaries（10 条）

| boundary_id | 参数类型 | upper_safe | unit |
| --- | --- | --- | --- |
| RB001 | 追肥量上限 | 8.0 | kg纯N/亩 |
| RB002 | 全季氮肥上限 | 18.0 | kg纯N/亩 |
| RB003 | NDVI指标精度 | — | — |
| RB004 | 模型预测偏差容忍度 | 10.0 | % |
| RB005 | 农药施用安全期 | — | — |
| RB006 | 高温阈值 | 35.0 | 摄氏度 |
| RB007 | 拔节期茎秆强度 | — | — |
| RB008 | 土壤数据缺失 | — | — |
| RB009 | 高产品种施肥方式 | — | — |
| RB010 | 单一数据源限制 | — | — |

---

## 十、审核完成后：运行 build_curated_rules_v2.py

专家完成审核并保存 Excel 文件后，运行以下命令生成 curated v2 正式规则：

```bash
.venv\Scripts\python.exe scripts\build_curated_rules_v2.py
```

脚本会自动：

1. 读取 `expert_review_rule_items_v1.xlsx` 和 `expert_review_risk_boundaries_v1.xlsx`
2. 筛选 `review_status = approved` 且 `approved_for_v2 = yes` 的记录
3. 将通过记录的 `data_status` 更新为 `curated_v2`
4. 写入 `data/curated/curated_rule_items_v2.xlsx` 和 `data/curated/curated_risk_boundaries_v2.xlsx`
5. 生成审核报告 `results/reports/curated_rules_v2_build_report_20260521.md`

如果没有任何 approved 记录，脚本会输出说明并跳过写入，不会覆盖任何现有文件。

---

## 十一、生成 curated v2 后：重新跑 rule_aware_eval

curated v2 生成后，需要更新系统使用的规则文件路径，然后重新运行评测：

**步骤 1**：确认 curated v2 文件已生成

```
data/curated/curated_rule_items_v2.xlsx
data/curated/curated_risk_boundaries_v2.xlsx
```

**步骤 2**：更新系统规则文件路径

检查 `src/rice_agent/rag/rule_aware_answerer.py` 中的规则文件路径配置，将 `curated_v1` 路径替换为 `curated_v2`。

**步骤 3**：重新运行 rule_aware_rag 评测

```bash
.venv\Scripts\python.exe scripts\run_rule_aware_eval.py \
  --qa_file tests/qa_test_set_v2_100_fixed_v2_1.xlsx \
  --output_dir results/eval_results \
  --output_name rule_aware_eval_v2_100_curated_v2_YYYYMMDD.xlsx
```

**步骤 4**：重新生成四模式对比报告

```bash
.venv\Scripts\python.exe scripts\analyze_four_mode_compare.py \
  --rag-compare results/eval_results/rag_compare_v2_100_fixed_v2_1_20260521.xlsx \
  --rule-aware results/eval_results/rule_aware_eval_v2_100_curated_v2_YYYYMMDD.xlsx \
  --output-xlsx results/eval_results/four_mode_compare_v2_100_curated_v2_YYYYMMDD.xlsx \
  --output-md results/eval_results/four_mode_compare_v2_100_curated_v2_report_YYYYMMDD.md
```

---

## 十二、注意事项

1. **不要修改只读字段**：`rule_id`、`boundary_id`、`condition_expr`、`action`、`source`、`data_status` 等字段为只读，修改建议写入 `suggested_revision`，不要直接修改原始字段。

2. **每条记录独立审核**：不要因为某类规则整体合理就批量 approved，每条规则的阈值和条件需要单独核实。

3. **revise 记录需要二次审核**：标记为 `revise` 的记录，项目团队修改后会重新提交，需要再次审核。

4. **curated v2 不等于生产就绪**：即使生成了 curated v2，系统仍处于研究验证阶段，不能直接用于实际农业生产决策，需要经过更大规模的田间验证。

5. **审核文件备份**：填写完成后请保存一份备份，避免文件损坏导致审核结果丢失。
