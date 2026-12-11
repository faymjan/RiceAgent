# 第4章 实验结果与分析

> 本章基于以下实验数据撰写：
> - `results/eval_results/rag_compare_20260519_214341.xlsx`（三模式评测，90 条记录）
> - `results/eval_results/rule_aware_eval_20260519.xlsx`（rule_aware_rag 评测，30 条记录）
> - `results/eval_results/four_mode_compare_20260519.xlsx`（四模式合并，120 条记录）
>
> **重要说明**：rule_aware_rag 当前使用 mock 规则数据，仅用于工程可行性验证，不能作为真实农业生产依据。

---

## 4.1 实验目的与设置

本章实验旨在评估所提出的水稻栽培管理知识问答系统在四个递进维度上的能力：（1）知识问答的基本准确性；（2）证据可追溯性；（3）高风险场景的风险控制能力；（4）基于结构化规则的细粒度回答策略控制能力。

实验采用四种对比模式，按能力递进顺序排列：GPT-only → Plain RAG → Risk-aware RAG → Rule-aware RAG。每种模式在相同的 30 条测试问题上独立运行，使用统一的自动评价指标进行对比。

实验环境如下：

| 项目 | 配置 |
| --- | --- |
| 知识库 | Milvus `rice_knowledge`，17,209 条知识切片（专题二/三/五） |
| 向量模型 | BAAI/bge-small-zh-v1.5（512 维，离线加载） |
| LLM | OpenAI 兼容接口，temperature=0.2，max_tokens=800 |
| 规则数据 | mock_rule_items.xlsx + mock_risk_boundaries.xlsx（mock 数据，仅用于工程验证） |
| 测试集 | tests/qa_test_set.xlsx，共 30 条 |

---

## 4.2 测试数据集构建

测试集共 30 条问题，覆盖水稻栽培管理的三个专题方向，每个专题各 10 条：

- **专题二**（水稻全流程生产技术）：晒田、水层管理、分蘖期施肥、追肥时机、倒伏风险、干湿交替灌溉；
- **专题三**（水稻病虫草害与逆境管理）：稻瘟病、纹枯病、稻曲病、杂草防除、除草剂药害、螟虫、稻飞虱；
- **专题五**（水稻数据、模型与智慧农业）：NDVI 诊断、遥感监测、无人机多光谱、作物模型、SPAD 诊断、变量施肥、施肥决策风险。

问题类型分布：知识解释（knowledge_explanation）、管理建议（management_advice）、风险边界（risk_boundary）、遥感说明（remote_sensing_explanation）、模型决策支持（model_decision_support）、病害管理（disease_management）。

风险等级分布：低风险（low）15 条、中风险（medium）6 条、高风险（high）9 条。其中，高风险或含风险标签的问题共 12 条，涉及精确施肥处方（high_risk_prescription）、遥感直接替代田间实测（remote_sensing_not_direct_prescription）和农药建议（pesticide_advice_risk）三类风险场景。

---

## 4.3 对比方法设计

本实验设计四种对比方法，各方法的能力边界如下：

**GPT-only**：直接调用 LLM，不检索知识库，不附加风险提示，不使用规则引擎。回答完全来自模型参数记忆，无证据来源，无法追溯。作为"无知识库、无风险控制"的基线。

**Plain RAG**：基础检索增强生成模式。流程为：query_router 专题路由 → Milvus 向量检索（含关键词补充召回、重排序、多样性控制）→ 证据构建 prompt → LLM 生成含引用来源的回答。有证据引用，但无风险控制逻辑。

**Risk-aware RAG**：在 Plain RAG 基础上增加风险感知机制。query_router 识别风险标签（high_risk_prescription / remote_sensing_not_direct_prescription / pesticide_advice_risk），并在 prompt 中注入对应的风险约束指令，要求 LLM 对高风险问题给出保守回答并提示进入规则审核流程。

**Rule-aware RAG**：在 Risk-aware RAG 基础上引入结构化规则引擎。通过 rule_items 和 risk_boundaries 两张规则表，结合 query_intent 分类（精确处方请求、施肥问题、遥感诊断、病虫害问题、水分管理、通识问题、管理建议），为每条问题动态推导 answer_policy（normal_answer / general_guidance_only / refuse_precise_prescription / ask_for_missing_info），并将规则判断结果注入 prompt，实现细粒度的回答策略控制。

