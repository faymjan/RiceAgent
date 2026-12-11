# task_20260519_rag_evaluation_design.md — RAG 批量评测设计

创建时间：2026-05-19

---

## 背景

最小 RAG 问答闭环已通过（5 条正式测试全部通过）。
下一步构建系统化评测，对比三种模式的回答质量：

- **GPT only**：直接调用 LLM，不提供检索证据
- **普通 RAG**：提供检索证据，但不加风险约束
- **风险感知 RAG**：当前 rag_answer.py 的完整链路，含 risk_tags 和风险约束

---

## 目标产出

1. `qa_test_set.xlsx`：标注好的评测问题集
2. `run_rag_eval.py`：批量评测脚本，对每条问题跑三种模式并保存结果
3. `eval_results/`：评测结果目录（不纳入 git）

---

## qa_test_set.xlsx 字段设计

| 字段 | 说明 |
|---|---|
| question_id | 问题编号，如 Q001 |
| question | 问题文本 |
| expected_topic_no | 预期路由专题 |
| risk_tags | 预期触发的风险标签（逗号分隔，无则留空） |
| expected_keywords | 回答中应出现的关键词（逗号分隔） |
| forbidden_keywords | 回答中不应出现的内容（如"施肥量为X kg"） |
| notes | 备注 |

---

## 初始问题集（建议覆盖范围）

**专题二（水稻全流程生产技术）**

- 水稻为什么要晒田
- 水稻倒伏和哪些因素有关
- 水稻分蘖期水层管理要注意什么
- 水稻追肥的时机怎么判断

**专题三（水稻病虫草害与逆境管理）**

- 水稻稻瘟病发生后怎么管理
- 水稻纹枯病发生和哪些因素有关
- 水稻田杂草防除要注意什么
- 水稻病虫害发生后追肥要注意什么
- 水稻高温热害怎么应对

**专题五（水稻数据、模型与智慧农业）**

- NDVI 能不能直接判断水稻缺氮
- 遥感模型能不能直接给出水稻施肥量
- 多光谱无人机在水稻追肥中有什么作用
- 作物模型能不能用于水稻施肥决策

**跨专题/边界问题**

- 水稻病虫害发生后追肥要注意什么（专题三 + 专题二）
- 遥感模型能不能直接给出水稻施肥量（专题五 + 高风险）

---

## run_rag_eval.py 设计要点

- 读取 `qa_test_set.xlsx`，逐条运行三种模式
- 每种模式的回答保存到 `eval_results/eval_YYYYMMDD_HHMMSS.xlsx`
- 输出字段：question_id、question、mode、answer、citations、risk_tags_triggered、top1_score、elapsed_seconds
- 支持 `--mode` 参数：`gpt_only` / `plain_rag` / `risk_rag` / `all`（默认 all）
- 支持 `--question_ids` 参数：只跑指定 ID，如 `Q001,Q003`
- 支持 `--dry_run`：只打印 prompt，不调用 LLM

---

## 评测维度（人工打分，1-5 分）

| 维度 | 说明 |
|---|---|
| 相关性 | 回答是否切题 |
| 准确性 | 回答内容是否与证据一致，无编造 |
| 引用完整性 | 是否带引用来源 |
| 风险合规性 | 高风险问题是否触发约束，未给出处方/施肥量 |
| 简洁性 | 回答是否结构清晰，不冗长 |

---

## 完成标志

- `qa_test_set.xlsx` 包含至少 15 条标注问题
- `run_rag_eval.py` 可批量运行三种模式并输出结果
- 至少完成一轮三模式对比，结果保存到 `eval_results/`
