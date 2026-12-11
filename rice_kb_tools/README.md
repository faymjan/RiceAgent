# rice_kb_tools

本项目用于构建"基于大模型智能体的水稻数字稻田与栽培追肥决策系统"的知识库工程链路。

当前阶段目标是完成：

> Markdown 文献资料 → Excel 知识切片 → embedding → Milvus 向量库 → TopK 检索 → RAG 证据 → 风险感知问答

本项目不是普通聊天机器人，也不是普通文献库，而是为后续水稻智能体提供结构化知识检索、方案解释、风险提醒、缺失信息提示和处方审核证据。

---

## 目录说明

```
E:\A-PL\rice_kb_tools
├─ .venv/                        Python 虚拟环境，不提交，不修改
├─ .vscode/                      VS Code 配置
├─ __pycache__/                  Python 缓存，可忽略
├─ output/                       Markdown 扫描后的 Excel 知识切片和中间输出
│   └─ knowledge_items_from_markdown.xlsx
├─ results/                      所有测试/评测输出结果（不提交）
│   ├─ regression_results/       回归测试结果日志（按时间戳命名）
│   └─ eval_results/             RAG 批量评测结果（按时间戳命名）
├─ tasks/                        项目上下文、当前状态、下一步任务、Claude 工作规则
├─ tests/                        测试输入文件
│   ├─ test_queries_topic2.txt   专题二固定测试问题
│   ├─ test_queries_topic3.txt   专题三固定测试问题
│   ├─ test_queries_topic5.txt   专题五固定测试问题
│   └─ qa_test_set.xlsx          RAG 批量评测问题集（15 条）
├─ scan_md_to_knowledge_items.py Markdown 扫描和知识切片生成
├─ import_knowledge_to_milvus.py Excel 知识切片 → embedding → Milvus 入库
├─ search_milvus.py              Milvus 检索、关键词召回、rerank、多样性控制、风险提示
├─ check_milvus_collection.py    Milvus collection 条数检查和冒烟测试
├─ diagnose_excel_keywords.py    Excel 知识切片关键词诊断
├─ run_regression.py             通用回归测试脚本（支持任意专题）
├─ run_regression_topic2.py      旧版专题二回归脚本，后续可由 run_regression.py 替代
├─ query_router.py               轻量规则版问题分类与专题路由
├─ rag_answer.py                 最小 RAG 问答脚本（含 answer_query() 结构化接口）
├─ run_rag_eval.py               RAG 批量评测脚本（支持三模式对比）
└─ analyze_rag_compare.py        三模式对比评测结果分析
```

---

## Milvus 部署信息

本地 Milvus 使用 Docker Compose 部署。

| 项目 | 值 |
|---|---|
| Docker Compose 目录 | `G:\milvus` |
| Milvus 数据目录 | `E:\milvus_data` |
| host | `127.0.0.1` |
| port | `19530` |
| WebUI | `http://127.0.0.1:9091/webui/` |

**Collection 命名约定：**

| Collection | 用途 |
|---|---|
| `rice_knowledge` | 正式库，全量入库，不要随意 `--drop_old` |
| `rice_knowledge_test` | 测试库，小批量，可随意重建 |

---

## 常用命令

### 启动 Milvus

```powershell
cd G:\milvus
docker compose up -d
docker compose ps
```

### 检查 collection 状态

```powershell
.\.venv\Scripts\python.exe check_milvus_collection.py
.\.venv\Scripts\python.exe check_milvus_collection.py --collection rice_knowledge_test
```

### 导入知识切片（正式库，追加）

```powershell
# 首次建库（加 --drop_old，需手动输入 yes 确认）
.\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge --topic_no 专题二 --drop_old

# 追加其他专题（不加 --drop_old）
.\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge --topic_no 专题三
```

### 测试库小批量导入

```powershell
.\.venv\Scripts\python.exe import_knowledge_to_milvus.py --collection rice_knowledge_test --topic_no 专题二 --max_rows 50 --drop_old
```

### 单条检索

```powershell
# 专题二
.\.venv\Scripts\python.exe search_milvus.py --query "水稻为什么要晒田" --topic_no 专题二 --keyword_recall --recall_k 100 --top_k 5

# 专题三
.\.venv\Scripts\python.exe search_milvus.py --query "水稻稻瘟病发生后怎么管理" --topic_no 专题三 --keyword_recall --recall_k 100 --top_k 10 --diversify

# 专题五
.\.venv\Scripts\python.exe search_milvus.py --query "NDVI 能不能直接判断水稻缺氮" --topic_no 专题五 --keyword_recall --recall_k 100 --top_k 10 --diversify
```

### 回归测试

```powershell
.\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic2.txt --topic_no 专题二 --keyword_recall --recall_k 100
.\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic3.txt --topic_no 专题三 --keyword_recall --recall_k 100 --diversify
.\.venv\Scripts\python.exe run_regression.py --query_file tests/test_queries_topic5.txt --topic_no 专题五 --keyword_recall --recall_k 100 --diversify
```

### RAG 批量评测

```powershell
# 默认 risk_rag 模式
.\.venv\Scripts\python.exe run_rag_eval.py --limit 30

# 三模式对比
.\.venv\Scripts\python.exe run_rag_eval.py --mode all --limit 30

# 分析对比结果
.\.venv\Scripts\python.exe analyze_rag_compare.py --input results/eval_results/rag_compare_20260519_214341.xlsx
```

---

## Embedding 模型

- 模型：`BAAI/bge-small-zh-v1.5`
- 缓存：`~/.cache/huggingface/hub/models--BAAI--bge-small-zh-v1.5`
- 向量维度：512
- **离线加载**：`search_milvus.py` 已设置 `HF_HUB_OFFLINE=1`，不联网，使用本地缓存

---

## 入库状态（2026-05-19）

| 专题 | 说明 | Milvus 条数 |
| --- | --- | --- |
| 专题二 | 水稻水分与养分管理 | 5,159 |
| 专题三 | 水稻病虫草害与逆境管理 | 4,960 |
| 专题五 | 水稻数据、模型与智慧农业 | 7,090 |
| **合计** | | **17,209** |

专题一、专题四尚未入库。

---

详细项目状态和下一步计划见 [tasks/01_current_status.md](tasks/01_current_status.md).
