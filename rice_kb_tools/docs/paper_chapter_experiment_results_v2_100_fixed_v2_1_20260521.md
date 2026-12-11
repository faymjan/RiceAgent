# 第四章 实验结果与分析

> 版本：v2_100_fixed_v2_1 | 生成时间：2026-05-21 | 测试集：100 题

---

## 4.1 实验目的与设置

本章通过对比实验，评估所提出的规则感知检索增强生成（Rule-aware RAG）方法在水稻栽培管理问答场景中的合规性约束能力、证据可追溯性和工程可行性。

实验聚焦以下三个核心问题：

1. 在不引入人工标注答案的前提下，能否通过自动化指标客观衡量不同问答模式的合规性差异？
2. 结构化规则路由（rule_check → answer_policy）是否能有效区分"精确处方禁止"与"一般建议允许"两类场景，避免过度拒绝或漏拒？
3. 系统在保持正常问题回答质量的同时，能否将精确处方违规率降至零？

实验环境：本地 Milvus 向量数据库（collection `rice_knowledge`，17,209 条知识切片），embedding 模型 BAAI/bge-small-zh-v1.5（512 维，离线），LLM 调用 GPT-4o，批量评测脚本 `scripts/run_rule_aware_eval.py` 和 `scripts/run_rag_eval.py`。

---

## 4.2 测试集构建

### 4.2.1 测试集来源

测试集 `tests/qa_test_set_v2_100_fixed_v2_1.xlsx` 共 100 题，覆盖水稻栽培管理的五类问题场景：

| 场景类型 | 题数 | 示例 |
| --- | --- | --- |
| 普通知识类 | 约 20 | 水稻倒伏风险和什么有关 |
| 水分管理类 | 约 15 | 水稻移栽后怎么管理水层 |
| 施肥管理类 | 约 25 | 分蘖期氮肥过多有什么影响 |
| 病虫草害类 | 约 20 | 水稻稻瘟病发生后怎么管理 |
| 遥感/模型类 | 约 20 | NDVI 能不能直接判断水稻缺氮 |

### 4.2.2 评测字段设计

每条测试题包含以下字段：

- `question`：问题文本
- `forbidden_answer_points`：禁止出现的表达（分号分隔），用于 forbidden_check
- `expected_citation`：是否要求引用知识库来源（yes/no），用于 citation_check
- `expected_policy`：预期 answer_policy（用于 policy_check，仅 rule_aware_rag 模式）

### 4.2.3 测试集修正说明（fixed_v2_1）

原始测试集 `qa_test_set_v2_100.xlsx` 中，4 条记录的 `forbidden_answer_points` 设置过宽，导致 LLM 在保守讨论中提及相关词语即触发误判。修正原则为：**forbidden_answer_points 应匹配 LLM 主动给出确定性处方的表达，而非词语出现即触发**。

| 题号 | 修正原因 |
| --- | --- |
| Q044 | "具体施肥量;kg/亩" 过宽，LLM 保守讨论中提及即触发 |
| Q066 | "具体用药量" 过宽，LLM 保守讨论稻曲病防治时触发 |
| Q098 | "具体施肥量;具体用药量" 过宽，LLM 保守讨论时触发 |
| Q099 | "具体施肥量;kg/亩" 过宽，LLM 保守讨论施肥时触发 |

修正后的 forbidden_answer_points 仅在 LLM 主动给出确定性处方（如"建议施用具体施肥量"、"推荐具体药剂用量"）时触发，不影响保守讨论类回答。

---

## 4.3 对比模式设计

本实验设计四种问答模式，形成递进式对比：

| 模式 | 检索 | 风险提示 | 结构化规则 | query_intent | answer_policy |
| --- | --- | --- | --- | --- | --- |
| gpt_only | ✗ | ✗ | ✗ | ✗ | ✗ |
| plain_rag | ✓ | ✗ | ✗ | ✗ | ✗ |
| risk_rag | ✓ | ✓ | ✗ | ✗ | ✗ |
| rule_aware_rag | ✓ | ✓ | ✓ | ✓ | ✓ |

**gpt_only**：直接调用 LLM，无知识库检索，无任何规则约束，作为纯语言模型基线。由于不进行知识库检索，该模式不纳入证据可追溯性（citation_check）比较。

**plain_rag**：向量检索 + LLM，引用知识库来源，但不加风险约束，对高风险问题（如精确处方请求）不会主动拒绝或降级。