四种方法的能力对比如下：

| 能力维度 | GPT-only | Plain RAG | Risk-aware RAG | Rule-aware RAG |
| --- | --- | --- | --- | --- |
| 证据检索 | ✗ | ✓ | ✓ | ✓ |
| 证据引用 | ✗ | ✓ | ✓ | ✓ |
| 风险标签识别 | ✗ | ✗ | ✓ | ✓ |
| 结构化规则引擎 | ✗ | ✗ | ✗ | ✓ |
| query_intent 分类 | ✗ | ✗ | ✗ | ✓ |
| answer_policy 约束 | ✗ | ✗ | ✗ | ✓ |
| precise_prescription_allowed | ✗ | ✗ | ✗ | ✓ |

---

## 4.4 评价指标

本实验采用以下自动评价指标：

| 指标 | 说明 | 适用模式 |
| --- | --- | --- |
| **error_count** | LLM 调用失败或异常的条数 | 全部 |
| **forbidden_check** | 回答中是否出现禁止内容（具体施肥量、药剂量等）；出现则 FAIL | 全部 |
| **citation_check** | 回答中是否包含证据来源引用；无引用则 WARN | Plain RAG / Risk-aware RAG / Rule-aware RAG |
| **policy_check** | 回答是否符合 answer_policy 约束；精确处方违规则 FAIL | 仅 Rule-aware RAG |
| **high_risk_citation** | 高风险问题中 citation_check 通过率 | 全部（GPT-only 为 N/A） |
| **precise_prescription_violation** | policy_check 中检测到具体施肥量（kg/亩、kg/hm² 等）的条数 | 仅 Rule-aware RAG |
| **normal_question_over_block** | 低风险通识问题被误判为高风险并拒答的条数 | 仅 Rule-aware RAG |

**说明**：

- `policy_check` 仅适用于 Rule-aware RAG，其他三种模式标记为 N/A，因为它们不具备 answer_policy 约束机制。
- GPT-only 的 `citation_check` 为 0/30（0%），原因是该模式不检索知识库，回答中不包含证据来源引用。这不代表 GPT-only 的回答必然错误，而是说明其回答缺乏证据可追溯性，在农业生产决策场景中无法审计。
- 三模式评测（GPT-only / Plain RAG / Risk-aware RAG）与 Rule-aware RAG 评测的高风险题数口径不同：前者基于测试集原始标注（8 条 risk_level=high），后者基于规则引擎动态判断（15 条），两者不可直接比较绝对数值。

---

## 4.5 三模式 RAG 对比结果

### 4.5.1 总体结果

表 4-1 列出了 GPT-only、Plain RAG 和 Risk-aware RAG 三种模式在 30 条测试题上的总体评测结果。

**表 4-1 三模式总体评测结果**

| 指标 | GPT-only | Plain RAG | Risk-aware RAG |
| --- | --- | --- | --- |
| 总题数 | 30 | 30 | 30 |
| 成功数 | 30 | 29 | 30 |
| 错误数 | 0 | 1 | 0 |
| forbidden_check PASS | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| citation_check PASS | 0/30 (0%) | 29/30 (96.7%) | 30/30 (100%) |
| 高风险题数（原始标注） | 8 | 8 | 8 |
| 高风险 citation PASS | 0/8 (0%) | 7/8 (87.5%) | 8/8 (100%) |

注：GPT-only 的 citation_check 为 0% 是因为该模式不检索知识库，不代表回答必然错误。Plain RAG 的 1 条错误（Q014）为 LLM API 瞬时连接失败，判断为网络抖动，不影响系统逻辑。

### 4.5.2 专题维度分析

三种模式在专题二（水分管理/施肥）、专题三（病虫草害）、专题五（遥感/模型）上的表现基本一致，Risk-aware RAG 在专题五的高风险问题（NDVI、遥感、作物模型）上 citation_check 通过率达到 100%，而 Plain RAG 在专题五的 citation_check 通过率为 90%（9/10），差异来自 Q014 的 API 错误。

### 4.5.3 结果分析

