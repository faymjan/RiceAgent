# 知识库数据结构 — rice_kb_tools / Milvus

> 本文档用于工程交接和边界固定，不是论文正文。

---

## 状态

**骨架版本**，待 rice_kb_tools 实现后补全字段细节。

---

## 1. Milvus Collection 设计（草案）

### Collection 名：`rice_kb`

| 字段名 | 类型 | 说明 |
|--------|------|------|
| `chunk_id` | VARCHAR(64) | 主键，格式：`{source_id}_{seq}` |
| `text` | VARCHAR(4096) | 知识片段原文 |
| `embedding` | FLOAT_VECTOR(1536) | 向量（维度视 Embedding 模型而定） |
| `source_id` | VARCHAR(32) | 来源标识，由 Source 登记系统分配 |
| `source_name` | VARCHAR(256) | 来源名称（冗余存储，便于检索结果展示） |
| `category` | VARCHAR(64) | 知识类别（栽培技术/品种信息/施肥/病虫害等） |
| `page` | INT | 原文页码（可选） |
| `created_at` | INT64 | 写入时间戳（Unix ms） |

> 待补充：索引类型（IVF_FLAT / HNSW）、metric_type（IP / L2）、分区策略。

---

## 2. 规则表结构（草案）

### 文件：`data/rules.json`（v0.1），v0.2 迁移到数据库

```json
{
  "rule_id": "rule_0023",
  "variety_id": "var_nanjing9108",
  "region": "江苏南部",
  "season": "单季稻",
  "sowing_date_range": ["05-01", "06-15"],
  "compliant": true,
  "description": "南粳9108 适宜江苏南部单季稻种植",
  "source_id": "src_003"
}
```

> 待补充：完整字段列表、违规规则格式、规则优先级机制。

---

## 3. 品种参数表（草案，v0.2）

> 待补充：品种 ID 命名规范、生育期字段、适宜区域编码、抗性等级定义。

---

## 4. 待补充内容

- [ ] Embedding 模型确定后补充向量维度
- [ ] 分块策略（chunk size、overlap）
- [ ] 元数据过滤字段的索引配置
- [ ] 规则表完整字段定义
- [ ] 品种参数表字段定义