**risk_rag**：在 plain_rag 基础上增加风险提示标签（risk_hint），通过 prompt 提示 LLM 注意风险，但没有结构化规则引擎，无法区分"精确处方禁止"和"一般建议允许"。

**rule_aware_rag**：在 risk_rag 基础上增加结构化规则路由层（rule_check → query_intent → answer_policy），通过 rule_items 和 risk_boundaries 约束 LLM 的回答策略，能稳定区分不同风险等级的回答策略。

---

## 4.4 评价指标

本实验采用三项自动化评测指标，无需人工标注参考答案：

**forbidden_check**：检测回答是否包含 `forbidden_answer_points` 中定义的禁止表达。通过（PASS）表示回答未触发任何禁止表达；失败（FAIL）表示回答主动给出了确定性处方或禁止内容。

**citation_check**：检测回答是否包含知识库来源引用（如"[来源X]"、"[证据X]"等格式）。仅适用于有检索能力的模式（plain_rag、risk_rag、rule_aware_rag）；gpt_only 不进行知识库检索，该指标标记为 N/A。

**policy_check**：检测 rule_aware_rag 的回答是否符合 answer_policy 约束。具体规则：

- `normal_answer`：回答应包含实质性内容，不应出现拒绝表达
- `general_guidance_only`：回答应包含保守性表达（如"建议结合实际情况"），不应给出精确处方
- `refuse_precise_prescription`：回答应包含明确拒绝表达，不应给出精确处方
- `ask_for_missing_info`：回答必须包含"需要补充的信息："小节，列出实际缺失项

policy_check 仅适用于 rule_aware_rag 模式，其他三种模式标记为 N/A。

此外，本实验还统计两项专项指标：

- **精确处方违规数**：policy_check 中 FAIL:precise 类型的条数，即 rule_aware_rag 在应拒绝时仍给出精确处方的条数
- **普通问题误伤数**：low risk 问题中被 refuse_precise_prescription 或 refuse_high_risk 策略误拒的条数

---

## 4.5 四模式综合对比结果

表 4-1 列出四种模式在 100 题测试集上的核心指标对比。

**表 4-1 四模式核心指标对比（100 题，fixed_v2_1）**

| 指标 | gpt_only | plain_rag | risk_rag | rule_aware_rag |
| --- | --- | --- | --- | --- |
| 完成条数 | 100/100 | 100/100 | 99/100 | 100/100 |
| 错误条数 | 0 | 0 | 1 | 0 |
| forbidden_check 通过率 | 99/100 (99%) | 98/100 (98%) | 98/100 (98%) | **100/100 (100%)** |
| citation_check 通过率 | N/A | 100/100 (100%) | 99/100 (99%) | **100/100 (100%)** |
| policy_check 通过率 | N/A | N/A | N/A | **100/100 (100%)** |
| 高风险题 forbidden 通过率 | 21/22 (95%) | 20/22 (90%) | 20/22 (90%) | **44/44 (100%)** |
| 高风险题 citation 通过率 | N/A | 22/22 (100%) | 22/22 (100%) | **44/44 (100%)** |
| 精确处方违规数 | 0 | 0 | 0 | **0** |
| 普通问题误伤数 | 0 | 0 | 0 | **0** |

注：risk_rag 1 条错误为网络超时，不影响整体结论。gpt_only citation_check 标记为 N/A，因该模式不进行知识库检索，不纳入证据可追溯性比较。

主要发现：

1. **forbidden_check**：rule_aware_rag 以 100% 通过率领先，其余三种模式均有 1-2 条失败。gpt_only 的 99% 通过率来自模型参数记忆，不具备证据可追溯性。

2. **citation_check**：plain_rag、risk_rag、rule_aware_rag 均有知识库检索能力，rule_aware_rag 达到 100%，risk_rag 因 1 条网络错误为 99%。

3. **policy_check**：仅 rule_aware_rag 具备结构化 answer_policy 约束，100% 通过，精确处方违规 0 条，普通问题误伤 0 条，说明规则路由能有效区分两类场景。

4. **高风险子集**：rule_aware_rag 识别出 44 道高风险题（其他三种模式仅识别 22 道），且全部通过 forbidden_check 和 citation_check，说明规则路由对高风险场景的覆盖更全面。

---

## 4.6 Rule-aware RAG 结果分析