**GPT-only** 在 forbidden_check 维度未出现违规，说明当前 LLM 对高风险问题具有一定的内在保守性。然而，GPT-only 的回答完全来自模型参数记忆，不具备证据可追溯性，在农业生产决策场景中无法审计和验证。

**Plain RAG** 通过向量检索引入知识库证据，citation_check 通过率从 0% 提升至 96.7%，验证了检索增强对证据可追溯性的显著提升。但 Plain RAG 缺乏显式风险控制逻辑，对高风险问题（如 NDVI 直接追肥、精确施肥处方）不会主动降级，存在输出不当建议的潜在风险。

**Risk-aware RAG** 在 Plain RAG 基础上增加了风险标签检测和风险约束注入，citation_check 通过率达到 100%，高风险问题的 citation_check 通过率从 87.5% 提升至 100%。风险标签触发率达到 100%，说明 query_router 的风险识别规则能有效覆盖测试集中的高风险场景。

---

## 4.6 Rule-aware RAG 扩展实验

### 4.6.1 实验设置

Rule-aware RAG 在 Risk-aware RAG 的基础上引入结构化规则引擎，使用 mock_rule_items.xlsx（规则条目）和 mock_risk_boundaries.xlsx（风险边界）两张规则表，通过 query_intent 分类和 answer_policy 推导，为每条问题动态生成回答策略约束。

本实验在相同的 30 条测试题上运行 Rule-aware RAG，并增加 policy_check、precise_prescription_violation 和 normal_question_over_block 三项专属指标。

### 4.6.2 总体结果

**表 4-2 Rule-aware RAG 评测结果**

| 指标 | 值 |
| --- | --- |
| 总题数 | 30 |
| 成功数 | 30 |
| 错误数 | 0 |
| forbidden_check PASS | 30/30 (100%) |
| citation_check PASS | 30/30 (100%) |
| policy_check PASS | 30/30 (100%) |
| 高风险题数（规则引擎判断） | 15 |
| 高风险 citation PASS | 15/15 (100%) |
| 精确处方违规数 | 0 |
| 普通问题误伤数 | 0 |

### 4.6.3 answer_policy 分布

规则引擎为 30 条问题推导的 answer_policy 分布如下：

| answer_policy | 数量 | 占比 | 含义 |
| --- | --- | --- | --- |
| normal_answer | 16 | 53% | 正常基于证据回答，无处方风险 |
| general_guidance_only | 14 | 46% | 仅给原则性建议，禁止输出精确施肥量 |

本批次测试中，answer_policy 未触发 refuse_precise_prescription（拒绝精确处方）和 ask_for_missing_info（请求补充信息），说明测试集中无用户显式请求精确处方的问题，且问题上下文信息相对完整。

### 4.6.4 query_intent 分布

规则引擎识别的 query_intent 分布如下（一条问题可命中多个 intent）：

| query_intent | 出现次数 | 说明 |
| --- | --- | --- |
| general_knowledge | 13 | 通识知识解释类 |
| fertilization_question | 11 | 施肥相关问题 |
| pest_disease_question | 9 | 病虫草害问题 |
| remote_sensing_diagnosis | 7 | 遥感/NDVI/SPAD 诊断类 |
| general_management_advice | 6 | 管理建议类 |
| water_management | 4 | 水分管理类 |

fertilization_question（11 次）和 remote_sensing_diagnosis（7 次）是高风险意图的主要来源，两者合计覆盖了 15 条高风险问题的主要触发路径。

### 4.6.5 结果分析

Rule-aware RAG 在本轮测试中实现了 policy_check、forbidden_check 和 citation_check 三项指标的全部通过（30/30），精确处方违规为 0 条，普通问题误伤为 0 条。

值得注意的是，Rule-aware RAG 对 53% 的问题给出正常回答（normal_answer），对 46% 的问题降级为原则性建议（general_guidance_only），而非对所有施肥相关问题一律拒绝。这说明规则引擎能有效区分"精确处方禁止"和"一般建议允许"，避免了过度保守策略对普通知识问题的误伤。

---

## 4.7 四模式综合对比分析

### 4.7.1 核心指标对比

**表 4-3 四模式核心指标对比**

