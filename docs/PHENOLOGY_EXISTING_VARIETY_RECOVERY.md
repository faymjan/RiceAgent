# IMPLEMENTATION 09：既有品种资料恢复门禁

核对日期：2026-09-16。先恢复、分类，再做 authority 适配。未建立新参数集、品种表或 migration。

```text
PHENOLOGY_EXISTING_VARIETY_ASSETS = B + C + D；未发现满足全部条件的 A
PHENOLOGY_EXISTING_11_PARAM_FIXTURE = rice-algorithms/fixtures/external_api_examples/phenology_predict_request.json
PHENOLOGY_EXISTING_11_PARAM_VALUES_FOUND = [2,31.3,30,15,0.5,60,35,5,1,0,0]
PHENOLOGY_EXISTING_11_PARAM_SOURCE_STATUS = EXECUTION_EVIDENCED / PRODUCTION_PROVENANCE_UNCONFIRMED
PHENOLOGY_EXISTING_PARAMETER_STATUS = needs_parameter_confirmation
CULTIVATION_VARIETY_PARAMS_REUSABLE = IDENTITY_AND_METADATA_ONLY
CULTIVATION_TO_PHENOLOGY_FIELD_MAPPING = NOT_FOUND
DUPLICATE_VARIETY_SCHEMA_RISK = HIGH_IF_NEW_VARIETY_TABLE; existing source_authorities is sufficient
RECOMMENDED_REUSE_PATH = hash-bound existing fixture -> controlled-test authority -> isolated runtime
PHENOLOGY_CONTROLLED_RUNTIME = 可继续
PHENOLOGY_PRODUCTION_READY = BLOCKED_PARAMETER_PROVENANCE
```

## 检索范围与证据边界

- 当前 Canonical：`E:/A-PL/rice-algorithms`，HEAD `e1276f97b17ef2a70b7eacb644f86cd0df568d00`；Phenology 服务版本 `0.1.0`，Java 源注释 `Code 2020.10`，不能把服务版本直接当作独立科学模型版本。以 commit + Java 内容哈希绑定模型。工作区有其他模块既有修改，未改动。
- 已读 `rice_phenology_algorithm/main.py`、`web/index.html`、`web/app.js`、`java_core/RiceDeve.java`、`RiceDeveRunner.java`、`tests/test_service.py`、external fixture、golden cases、handoff。
- 已检索 Rice Agent 品种表、review/evidence、knowledge schema、Cultivation 参数映射以及 Smart Rice 对应实现。只读检查本地两个 SQLite：`rice_agent_local_accounts.sqlite3` 品种表为空；`rice_variety_candidates_20260806.sqlite3` 有 351 个品种、335 条审定、336 条性状版本、286 条栽培参数版本、26 条证据链接、8 条评审决定。未发现 Phenology 完整 11 项及正式映射；这不是对所有外部/线上数据库的断言。
- 只读工作簿：`data/上海品种栽培数据.xlsx` 两页各 35 条数据（身份、生育期、农艺性状与栽培信息）；KB `variety_params_template.xlsx` 为模板，`mock_variety_params.xlsx` 为模拟数据，均非 11 项模型参数来源。
- 沿源码来源进一步恢复了 `E:/A-PL/RiceDeve` 原始交付。原始文件在本机存在，不等于已经进入 Canonical、建立正式品种身份或取得生产授权。

## 分类清单

