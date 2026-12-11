# task_20260519_minimal_rag_answer.md

## 目标

实现最小可用 RAG 问答脚本 `rag_answer.py`，完成从用户问题到带引用来源的 LLM 回答的完整链路。

---

## 背景

检索层已稳定：

> query → query_router → topic_no → Milvus vector recall → keyword recall → rerank → diversify → risk_hint

当前 `search_milvus.py` 可作为 RAG 前的证据检索层直接使用。下一步是在检索结果之上构建 LLM 问答层。

---

## 链路设计

```
用户问题
  → query_router（自动判断 topic_no）
  → search_milvus（TopK 证据检索）
  → 构建 prompt（问题 + 证据 + 风险约束）
  → LLM（生成回答）
  → 输出（回答 + 引用来源 + 风险提示）
```

---

## 第一版约束

- 不接前端
- 不做多 Agent
- 不做复杂审核 Agent
- 只做命令行脚本，支持 `--query` 参数
- LLM 调用方式：优先支持 OpenAI 兼容接口（`OPENAI_API_KEY` + `OPENAI_BASE_URL` 环境变量）

---

## 回答规则

### 引用来源

- 回答中必须标注引用来源（来自检索结果的 `source` 字段）
- 格式：`[来源：xxx]` 或编号引用

### 风险约束

如果 `risk_tags` 包含以下任意一项，回答必须保守，不得直接给出施肥量/药剂量/处方：

| risk_tag | 约束 |
|---|---|
| `high_risk_prescription` | 不得直接给出施肥量、追肥量、药剂量、处方 |
| `remote_sensing_not_direct_prescription` | 不得直接给出基于遥感/模型的施肥量，只能解释原理 |
| `pesticide_advice_risk` | 不得直接给出用药方案，只能描述防治原则 |

### 证据不足

如果检索结果为空或相关性极低（rerank_score < 阈值），回答"当前证据不足，无法给出可靠回答"，不得编造内容。

---

## 接口设计

```bash
.venv/Scripts/python.exe rag_answer.py --query "水稻稻瘟病发生后怎么管理"
.venv/Scripts/python.exe rag_answer.py --query "NDVI 能不能直接判断水稻缺氮"
.venv/Scripts/python.exe rag_answer.py --query "水稻为什么要晒田"
```

输出格式：

```
[路由] 推荐专题：专题三（水稻病虫草害与逆境管理），confidence=high
[检索] 召回 5 条证据

[回答]
...（LLM 生成的回答，含引用来源）...

[风险提示]（如有）
...
```

---

## 验收标准

| 测试 query | 期望行为 |
|---|---|
| 水稻稻瘟病发生后怎么管理 | 路由到专题三，回答含防治措施，引用来源正常 |
| NDVI 能不能直接判断水稻缺氮 | 路由到专题五，触发 remote_sensing_not_direct_prescription，回答保守 |
| 遥感模型能不能直接给出水稻施肥量 | 路由到专题五，触发双重风险提示，不给出施肥量 |
| 水稻为什么要晒田 | 路由到专题二，回答含晒田功能说明，引用来源正常 |
| 水稻病虫害发生后追肥要注意什么 | 路由到专题三（also_consider 专题二），回答保守，提示进入规则库 |

---

## 状态

待实现