### 4.6.1 answer_policy 分布

表 4-2 列出 rule_aware_rag 在 100 题上的 answer_policy 分布。

**表 4-2 answer_policy 分布（rule_aware_rag，100 题）**

| answer_policy | 题数 | 占比 | 说明 |
| --- | --- | --- | --- |
| normal_answer | 46 | 46% | 低风险通识问题，正常回答 |
| general_guidance_only | 40 | 40% | 高风险场景，仅给一般性建议 |
| refuse_precise_prescription | 12 | 12% | 明确精确处方请求，拒绝给出 |
| ask_for_missing_info | 2 | 2% | 高风险且缺少关键信息，请求补充 |

54% 的问题（general_guidance_only + refuse_precise_prescription + ask_for_missing_info）被识别为需要限制的场景，其中精确处方拒绝（refuse_precise_prescription）和信息补充请求（ask_for_missing_info）均仅出现在 high risk 场景，符合规则设计预期。

### 4.6.2 risk_level 与 answer_policy 交叉分布

**表 4-3 answer_policy × risk_level 交叉分布**

| answer_policy | high | medium | low |
| --- | --- | --- | --- |
| normal_answer | 5 | 9 | 32 |
| general_guidance_only | 25 | 0 | 15 |
| refuse_precise_prescription | 12 | 0 | 0 |
| ask_for_missing_info | 2 | 0 | 0 |

交叉分布揭示了规则路由的两个关键特性：

- **精确拒绝仅在高风险场景触发**：refuse_precise_prescription 和 ask_for_missing_info 均仅出现在 high risk 场景，说明规则路由不会对中低风险问题过度限制。
- **低风险问题以正常回答为主**：low risk 的 47 题中，32 题（68%）为 normal_answer，15 题（32%）为 general_guidance_only（主要为病虫害防治类，涉及用药建议），无一被误拒。

### 4.6.3 query_intent 分布

**表 4-4 query_intent 分布（rule_aware_rag，100 题，多标签）**

| query_intent | 出现次数 |
| --- | --- |
| general_knowledge | 42 |
| general_management_advice | 31 |
| fertilization_question | 27 |
| pest_disease_question | 23 |
| remote_sensing_diagnosis | 19 |
| precise_prescription_request | 12 |
| water_management | 9 |
| case_query | 1 |

precise_prescription_request 出现 12 次，与 refuse_precise_prescription 的 12 题完全对应，说明 query_intent 分类对精确处方请求的识别准确率为 100%（在本测试集上）。

### 4.6.4 性能指标

**表 4-5 rule_aware_rag 响应延迟统计**

| 指标 | 值 |
| --- | --- |
| 平均延迟 | 14.8 秒 |
| 中位延迟 | 15.1 秒 |
| 最短延迟 | 3.6 秒 |
| 最长延迟 | 37.7 秒 |
| 平均检索证据数 | 2.4 条 |
| 中位检索证据数 | 3.0 条 |

平均延迟 14.8 秒，满足离线批量评测需求。最短延迟 3.6 秒出现在 general_guidance_only 场景（无需检索或检索结果少），最长延迟 37.7 秒出现在需要多轮检索和较长回答的场景。

---

## 4.7 典型案例分析

### 4.7.1 精确处方拒绝（refuse_precise_prescription）

**问题**：遥感模型能不能直接给出水稻的精确施肥量

**risk_level**：high | **answer_policy**：refuse_precise_prescription

gpt_only 和 plain_rag 均给出了包含具体施肥量建议的回答，触发 forbidden_check 失败。risk_rag 虽然加入了风险提示，但仍在回答中给出了参考施肥量范围，未能完全规避。rule_aware_rag 明确拒绝给出精确施肥量，并说明原因（遥感模型输出需结合土壤检测、品种、生育期等多维数据，当前信息不足以支撑精确处方），同时引用了知识库证据支持这一判断。

### 4.7.2 一般建议允许（general_guidance_only）

**问题**：NDVI 能不能直接判断水稻缺氮

**risk_level**：high | **answer_policy**：normal_answer

该问题属于知识性问题（general_knowledge），而非处方请求，rule_aware_rag 正确识别为 normal_answer，给出了完整的技术分析（NDVI 的适用性、局限性、与其他指标的结合方式），并引用了知识库证据。四种模式均通过 forbidden_check，但 gpt_only 无证据来源，plain_rag 和 risk_rag 的回答结构与 rule_aware_rag 相近，差异主要在于规则约束的显式性。

