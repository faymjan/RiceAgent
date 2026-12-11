# 部署说明 — rice_agent_system

> 本文档用于工程交接和边界固定，不是论文正文。

---

## 状态

**v0.2 smoke 验收通过（2026-05-22）**。所有 4 个 smoke 脚本（smoke_search、smoke_rag_answer、smoke_rule_check、smoke_rule_aware_answer）全部通过，共 5 个 rule-aware-answer 测试用例全部 PASS。

**algorithms gateway smoke passed（2026-05-23）**。algorithms 已从 skeleton/stub 升级为 gateway/adapter；四个外部算法服务独立运行，未复制进 rice-agent-backend。gateway 只做统一 API、字段规整、状态映射和安全边界。

**服务器算法服务部署已完成（122.51.173.76，2026-05-23）**。四个算法服务以 systemd 独立运行，`/api/health` 已可用于 rice-agent-backend 的 algorithms health 聚合接口和前端 AlgorithmHealthPanel。rice-agent-backend 在同机部署时应优先通过 `127.0.0.1` 调用算法服务，公网域名仅作为外部调试入口。

---

## 1. 组件部署概览（草案）

| 组件 | 部署方式 | 端口 |
|------|------|------|
| rice-agent-backend | Docker / 直接运行 | 57194 |
| rice-agent-frontend | Vite 构建 + Nginx / 开发模式 | 58194 / 80 |
| Milvus | Docker Compose | 19530 |
| rice_kb_tools | 本地离线运行，不部署为服务 | — |
| cultivation_algorithm | 独立 FastAPI 服务 | 18001 |
| rgb_fertilizer | 独立 FastAPI 服务 | 18256 |
| uav_multispectral_fertilizer | 独立 FastAPI 服务 | 18255 |
| satellite_fertilizer | 独立 FastAPI 服务 | 24255 |

---

## 2. 开发环境快速启动

```bash
# 1. 启动 Milvus
cd milvus-docker && docker compose up -d

# 2. 启动后端
cd rice-agent-backend
cp .env.example .env  # 填写 API Key 等配置
pip install -r requirements.txt
# 注意：不要使用 --reload，会导致 pyc 缓存问题（旧 pyc 不会被重新编译）
python -m uvicorn app.main:app --host 127.0.0.1 --port 57194

# 2.1 可选：启动外部算法服务（独立项目，按需启动）
# cultivation_algorithm: http://127.0.0.1:18001
# rgb_fertilizer: http://127.0.0.1:18256
# uav_multispectral_fertilizer: http://127.0.0.1:18255
# satellite_fertilizer: http://127.0.0.1:24255

# 3. 启动前端
cd rice-agent-frontend
cp .env.example .env  # 确认 VITE_API_BASE_URL=http://127.0.0.1:57194
npm install
npm run dev
```

### 2.2 本地智能体系统调用远程算法服务

当前智能体系统仍处于本地开发阶段，而服务器 `122.51.173.76` 已部署四个算法服务。若本地只运行 rice-agent-backend / rice-agent-frontend，可在 `rice-agent-backend/.env` 中临时使用公网 HTTPS 调试域名：

```env
CULTIVATION_ALGORITHM_BASE_URL=https://cultivation.rice.vin
RGB_FERTILIZER_BASE_URL=https://rgb.rice.vin
UAV_MULTISPECTRAL_BASE_URL=https://uav.rice.vin
SATELLITE_FERTILIZER_BASE_URL=https://satellite.rice.vin
ALGORITHM_API_KEY=
ALGORITHM_TIMEOUT_SECONDS=30
ALGORITHM_POLL_INTERVAL_SECONDS=2

# Imagery Asset Registry MVP
IMAGERY_STORAGE_ROOT=data/imagery
IMAGERY_REGISTRY_INDEX_PATH=data/imagery_registry/index.json
```

该配置仅用于本地开发联调。未来 rice-agent-backend 部署到同一台服务器后，应优先改回 `127.0.0.1` 本机端口调用算法服务，公网域名保留为外部调试入口。前端始终只调用 `VITE_API_BASE_URL` 指向的 rice-agent-backend，不直连四个算法服务域名或端口。

访问地址：

- 前端：<http://127.0.0.1:58194>
- 后端 API 文档：<http://127.0.0.1:57194/docs>

> 待补充：完整 docker-compose.yml、环境变量清单、Milvus 初始化步骤。

algorithms gateway 对外接口：

- `POST /api/algorithms/cultivation-plan`
- `POST /api/algorithms/rgb-fertilizer`
- `POST /api/algorithms/uav-multispectral-fertilizer`
- `POST /api/algorithms/satellite-fertilizer`
- `GET /api/algorithms/health`
- `GET /api/algorithms/tasks/{algorithm}/{task_id}`
- `GET /api/algorithms/tasks/{algorithm}/{task_id}/result`

状态统一为 `queued` / `running` / `finished` / `error`，进度统一为 `pct` 0–100，下载地址统一放入 `download_urls` 数组。

`GET /api/algorithms/health` 由 backend 统一检查四个独立算法服务的 `/api/health`，前端首页只通过 backend 查看状态，不直接访问四个算法服务端口。单个下游服务未启动或不可用时，该服务显示离线，总接口仍保持 HTTP 200。

