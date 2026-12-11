# 系统边界说明：水稻资料 Source 登记与授权管理系统 vs rice_kb_tools

版本：v1  
生成时间：2026-05-21  
状态：正式边界定义文档

---

## 一、两个独立系统

本项目由两个独立系统协作完成，职责严格分离，不能混淆，不能在两个系统里重复维护同一份台账。

---

## 二、水稻资料 Source 登记与授权管理系统

**定位**：资料来源的权威登记与授权平台。source_id 的唯一权威来源。

**职责**：

1. 整理人员注册与审核
2. 资料提交（文献、标准、文件、网页等）
3. 文件上传与存储
4. 自动识别候选元数据（标题、作者、机构、年份等）
5. 查重（DOI / URL / 文件 hash / 标题相似度）
6. 管理员审核
7. 正式 source_id 授权（格式 `SRC-YYYY-####`，全局唯一）
8. Source 清单和详情页
9. 审核日志
10. 导出清单（供 rice_kb_tools 接收）
11. 结算统计
12. 用户权限管理
13. 数据面板
14. 测试资料清理
15. 移动端和电脑端资料管理

**source_id 的权威性**：source_id 只能由本系统生成和授权，任何其他系统（包括 rice_kb_tools）不得自行分配或伪造 source_id。

---

## 三、rice_kb_tools

**定位**：水稻智能体知识库、规则、RAG 检索问答与评测工程。

**职责**：

1. 接收 Source 系统导出的 source 清单
2. 接收已绑定 source_id 的资料或结构化提取结果
3. 校验 source_id 格式和唯一性（`validate_data_sources.py`）
4. 生成 knowledge_items（Markdown 文献 → Excel 知识切片）
5. 导入 Milvus 向量数据库
6. query_router（专题路由与风险标签）
7. RAG 检索问答（plain_rag / risk_rag / rule_aware_rag）
8. rule_items / risk_boundaries 加载
9. rule_check（规则匹配与风险边界判断）
10. rule_aware_rag（结构化规则路由 + answer_policy 约束）
11. qa_test_set 批量评测（forbidden_check / citation_check / policy_check）
12. 四模式实验报告
13. 后续 API 服务和智能体前端 Demo

**rice_kb_tools 不负责**：资料登记、source_id 分配、查重、台账维护、文件上传、用户管理。

---

## 四、data_sources_v1.xlsx 的定位

`data/curated/data_sources_v1.xlsx` 是 **Source 系统导出的 source 清单快照 / rice_kb_tools 对接校验表**。

- 它不是主资料登记表，主台账由 Source 系统维护
- rice_kb_tools 只读取和校验该文件，不向其中写入新的 source_id
- 当前为空，等待 Source 系统完成登记后导出
- 不允许在 rice_kb_tools 侧手动维护 source 台账

---

## 五、协作流程

```
水稻资料 Source 登记与授权管理系统
    ↓ 资料提交 → 查重 → 管理员审核 → source_id 授权
    ↓ 导出 source 清单（data_sources_v1.xlsx 格式）
    ↓ 提供已绑定 source_id 的结构化提取结果
    ↓
rice_kb_tools
    ↓ [1] 接收 source 清单，运行 validate_data_sources.py 校验
    ↓ [2] 将 source_id 回填到 expert_review_rule_items_v1.xlsx
    ↓          和 expert_review_risk_boundaries_v1.xlsx
    ↓ [3] 专家审核（review_status → approved，approved_for_v2 → yes）
    ↓ [4] 运行 build_curated_rules_v2.py 生成 curated v2
    ↓ [5] 更新规则路径，重跑 rule_aware_eval
    ↓ [6] 知识切片入库（Milvus）
    ↓ [7] RAG 检索问答 + 评测
    ↓ [8] API 服务 + 前端 Demo
```

---

## 六、禁止事项

| 禁止行为 | 原因 |
| --- | --- |
| 在 rice_kb_tools 中分配 source_id | source_id 只能由 Source 系统授权 |
| 在 rice_kb_tools 中维护资料台账 | 两套台账会产生不一致，以 Source 系统为准 |
| 在 rice_kb_tools 中做资料查重 | 查重是 Source 系统的职责 |
| 将 data_sources_v1.xlsx 当作主登记表使用 | 它只是对接快照，不是主台账 |
| 没有 source_id 的数据进入 curated 表 | 无法溯源，不符合数据可信化要求 |

---

## 七、当前状态

- Source 系统：尚未完成资料登记，source 清单未导出
- rice_kb_tools：`data_sources_v1.xlsx` 当前为空，等待 Source 系统导出
- 专家审核：`expert_review_rule_items_v1.xlsx`（15 条）和 `expert_review_risk_boundaries_v1.xlsx`（10 条）全部待审，0 条 approved
- curated v2：未生成，依赖专家审核完成