| 既有资产 | 分类 | 核对结果与复用边界 |
|---|---|---|
| external API request + golden valid_request | B_EXISTING_CONTROLLED_TEST_SET | 两份请求语义相同；完整 11 项；metadata 为江苏、2026、direct_seeded、needs_parameter_confirmation；无品种名/id、校准引用、确认者或生产适用性 |
| handoff `phenology.md` + golden README | B 的历史运行证据 | 2026-08-05 18:28:07.535–18:28:08.158 +08:00，TestClient 两次真实 Java 调用、HTTP 200、业务日期一致；本次直接引用，不重做该历史两次验收 |
| native `web/index.html` + `app.js` | D_NATIVE_DEFAULT_UNCONFIRMED | 页面默认 `[2,31.3,28,0.08,0.01,0.5,1,5,1,0,0]`；提交固定 needs_parameter_confirmation；与 B 不同，不互相覆盖 |
| `tests/test_service.py:VARIETY_PARAMS` + 原始宜兴报告 | B_EXISTING_CONTROLLED_TEST_SET | `[2.5,31.35,30.6,2.36,8.09330709,0.751,0.905,5,0.42,0,0]`；原始报告记录 Java 验证，仍未闭环真实品种身份/生产适用性；不替换历史 HTTP fixture |
| `E:/A-PL/RiceDeve/RiceDeve/datatemplate/demodata/RiceParams.csv` | C_EXISTING_PARTIAL_VARIETY_PROFILE（七项模型参数来源片段） | GB18030 可读；仅索引 2–8 七项，名称“直-单-江苏-宜兴”，调参状态 ok、文件自报 RMSE 5.2；不构成完整 11 项，更不构成正式品种身份/生产确认 |
| 原始 `simulate.csv`、宜兴 weather CSV、`docs/rice_deve_java_yixing_validation.md` | B 的辅助证据 | 2026-05-26 历史报告记录单站点 12 年验证；simulate 的“品种名称”仍为场景标签。报告中纬度从如皋 31.88 修正为宜兴 31.35；不能混用站点值 |
| RiceVariety / Approval / CharacteristicVersion / CultivationParameterVersion / EvidenceLink / ReviewDecision | C_EXISTING_PARTIAL_VARIETY_PROFILE | 保留原有身份、审定、来源、评审体系；approved 普通农艺性状不等于 approved Phenology 参数 |
| 上海工作簿、KB variety_params schema、候选资料 | C_EXISTING_PARTIAL_VARIETY_PROFILE | 生育期、株高、千粒重、播量/密度等，不推导 Java 11 项 |
| KB 模板/模拟行 | C（结构），E_UNKNOWN（真实生产身份/来源） | template/mock 状态保持，不提升为生产来源 |
| Cultivation seedPurity/germinationRate/emergenceRate/cultivar.gw、SP/GR/ER/GW/OPD | C_EXISTING_PARTIAL_VARIETY_PROFILE | 现有正式转换限于 Cultivation 播量/密度；未发现到 Phenology 的字段级正式映射 |

历史审计所列“真实宜兴天气 CSV、11 项参数来源/校准依据缺失”作为当时交付边界保留。新发现补充的是本机原始文件位置和部分来源链，不能倒推历史 fixture 已获生产校准，也不能将文件自报 RMSE 当作本次精度验证。

## Canonical 固定顺序（零起始索引）

| 索引 | Java 字段 / 服务名称 | 语义 | HTTP fixture | native 默认 | 宜兴测试 |
|---|---|---|---:|---:|---:|
| 0 | SDEPTH | 播种深度 cm | 2 | 2 | 2.5 |
| 1 | LAT | 纬度 ° | 31.3 | 31.3 | 31.35 |
| 2 | To / OT | 最适基点温度 ℃ | 30 | 28 | 30.6 |
| 3 | ts / TS | 温度敏感性 | 15 | 0.08 | 2.36 |
| 4 | PS | 光周期敏感性；Java 内部乘 0.01，适配器不得提前转换 | 0.5 | 0.01 | 8.09330709 |
| 5 | IE | 基本早熟性 | 60 | 0.5 | 0.751 |
| 6 | FD / FDF | 基本灌浆期因子 | 35 | 1 | 0.905 |
| 7 | ElongationInternodeNumber | 伸长节间数 | 5 | 5 | 5 |
| 8 | HeatFactor | 花期热胁迫系数 | 1 | 1 | 0.42 |
| 9 | YizaiGDD | 移栽 GDD；当前直播 fixture 为 0 | 0 | 0 | 0 |
| 10 | YizaiPDT | 移栽 PDT；当前直播 fixture 为 0 | 0 | 0 | 0 |

11 项中包含管理/地理/移栽状态量，不能将整个数组泛化为仅由品种身份决定的参数。`main.py` 要求显式数组，无服务器端默认；Java 从 ParamArray 读取。Java 其他内部常数不是待补录品种参数。当前 B 仅授权历史 fixture 的 direct_seeded、江苏、2026 测试输入，不能套用用户真实田块、移栽或其他气象序列。

## 复用实现约束

使用现有 `SourceAuthority` / `source_authorities`：`resource_id` 保存 parameter_set_id，`payload_json` 保存有序值、语义、身份（未知保持 null）、model/source/applicability/status/content hash，现有字段保存 version、记录者/时间和 invalidation。controlled fixture 导入者是系统记录者，绝不伪装为科学确认专家。

