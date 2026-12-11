# 外部资料登记系统与 rice_kb_tools 对接说明

版本：v1  
生成时间：2026-05-21  
适用范围：rice_kb_tools 与水稻资料 Source 登记与授权管理系统的对接流程

---

## 一、系统边界

rice_kb_tools 和水稻资料 Source 登记与授权管理系统是**两个独立系统**，职责严格分离。

详细边界定义见：`docs/system_boundary_source_registry_vs_rice_kb_tools_20260521.md`

**核心原则**：

- source_id 的唯一权威来源是 Source 登记系统，rice_kb_tools 不生成 source_id
- rice_kb_tools 只校验和引用 source_id
- 不允许在两个系统里重复维护 source 台账
- 没有 source_id 的数据不能进入 curated 表

---

## 二、data_sources_v1.xlsx 的定位

`data/curated/data_sources_v1.xlsx` 是 **Source 系统导出的 source 清单快照 / rice_kb_tools 对接校验表**，不是主资料登记表。

当前为空，等待 Source 系统完成登记后导出。

---

## 三、validate_data_sources.py 的用途

`scripts/validate_data_sources.py` 是 rice_kb_tools 侧的**格式校验工具**：

- 校验 Source 系统导出的 source 清单是否符合 rice_kb_tools 的接收格式
- 检查 source_id 格式（`SRC-YYYY-####`）、必填字段、枚举值合规性、唯一性
- 生成校验报告

它不是资料登记系统，不分配 source_id，不做资料查重。

---

## 四、对接流程

```
Source 登记系统
    ↓ 资料提交 → 查重 → 管理员审核 → source_id 授权
    ↓ 导出 source 清单（data_sources_v1.xlsx 格式）
    ↓
rice_kb_tools
    ↓ [1] 接收 source 清单，放入 data/curated/data_sources_v1.xlsx
    ↓ [2] 运行 validate_data_sources.py 校验格式
    ↓ [3] 将 source_id 回填到 expert_review_rule_items_v1.xlsx
    ↓          和 expert_review_risk_boundaries_v1.xlsx
    ↓ [4] 专家审核（review_status → approved，approved_for_v2 → yes）
    ↓ [5] 运行 build_curated_rules_v2.py 生成 curated v2
    ↓ [6] 更新规则路径，重跑 rule_aware_eval
```

---

## 五、哪些业务表必须绑定 source_id

以下 rice_kb_tools 业务表的每条记录，进入 curated 表之前必须已有来自 Source 系统的有效 source_id：

| 业务表 | 说明 |
| --- | --- |
| rule_items | 规则条目 |
| risk_boundaries | 风险边界阈值 |
| variety_params | 品种参数（待建） |
| cultivation_params | 栽培参数（待建） |
| soil_thresholds | 土壤阈值（待建） |
| fertilizer_params | 肥料参数（待建） |
| case_items | 案例记录（待建） |
| remote_sensing_params | 遥感参数（待建） |
| weather_risk_thresholds | 气象风险阈值（待建） |

knowledge_items 通过 Markdown 文献入库流程管理，source 信息已在切片元数据中记录。

---

## 六、当前状态与下一步

**当前状态**：data_sources_v1.xlsx 为空，等待 Source 系统完成登记并导出。

**下一步（rice_kb_tools 侧）**：

1. 等待 Source 系统完成资料登记和 source_id 授权
2. 接收导出的 source 清单，更新 `data/curated/data_sources_v1.xlsx`
3. 运行 `validate_data_sources.py` 校验格式
4. 将 source_id 回填到 expert_review 表
5. 专家审核通过后运行 `build_curated_rules_v2.py` 生成 curated v2
6. 用 curated v2 重跑 rule_aware_eval