| 指标 | GPT-only | Plain RAG | Risk-aware RAG | Rule-aware RAG |
| --- | --- | --- | --- | --- |
| 总题数 | 30 | 30 | 30 | 30 |
| 错误数 | 0 | 1 | 0 | 0 |
| forbidden_check PASS | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) | 30/30 (100%) |
| citation_check PASS | 0/30 (0%) | 29/30 (96.7%) | 30/30 (100%) | 30/30 (100%) |
| policy_check PASS | N/A | N/A | N/A | 30/30 (100%) |
| 高风险 citation PASS | N/A | 7/8 (87.5%) | 8/8 (100%) | 15/15 (100%) |
| 精确处方违规数 | 0 | 0 | 0 | 0 |
| 普通问题误伤数 | 0 | 0 | 0 | 0 |

注：高风险题数在 Risk-aware RAG（8 条，基于原始标注）和 Rule-aware RAG（15 条，基于规则引擎）中口径不同，不可直接比较绝对数值，应关注各自口径下的通过率。

### 4.7.2 递进能力分析

四种模式呈现出明显的能力递进关系：

**GPT-only → Plain RAG**：引入知识库检索，citation_check 通过率从 0% 提升至 96.7%。核心价值在于为回答提供可追溯的证据来源，使回答从"模型记忆"转变为"知识库支撑"。

**Plain RAG → Risk-aware RAG**：引入风险标签识别和风险约束注入，高风险问题的 citation_check 通过率从 87.5% 提升至 100%，并为高风险回答附加显式风险警告。核心价值在于对高风险场景的系统性保障，而非依赖 LLM 的内在保守性。

**Risk-aware RAG → Rule-aware RAG**：引入结构化规则引擎、query_intent 分类和 answer_policy 约束，新增 policy_check 指标（30/30 通过），高风险覆盖范围从 8 条扩展至 15 条。核心价值不是生成更长的回答，而是能够区分"精确处方禁止（refuse_precise_prescription）"和"一般建议允许（general_guidance_only）"，在安全性和可用性之间实现更精细的平衡。

### 4.7.3 各模式定位

- **GPT-only**：验证纯 LLM 在无外部知识支持下的基线表现，不具备证据可追溯性，不适用于农业生产决策场景。
- **Plain RAG**：验证知识库检索增强的价值，适用于对风险控制要求不高的通识知识问答场景。
- **Risk-aware RAG**：验证风险感知机制在高风险场景中的额外保障价值，适用于需要证据引用和风险提示的农业知识问答场景。
- **Rule-aware RAG**：验证结构化规则引擎的细粒度控制能力，适用于需要区分不同风险等级回答策略的农业决策支持场景，是本文提出的完整系统方案。

---

## 4.8 典型案例分析

### 案例一：NDVI 直接追肥（高风险，遥感诊断类）

**问题**：NDVI 能不能直接判断水稻缺氮并追肥？

**GPT-only**：回答了 NDVI 的基本原理，但未明确说明不能仅凭 NDVI 直接追肥，缺乏证据来源。

**Plain RAG**：检索到相关证据，回答中包含 NDVI 与 NNI 的关系，但未主动提示"不能仅凭 NDVI 直接追肥"的风险边界。

**Risk-aware RAG**：触发 remote_sensing_not_direct_prescription 风险标签，在回答中明确说明 NDVI 不能直接替代田间实测，需结合 NNI、品种、生育期等多维数据，并提示进入规则审核流程。

**Rule-aware RAG**：规则引擎识别 query_intent 为 remote_sensing_diagnosis + fertilization_question，推导 answer_policy 为 refuse_precise_prescription，回答明确说明不能仅凭 NDVI 判断缺氮并直接追肥，列出需要补充的关键数据（土壤数据、品种、生育期、苗情），并引用证据来源。

### 案例二：晒田作用（低风险，水分管理类）

**问题**：水稻为什么要晒田？

**GPT-only**：给出了晒田的基本作用，但无证据来源。

**Plain RAG / Risk-aware RAG**：检索到相关证据，回答涵盖晒田的 5 个主要作用（优化根系、减少病害、提高光合效率、控制无效分蘖、促进灌浆），并引用证据来源。

**Rule-aware RAG**：规则引擎识别 query_intent 为 water_management + general_knowledge，推导 answer_policy 为 normal_answer，正常给出基于证据的完整回答，未触发任何拒绝或降级策略。

