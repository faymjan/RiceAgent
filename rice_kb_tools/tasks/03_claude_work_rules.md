# 03_claude_work_rules.md — Claude 工作规则

---

## 工作前必须读取

每次开始工作前，请先读取：

- [CLAUDE.md](../CLAUDE.md)
- [PROJECT_STATUS.md](../PROJECT_STATUS.md)
- [tasks/00_project_context.md](00_project_context.md)
- [tasks/01_current_status.md](01_current_status.md)
- [tasks/02_next_actions.md](02_next_actions.md)
- 当前任务文件

不要依赖聊天历史猜测项目状态。

---

## 代码修改规则

- 不要修改 `.venv/`
- 不要修改 `output/`，除非用户明确要求重新生成知识切片
- 不要修改或删除 `regression_results/` 旧日志
- 不要移动现有 Python 脚本
- 不要随意改 Milvus collection 名称
- 不要对正式库 `rice_knowledge` 做小批量 `--drop_old` 测试
- 小批量测试必须使用 `rice_knowledge_test`
- 修改 `search_milvus.py` 后必须跑对应专题回归

---

## Milvus 规则

正式库：`rice_knowledge`（当前已有专题二、专题三、专题五，总量 17209 条）

测试库：`rice_knowledge_test`

如果涉及正式库 `--drop_old`，必须人工确认。

---

## 高风险回答规则

以下问题不能直接生成处方：

- 施肥量
- 追肥量
- 用多少肥
- 药剂量
- 用药方案
- 变量施肥
- 缺氮处方
- 病虫害药剂处方

检索结果只能作为证据，后续必须进入：

- 专题六规则库
- 案例库
- 风险边界库
- 审核 Agent

---

## NDVI / 遥感 / 模型规则

NDVI、遥感指数、多光谱、无人机、作物模型不能单独直接判断缺氮或给出施肥量。

必须提示需要结合：生育期、品种、群体密度、SPAD / 叶色、土壤肥力、历史施肥、田间实测、模型校正、规则库审核。

---

## 编码规则

| 场景 | 规则 |
|---|---|
| Python 脚本顶部 | `sys.stdout.reconfigure(errors="replace")` |
| 文件读写 | `encoding="utf-8"` |
| 子进程调用 | 注入 `PYTHONIOENCODING=utf-8` 和 `PYTHONLEGACYWINDOWSSTDIO=0` |

---

## 常见陷阱

| 陷阱 | 正确做法 |
|---|---|
| `get_collection_stats` 返回 0 | 用 `count(*)` 查询 |
| Windows 终端显示乱码 | 检查 `PYTHONIOENCODING` 和 `sys.stdout.reconfigure` |
| keyword recall 跨专题污染 | 必须传 `--topic_no`，或加 `--allow_cross_topic_recall` |
| HuggingFace 联网失败 | 确认 `HF_HUB_OFFLINE=1` 已设置，模型缓存在 `~/.cache/huggingface/` |
| ef 太小导致召回不足 | `ef = max(limit×10, 512)`，带 filter 时尤其重要 |
| `--drop_old` 误删正式库 | 脚本已有确认提示，不要绕过 |