只新增引用与哈希清单，不手抄 fixture 数值建立另一个 test 参数源。每次解析重新读取现有 fixture 并核对 canonical 源码、golden、状态及哈希；任何变化/撤销均拒绝旧 authority。生产用途一律 BLOCKED_PARAMETER_PROVENANCE。持久化受控记录仅在显式隔离 SQLite 会话中执行，不迁移或写生产数据库。

保留原始天气、日期、数值和 native 响应，不重算阶段；新增受控执行用于验证此次 authority 读取/审计链，不替代或重跑旧的“两次一致”历史验证。不得将 controlled success 表示为 production ready。

IMPLEMENTATION 09 原文未出现在当前对话或已检索仓库；已请求补充。此补丁不声称完成尚未提供的其余验收项。

## 本次补丁实施与验证

- 引用清单：`fixtures/phenology_existing_parameter_reference.json`，只保存既有文件引用/哈希，不保存第二份手抄数值。文本哈希统一 UTF-8 + LF，以免 Windows checkout 换行被误认作模型变化；已核对这些文件与所标注 commit 内容一致。
- `phenology_parameter_authority_service.py` 读取原 fixture，绑定 Java/source/model/order/applicability 与内容哈希；复用 `SourceAuthority`；重复导入复用同一记录，来源变化/内容篡改自动失效，撤销后不可自动重新导入激活。科学确认者/时间均为 null，系统导入记录者和导入时间单独保留。
- 生产 qualification 的同步/异步 Phenology 均明确返回 `BLOCKED_PARAMETER_PROVENANCE`；完整数组或客户端自报 confirmed 不会解除阻断。产品显示“待确认/非生产参数”并解释生产来源门禁。未新增面向用户的参数录入表单。
- 受控执行器只接受原 fixture 完整请求，不接收替换天气、日期、品种名或参数值。使用指定 Git commit 的隔离导出，独立 SQLite、环回 HTTP、真实 Java；不修改 Canonical 工作区、既有品种库或生产数据库，也不启动外部气象提供方调用。

2026-09-16 新增链路验证：`PHENOLOGY_CONTROLLED_RUNTIME=PASS`，一次 `POST /api/predict`，HTTP 200，Java compilation OK，保留 `needs_parameter_confirmation` 和原生非生产警告。authority version：`b408d0d1a0834f7bb7df0304bce03bf7`。这次新链路验证与 2026-08-05 的历史两次一致性证据分开记录。

证据保存在本机（不进入 Git）：

- `.runtime/phenology-reuse-20260916/controlled_runtime_report.json`：完整 authority 快照、请求哈希、来源版本、原生响应。
- `.runtime/phenology-reuse-20260916/controlled_authority.sqlite3`：现有 source_authorities 表的隔离测试记录。
- `.runtime/phenology-reuse-20260916/native_response.json`、`native.log`：原始 HTTP 结果和 Java 启动日志。

验证结果：后端 `test_phenology_parameter_reuse.py`（10 项）与既有 `test_slice1b_submission.py`（11 项）共 21 PASS；前端 Phenology 回归 7 PASS；`npm run typecheck` PASS；`git diff --check` PASS。既有 Slice 1B 测试需将 backend 与 tests 加入 PYTHONPATH，初次未配置时收集失败，补齐测试路径后通过。依赖弃用警告未影响通过。此次 UI 只更新提示文字，未重新做浏览器视觉验收。

可复现命令（backend 目录，输出目录必须是新的隔离目录）：

```powershell
.venv-baseline/Scripts/python.exe scripts/run_phenology_controlled_reuse.py --repository E:/A-PL/rice-algorithms --output E:/A-PL/rice_agent_system/.runtime/phenology-reuse-NEW
$env:PYTHONPATH = "$PWD;$PWD/tests"
.venv-baseline/Scripts/python.exe -m pytest tests/test_phenology_parameter_reuse.py tests/test_slice1b_submission.py -q
```

最终生产门禁仍为 `PHENOLOGY_PRODUCTION_READY=BLOCKED_PARAMETER_PROVENANCE`。来源恢复和工程运行成功没有补齐真实品种身份、生产校准和适用范围确认。
