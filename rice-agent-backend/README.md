# rice-agent-backend

> 本文档用于工程交接和边界固定，不是论文正文。

FastAPI 后端，rice_agent_system 的唯一 HTTP 服务层。

## 快速启动

```bash
cd rice-agent-backend
pip install -r requirements.txt
cp .env.example .env          # 按需修改
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 57194
```

访问 `http://127.0.0.1:57194/docs` 查看交互式 API 文档。

## 目录结构

```text
app/
  main.py              # FastAPI 入口，注册路由
  core/config.py       # 配置（读取 .env）
  routers/             # 路由层：参数校验 + 调用 service
  schemas/             # Pydantic 请求/响应模型
  services/            # 业务逻辑层
  adapters/            # 外部系统访问（Milvus）
tests/                 # pytest 测试
```

## v0.1 实现状态

| 接口 | 状态 | 说明 |
| --- | --- | --- |
| GET /api/health | 实现 | 返回服务状态和 Milvus 连接情况 |
| POST /api/search | 实现 | 向量检索（embedding 为 stub，需替换） |
| POST /api/rag-answer | 占位 | 结构完整，LLM 集成待 v0.2 |
| POST /api/rule-check | 实现 | 读取 data/rules.json |
| POST /api/rule-aware-answer | 占位 | 结构完整，LLM 集成待 v0.2 |
| GET /api/eval-summary | 占位 | 返回 Milvus row_count，其余待 v0.2 |

## 边界说明

- 不写入 Milvus，只读取 rice_kb_tools 已生成的数据。
- 不生成 source_id，不负责知识库切片和 embedding 批量生成。
- 不包含前端逻辑。

## 运行测试

```bash
pytest tests/ -v
```

测试需要 Milvus 在 127.0.0.1:19530 可达，且 rice_knowledge collection 已存在。
