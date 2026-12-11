# rice_agent_system 发布候选说明（2026-12-04）

- 来源：本地 `main` 干净 HEAD 树（`git archive HEAD`），与 `origin/main` 一致。
- 源版本：`0161c49f94d5`（本地与 origin/main 均指向该提交）。
- 候选指纹（2026-12-04 复核，方法：对每文件相对路径+内容流式 SHA-256 再汇总）：tree_sha256=`d37fe21300af286e21c8e37df8d03f9599c0b97429061ef393dc47df823c14f9`；README_sha256=`27391c19ee26295dc925954a3820604ac5f08a5e1828209f5b38c21fe88afb85`。
- 候选文件数：915（源文件数，不含本说明；R3 README 原样保留，不改写文案）。

## 实际整改
- 排除知识库/向量数据资产：`fixtures/knowledge_base_engineering/`、`fixtures/spatial_delivery/`、`rice_kb_tools/data/`。
- 排除真实 PDF 证据脚本/服务/测试与 `docs/evidence/*real_pdf_evidence.json`。
- 排除全部 `*.tif/*.tiff/*.pdf/*.xlsx/*.db/*.sqlite`。
- 保留 `fixtures/p3_interaction_smoke/sample_*.csv` 两份合成样例与必要源码；`.gitignore` 增加同类资产忽略规则。
- **2026-12-04 增量修复（仅候选目录，未动原工作区）**：删除 `tests/test_multi_variety_review_import.py`（424 行，整体围绕已排除的真实 PDF 资产与已删服务，保留必致 ImportError）；`tests/test_schema_ownership.py` 移除已删 `migrate_pdf_knowledge_base` 的 import 与 3 处引用。修复后悬空 import 扫描=0。
- 未改原工作区 dirty/untracked 内容，未连接 Milvus/数据库，未读取真实知识库内容。

## 有界验证
- `python -m compileall -q rice-agent-backend/app rice_kb_tools/scripts`：PASS（退出码 0）；存在 1 条 `run_api.py:8` 的 `SyntaxWarning: invalid escape sequence '\.'`，未修改源码。
- 改动后 `tests/test_schema_ownership.py` 单独 `py_compile`：PASS。
- AST 本地模块引用解析：1044 条 `app/scripts/tests` 内部 import，未解析 0（修复悬空引用后）。
- 合成样例 CSV：`sample_farm_operations.csv` 2 行/6 列，`sample_fertilizer_records.csv` 2 行/8 列；手机号/邮箱模式命中 0。
- 未执行：FastAPI 真实启动、前端构建、RAG/Milvus 联调、完整 pytest。本机无 pytest/fastapi/sqlalchemy，候选无 wheel/vendor，运行时 smoke test NOT_RUN。

## 剩余阻断
1. 项目权属、专利/科研技术公开授权、第三方资产边界仍需用户明确确认；求职公开意图不等于第三方资产已获授权。
2. R3 README 描述领域知识检索与 RAG；候选已排除知识库数据，对应运行时能力未做端到端验证，不能宣称完整可用。
3. 远端 refs/Actions/releases 未认证核验。

## 发布前必需
用户出具公开范围确认 → 明确 README 与候选能力边界是否一致 → 隔离环境启动验证 → 明确批准真实提交与公开。
