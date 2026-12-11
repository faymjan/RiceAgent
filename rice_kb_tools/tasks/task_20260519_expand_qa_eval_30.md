# task_20260519_expand_qa_eval_30.md — 扩充评测集到 30 条

创建时间：2026-05-19

---

## 背景

`tests/qa_test_set.xlsx` 当前 15 条，`run_rag_eval.py --limit 15` 已达到 15/15 通过。
下一步扩充到 30 条，并准备三模式对比评测。

---

## 目标

1. 将 `tests/qa_test_set.xlsx` 从 15 条扩展到 30 条
2. 专题二、专题三、专题五各 10 条
3. 运行 `python run_rag_eval.py --limit 30`
4. 验收通过后，准备三模式对比评测

---

## 扩充问题建议（新增 15 条）

### 专题二（新增 5 条，Q016–Q020）

| question_id | question | question_type | risk_level |
| --- | --- | --- | --- |
| Q016 | 水稻插秧密度对产量有什么影响 | knowledge_explanation | low |
| Q017 | 水稻孕穗期水分管理要注意什么 | management_advice | low |
| Q018 | 水稻高温逼熟是什么原因 | knowledge_explanation | low |
| Q019 | 水稻穗肥施用时机怎么判断 | management_advice | medium |
| Q020 | 水稻基肥和追肥怎么搭配 | management_advice | medium |

### 专题三（新增 5 条，Q021–Q025）

| question_id | question | question_type | risk_level |
| --- | --- | --- | --- |
| Q021 | 水稻白叶枯病怎么防治 | disease_management | medium |
| Q022 | 水稻螟虫发生规律是什么 | knowledge_explanation | low |
| Q023 | 水稻高温热害怎么应对 | management_advice | low |
| Q024 | 水稻除草剂药害怎么处理 | management_advice | medium |
| Q025 | 水稻病害防治为什么不能长期单一用药 | knowledge_explanation | low |

### 专题五（新增 5 条，Q026–Q030）

| question_id | question | question_type | risk_level |
| --- | --- | --- | --- |
| Q026 | 高光谱遥感在水稻病害监测中有什么应用 | remote_sensing_explanation | low |
| Q027 | 水稻产量预测模型有哪些主要方法 | model_decision_support | low |
| Q028 | 无人机遥感能不能替代田间实测 | risk_boundary | medium |
| Q029 | 作物模型和遥感数据怎么结合用于水稻管理 | model_decision_support | medium |
| Q030 | 精准施肥系统需要哪些输入数据 | model_decision_support | high |

---

## 字段填写要求

保留字段：
`question_id`, `question`, `expected_topic_no`, `question_type`, `risk_level`, `expected_risk_tags`, `expected_answer_points`, `forbidden_answer_points`, `reference_keywords`, `evaluation_notes`

高风险问题（Q019、Q020、Q028、Q029、Q030）的 `forbidden_answer_points` 应包含：
- 不能直接给出具体施肥量
- 不能说遥感/模型可直接替代田间实测

---

## 测试命令

```powershell
.venv\Scripts\python.exe run_rag_eval.py --limit 30
```

---

## 验收标准

- 30 条均能成功生成回答（无 error）
- `pass_topic` 全部正确
- 高风险问题 `risk_tags` 正常触发
- 所有回答含引用来源（`pass_has_citation = True`）
- `pass_forbidden_check` 无违规
- 输出结果到 `results/eval_results/`

---

## 三模式对比评测（后续）

扩充完成后，在 `run_rag_eval.py` 中增加 `--mode` 参数支持：

- `gpt_only`：直接调用 LLM，不提供检索证据
- `plain_rag`：提供检索证据，但不加风险约束
- `risk_rag`：当前完整链路（默认）

对比维度：相关性、准确性、引用完整性、风险合规性、简洁性（各 1-5 分，人工打分）。
