# Phenology authority workflow — IMPLEMENTATION 09

本切片接续既有资料恢复，不新增品种表或 migration。专业页通过 SubmissionPort 执行服务器端 authority 解析，客户端不能提交数值数组或自行声明参数已确认。

## 授权与适用范围

- 参数名称统一为 **生育期模型参数集 / Phenology Model Parameter Set**。11 项包括模型、地理、管理和移栽状态量；品种身份只是关联维度。
- 复用 `source_authorities` 和既有 fixture 引用清单。每次解析重新读取 fixture/golden/Canonical 源文件，核对哈希、顺序与适用性。科学确认者和科学确认时间仍为空。
- 既有 authority version `b408d0d1a0834f7bb7df0304bce03bf7` 从已完成恢复的隔离 SQLite 原样复制到新隔离运行库，保留原身份、导入者与时间。
- 天气来自同一既有 fixture 的 dates/tmax/tmin，2026-06-01 至 2026-06-15，共 15 天，摄氏度，连续等长。它满足该 fixture 的运行窗口，**不代表真实生产季覆盖或气象观测认证**。
- 天气来源为 controlled fixture；日期是无时刻的日历日期，不做时区转换；范围限江苏、LAT 31.3 和原 fixture，未知经度保持 null。未请求 VisualCrossing，未读取或复制 raw key。
- 复用正式映射“直播 → direct；机插 → transplant”。日期取自 GrowingSeason；禁止猜测、补移栽日期或接受客户端日期覆盖。直播禁止移栽日期，机插要求播种和有效移栽日期。
- 当前参数 authority 仅授权原直播 fixture。机插日期规则已实现和测试，但没有扩大 authority 的适用范围；机插有效日期视图仍明确阻断执行。
- 受控入口要求隔离 SQLite session 标识、专用 org 和匹配的生产记录。普通应用数据库/production 环境不放开此测试参数来源。

## 执行与成果

`PHENOLOGY_EXECUTION_MODE_POLICY_VERSION = phenology-execution-v1`

专业页固定异步；同步仅供内部受控验证，界面不显示技术模式选择。两条路径均经过 qualification → fingerprint → durable reservation → final authority revalidation → native HTTP/Java → ingestion → Registry。统一 legacy 创建任务接口不允许绕过 SubmissionPort。异步服务缺少任务路由时不回退同步。

原生服务使用独立 clean Canonical worktree，固定 `e1276f97b17ef2a70b7eacb644f86cd0df568d00`。派发核对 native manifest 的 commit、clean 状态、entrypoint hash 和运行目录，并重新核验本地源文件。无 Canonical 科学代码修改。

同步和异步均验证首次执行、原请求幂等重放、不同请求的已有成果复用、fresh 新执行与精确成果读取。每轮完整 runtime 验收只有 4 次新模型执行（每种模式首次与 fresh 各一次），结果读取/重放/复用均零新增执行。同步无 native task id；异步保留 Agent id、native task id 与 result id。任务完成过快，不人为减速测试取消。

保留原始响应、10 个阶段槽位、原始阶段值和原生 warnings；直播移栽 null 保留。JSON 成果落地到现有 artifact root 并保存 checksum，支持 Existing Result 可读性复核。无新增置信度、空间结果或跨算法链。

## 产品与验证

专业页采用模式日期 → 天气 → 模型参数集 → 核验执行 → 预测结果。11 项详细值默认折叠、只读；结果成功后提高时间轴的视觉优先级，390 宽为垂直时间轴。提供表格、原始响应、来源记录和警告。成果页不将模型状态描述为当前观测阶段。

真实 Vue 浏览器验收覆盖 1920/1440/1024/768/390，各含直播就绪、机插日期就绪但参数适用性阻断、缺天气、执行中、成功与警告，共 25 个场景。浏览器使用真实受控运行快照和显式测试状态，不将展示用 executing/transplant 状态作为原生运行证据。零横向溢出、零页面异常。

后端验收覆盖 authority/hash/order/日期、production block、源漂移、weather reuse/revocation、SubmissionPort/ledger、Registry ingestion，以及共享 Satellite/Cultivation/RGB/M3M 合同。新发现的远端 Satellite PR #13 已合入并保留。前端全量已知 13 项 baseline failures 按测试名称比较，新增失败为 0；并单独运行 Phenology 成果和专业页定向测试。

本地 `.venv-baseline` 缺 rasterio，空间回归依赖仅安装到忽略目录 `.runtime/phenology-test-deps`（rasterio 1.4.3、affine 2.4.0、click-plugins 1.1.1.2、cligj 0.7.2），通过 PYTHONPATH 使用；未修改生产环境依赖。

## 复现

在 backend 目录，输出必须为新隔离目录：

```powershell
.venv-baseline/Scripts/python.exe scripts/run_phenology_governed.py --repository E:/A-PL/rice-algorithms --output E:/A-PL/rice_agent_system/.runtime/phenology-NEW --existing-authority E:/A-PL/rice_agent_system/.runtime/phenology-reuse-20260916/controlled_authority.sqlite3
```

成功证据：`.runtime/phenology-governed-merged/report.json` 和 `native.log`。工程与视觉证据：`.runtime/phenology-workflow/`。最终 handoff 附全字段状态、源代码补丁、运行报告、测试日志和截图，外置 ZIP SHA256。

始终保持 `PHENOLOGY_CURRENT_RUNTIME = PASS_CONTROLLED` 与 `PHENOLOGY_PRODUCTION_READY = BLOCKED_PARAMETER_PROVENANCE` 分离。未部署、未触碰生产数据库。下一切片为 `FINAL_FIVE_TOOL_PRODUCT_AUDIT_AND_RELEASE_READINESS`；真实生产模型参数来源、校准及适用性确认仍是独立阻断项。