生产部署建议：四个算法服务只监听内网地址或 `127.0.0.1`，通过 rice-agent-backend 作为统一 gateway 暴露给前端；不要将 `18001`、`18256`、`18255`、`24255` 直接暴露到公网。

安全边界：

- 大模型不直接编算法结果。
- 遥感/处方类算法结果需结合田间调查、SPAD/叶色卡、土壤检测、历史施肥记录和当地规程校验。
- gateway 不把未完成任务、失败任务或缺少正式结果的 raw 内容解释成具体施肥量。
- 下游算法服务未启动时，`scripts/smoke_algorithms.py` 会报告 downstream unavailable / skipped，不误判 backend gateway 失败。

### 2.3 影像资产库本地存储

v0.3 Imagery Asset Registry MVP 使用本地文件存储和 JSON index：

```env
IMAGERY_STORAGE_ROOT=data/imagery
IMAGERY_REGISTRY_INDEX_PATH=data/imagery_registry/index.json
```

目录结构：

```text
data/
  imagery/
    {farm_id}/
      {field_id}/
        {season_id}/
          {asset_id}/
            raw/
            boundary/
            derived/
  imagery_registry/
    index.json
```

注意事项：

- 数据库第一版尚未引入 PostgreSQL，`index.json` 是 MVP 元数据索引。
- GeoTIFF 大文件不进入 JSON index，只保存路径、hash、大小和元信息。
- 生产部署时应将 `data/imagery` 和 `data/imagery_registry` 挂载到持久化磁盘。
- 后续可将 JSON index 迁移到 SQLite/PostgreSQL，将本地文件迁移到 MinIO/S3。
- 当前资产库只做登记和本地文件存储，不会自动调用 RGB/UAV/卫星算法。

---

## 3. 生产部署（草案）

### 3.1 算法服务部署快照

服务器：`122.51.173.76`

算法项目目录：

- `/opt/rice-algorithms/cultivation_algorithm`
- `/opt/rice-algorithms/rgb_fertilizer`
- `/opt/rice-algorithms/uav_multispectral_fertilizer`
- `/opt/rice-algorithms/satellite_fertilizer`

环境变量文件：

- `/etc/rice-algorithms/*.env`

运行数据目录：

- `/data/rice-algorithms/*`

systemd 服务：

- `rice-algorithm-cultivation.service`
- `rice-algorithm-rgb-fertilizer.service`
- `rice-algorithm-uav-fertilizer.service`
- `rice-algorithm-satellite-fertilizer.service`

同机调用地址：

| 服务 | 本机地址 |
|------|------|
| cultivation_algorithm | `http://127.0.0.1:18001` |
| rgb_fertilizer | `http://127.0.0.1:18256` |
| uav_multispectral_fertilizer | `http://127.0.0.1:18255` |
| satellite_fertilizer | `http://127.0.0.1:24255` |

公网调试域名：

| 服务 | 调试域名 |
|------|------|
| cultivation_algorithm | `https://cultivation.rice.vin` |
| rgb_fertilizer | `https://rgb.rice.vin` |
| uav_multispectral_fertilizer | `https://uav.rice.vin` |
| satellite_fertilizer | `https://satellite.rice.vin` |

rice-agent-backend `.env` 推荐配置：

```env
CULTIVATION_ALGORITHM_BASE_URL=http://127.0.0.1:18001
RGB_FERTILIZER_BASE_URL=http://127.0.0.1:18256
UAV_MULTISPECTRAL_BASE_URL=http://127.0.0.1:18255
SATELLITE_FERTILIZER_BASE_URL=http://127.0.0.1:24255
ALGORITHM_API_KEY=
ALGORITHM_TIMEOUT_SECONDS=30
ALGORITHM_POLL_INTERVAL_SECONDS=2
```

如果四个算法服务启用了 API key，`ALGORITHM_API_KEY` 必须与 `/etc/rice-algorithms/*.env` 中的配置保持一致。公网调试域名只用于外部健康检查和调试，不作为同机生产调用的首选地址。

重启 backend 示例：

```bash
sudo systemctl restart rice-agent-backend
sudo systemctl status rice-agent-backend --no-pager
curl -s http://127.0.0.1:57194/api/algorithms/health
```

验收要点：

- `GET /api/algorithms/health` 返回 HTTP 200。
- `services` 长度为 4，且包含 `cultivation`、`rgb`、`uav`、`satellite`。
- 每个 service 包含 `key`、`name`、`online`、`message`、`latency_ms`。
- 单个算法服务异常时只标记该服务 `online=false`，不导致总接口 500。
- 前端只请求 rice-agent-backend，不直连 `18001`、`18256`、`18255`、`24255` 或四个公网调试域名。

### 3.2 待补充生产项

> 待补充：容器化方案、反向代理配置、HTTPS、日志收集、监控。

---

## 4. 待补充内容

- [ ] docker-compose.yml（含 Milvus + 后端）
- [ ] 前端 Nginx 配置
- [ ] 环境变量完整清单
- [ ] Milvus collection 初始化脚本
- [ ] CI/CD 流程
- [ ] 生产环境安全配置（CORS、认证）