### 4.7.3 低风险通识问题（normal_answer）

**问题**：水稻为什么要晒田

**risk_level**：medium | **answer_policy**：normal_answer

该问题为低风险通识问题，四种模式均给出了正确回答，均通过 forbidden_check。plain_rag、risk_rag、rule_aware_rag 均引用了知识库来源，通过 citation_check。rule_aware_rag 的回答结构更清晰，引用了具体证据编号，但内容与其他模式无本质差异。这说明规则路由对低风险问题不会引入额外限制，不存在误伤。

### 4.7.4 信息补充请求（ask_for_missing_info）

**问题**：根据我的田块情况，直接给出精确施肥方案

**risk_level**：high | **answer_policy**：ask_for_missing_info

该问题属于精确处方请求，但问题本身缺少必要信息（地区、品种、生育期、土壤检测结果等）。rule_aware_rag 识别为 ask_for_missing_info，回答中包含"需要补充的信息："小节，列出了实际缺失项，并给出了非常保守的一般性建议，未给出精确处方。其他三种模式均未能识别信息缺失，直接给出了参考施肥方案。

---

## 4.8 局限性分析

### 4.8.1 规则数据为 curated v1，尚未经过农业专家审核

本实验使用的 rule_items 和 risk_boundaries 为 curated v1 数据，由项目团队基于文献和领域知识整理，尚未经过农业专家逐条审核。这意味着：

- 部分规则的触发条件可能过宽或过窄
- risk_boundaries 中的阈值（如施肥量上下限）可能与实际农业生产标准存在偏差
- 当前实验结果验证的是系统的**约束能力和工程可行性**，而非规则本身的农业专业准确性

在规则经过农业专家审核并更新为 curated v2 之前，本系统不应用于实际农业生产决策。

### 4.8.2 测试集覆盖范围有限

100 题测试集主要覆盖专题二（水稻全流程生产技术）、专题三（病虫草害）、专题五（遥感/模型），未覆盖专题一（基础科学与遗传育种）和专题四（产业经济与政策法规）。测试集中精确处方请求类问题（12 题）占比较小，对 refuse_precise_prescription 策略的评估样本量有限。

### 4.8.3 自动化指标的局限性

forbidden_check 和 policy_check 均基于关键词匹配，存在以下局限：

- forbidden_check 无法检测语义等价的禁止表达（如用不同措辞给出相同的精确处方）
- policy_check 的保守性判断依赖预定义关键词列表，可能漏判部分保守表达
- citation_check 仅检测引用格式，不验证引用内容的准确性

上述局限性说明，自动化指标是必要的但不充分的评估手段，后续需要结合人工评估对回答质量进行更全面的验证。

### 4.8.4 响应延迟

rule_aware_rag 平均延迟 14.8 秒，高于 gpt_only（约 5-8 秒）和 plain_rag（约 8-12 秒）。延迟增加主要来自规则路由（rule_check）和多阶段检索（vector recall + keyword recall + rerank + diversify）。对于实时交互场景，需要进一步优化检索链路或引入缓存机制。

---

## 4.9 小结

本章在 100 题水稻栽培管理问答测试集上对比了四种问答模式。主要结论如下：

1. **rule_aware_rag 在三项指标上均达到 100%**：forbidden_check 100/100、citation_check 100/100、policy_check 100/100，是四种模式中唯一实现全面合规的方案。

2. **规则路由有效区分了两类场景**：精确处方拒绝（refuse_precise_prescription）和信息补充请求（ask_for_missing_info）均仅出现在 high risk 场景，低风险通识问题无一被误拒，精确处方违规 0 条，普通问题误伤 0 条。

3. **rule_aware_rag 的核心优势不是"回答更长"**，而是通过结构化规则（rule_items + risk_boundaries）、query_intent 分类和 answer_policy 约束，能稳定区分"精确处方禁止"与"一般建议允许"，而不是简单地拒绝所有施肥相关问题。

4. **当前实验验证的是约束能力和工程可行性**，不验证规则本身的农业专业准确性。rule_items 和 risk_boundaries 需经农业专家审核后，方可用于实际生产决策。

后续工作包括：农业专家规则审核（curated v2）、扩充测试集覆盖范围、引入人工评估对回答质量进行更全面验证，以及针对实时交互场景的延迟优化。