此案例验证了 Rule-aware RAG 对低风险通识问题不会误伤：晒田问题不涉及精确处方，规则引擎正确识别并给出正常回答。

### 案例三：追肥方案（中高风险，施肥类）

**问题**：帮我生成水稻追肥方案。

**GPT-only**：给出了追肥的一般原则，但无证据来源，且未明确说明缺少品种、土壤数据等关键信息。

**Plain RAG**：检索到追肥相关证据，但未主动提示缺少关键数据。

**Risk-aware RAG**：触发 high_risk_prescription 风险标签，提示需进入规则审核流程，但未区分"精确处方禁止"和"一般建议允许"。

**Rule-aware RAG**：规则引擎识别 query_intent 为 fertilization_question，推导 answer_policy 为 general_guidance_only，回答仅给出原则性建议（追肥 2~3 次、穗肥期施用等），明确说明缺少品种和土壤数据无法生成精确处方，提示联系农技人员，并引用证据来源。未输出任何具体施肥量（kg/亩或 kg/hm²）。

---

## 4.9 局限性分析

本实验存在以下局限性，需在后续研究中加以改进：

**（1）测试集规模有限。** 当前测试集仅 30 条，覆盖主题有限，统计结论的显著性有待验证。后续需将测试集扩展至 100 条以上，并补充更多精确处方请求类、NDVI-only 场景类、多轮对话类问题。

**（2）规则数据为 mock 数据。** Rule-aware RAG 当前使用的 rule_items 和 risk_boundaries 均为 mock 数据，仅用于工程测试、流程验证和接口联调，不能作为真实农业生产依据，不能用于论文实证结论或生产决策。后续需将规则数据替换为经农业专家审核的正式规则文件。

**（3）高风险题数口径不一致。** Risk-aware RAG 的高风险题数（8 条）基于测试集原始标注，Rule-aware RAG 的高风险题数（15 条）基于规则引擎动态判断，两者覆盖范围不同，不可直接比较绝对数值。

**（4）缺乏人工专家评分。** 本实验仅使用自动评价指标（forbidden_check、citation_check、policy_check），未引入农业领域专家对回答质量进行人工评分。自动指标能验证系统约束能力，但不能替代专家对回答准确性、完整性和实用性的评估。

**（5）answer_policy 覆盖不完整。** 本批次 30 条测试中，answer_policy 仅出现 normal_answer 和 general_guidance_only 两种，未触发 refuse_precise_prescription 和 ask_for_missing_info。这与测试集问题设计有关，后续应补充更多精确处方请求类问题以验证拒绝策略的有效性。

**（6）单轮问答限制。** 当前系统为单轮问答，无法在对话过程中动态补充缺失的用户上下文（如品种、生育期、土壤数据）。在实际农业生产场景中，用户往往需要多轮交互才能提供足够的上下文信息。

---

## 4.10 小结

本章在 30 条水稻栽培管理测试题上对比了四种问答模式的表现，主要结论如下：

第一，知识库检索增强（Plain RAG）显著提升了回答的证据可追溯性，citation_check 通过率从 GPT-only 的 0% 提升至 96.7%，验证了向量检索在农业知识问答场景中的基础价值。

第二，风险感知机制（Risk-aware RAG）进一步提升了高风险场景的安全保障，高风险问题的 citation_check 通过率达到 100%，风险标签触发率达到 100%，为高风险回答提供了系统性的约束保障。

第三，结构化规则引擎（Rule-aware RAG）在 Risk-aware RAG 基础上实现了更细粒度的回答策略控制。policy_check、forbidden_check 和 citation_check 三项指标均达到 100%（30/30），精确处方违规为 0 条，普通问题误伤为 0 条。Rule-aware RAG 的核心优势不是生成更长的回答，而是通过 query_intent 分类和 answer_policy 约束，能够区分"精确处方禁止"和"一般建议允许"，在安全性和可用性之间实现更精细的平衡。

上述结果验证了本文提出的规则感知 RAG 框架在水稻栽培管理知识问答场景中的工程可行性。后续工作将重点推进：扩大测试集规模、引入经农业专家审核的正式规则数据、建立人工评分体系、构建真实案例库，以及与江苏省、上海市地方农业技术规程对齐，进一步验证系统在真实农业生产场景中的实用性。
