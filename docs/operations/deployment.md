# Docker Compose 部署手册

类型：运行手册
状态：维护中
最后核验：2026-08-11
权威范围：部署拓扑、镜像交付、staging/production 发布与故障处理

本手册只描述部署环境。development/test 的启动和验证见[本地开发](../development/local-development.md)与[测试指南](../development/testing.md)。

## 统一入口

```bash
./scripts/wealth-os <environment> <command> [options]
```

部署相关环境为 `staging` 和 `production`（可简写为 `prod`）。常用命令：

```bash
./scripts/wealth-os staging config
./scripts/wealth-os staging pull
./scripts/wealth-os staging deploy
./scripts/wealth-os production deploy
./scripts/wealth-os production ps
./scripts/wealth-os production logs [service]
./scripts/wealth-os production health
```

Makefile 的 `staging-deploy` 和 `production-deploy` 只是快捷转发；高级参数直接使用统一 CLI。

## Compose 分层

| 文件 | 职责 |
| --- | --- |
| `compose.yml` | PostgreSQL、Redis、API、Data Worker/Scheduler、Research Worker/Scheduler、Web，以及迁移期仍待清理的 Broker Worker/Scheduler 定义 |
| `compose.deploy.yml` | Caddy 和可选 ClickHouse、MinIO、监控拓扑 |
| `compose.staging.yml` | staging 环境覆盖 |
| `compose.production.yml` | production 环境覆盖 |

staging 与 production 部署在独立服务器，使用相同 Caddy 拓扑和 `80/443` 入口。数据库、Redis、Data Worker/Scheduler、ClickHouse、MinIO、Prometheus 和 Grafana 默认只在 Compose 网络中可见；Research Worker/Scheduler 仅在启用研究执行 profile 时运行。Broker Worker/Scheduler 与 connector profile 属于待退役历史能力，不得进入新的 staging/production 拓扑。

`research-worker` 使用与 API 相同的不可变镜像，但以固定非 root 用户运行独立 Celery 进程，默认只消费 `research` 队列、并发数为 1。Worker 先从数据库准备经筛选的行情和数据平台 JSON 快照，再启动一次性子进程；子进程不继承数据库、Redis、JWT、数据源或外部连接凭证，并限制墙钟时间、CPU、进程数、文件描述符、输入/输出体积以及 Linux 下的地址空间。策略运行期不能回查数据库，字面量 `set_benchmark(...)` 会在执行前通过 AST 提取并预加载。

production API 使用 UID 10001，Web 使用 node/UID 1000；两者根文件系统只读，只通过受控 tmpfs 写运行缓存。Sandbox Gateway 单独安装 `docker-cli` 并因访问 Docker socket 显式以 root 运行，但保持只读根、内部网络、固定协议和独立 profile。任何把 Docker socket 挂入 API、Worker 或 Web 的改动都应阻断发布。

API production 镜像直接执行冻结环境中的 `.venv/bin/uvicorn`；不要改回 `uv run`，否则 `uv` 会尝试在只读 home 创建缓存，导致 `read_only: true` 容器启动失败。

`research-scheduler` 负责每日绩效重建和每分钟检查陈旧研究 heartbeat：未达到最大尝试次数的任务回到 `queued` 并重新投递，耗尽尝试次数的任务进入 `timed_out`。它不负责正式数据维护，因此停用 `research-execution` profile 不会中断官方汇率更新。

`data-worker` 只消费 `data` 核心队列；`data-scheduler` 默认每周二 08:30（Asia/Shanghai）投递 Federal Reserve H.10 FX 增量同步，在工作日 08:45、09:20、12:50 投递 A 股停复牌同步，在每日 07:30 投递策略健康扫描，并每 5 分钟唤醒一次到期告警重试。原文归档默认关闭；启用 `DOCUMENT_ARCHIVE_ENABLED` 后同样每 5 分钟投递一次公告 PDF 扫描。FX 回看 45 天，停复牌回看 7 天；对应开关和窗口为 `FX_AUTO_SYNC_*`、`TRADING_STATUS_AUTO_SYNC_*`、`STRATEGY_HEALTH_SCAN_*` 与 `DOCUMENT_ARCHIVE_*`。两者是始终运行的核心服务，不依赖 `research-execution` profile。Data Worker 仅接收数据库、Redis、数据源凭证、策略健康 webhook secret、归档对象存储凭证和核心任务配置，不接收 JWT、券商密钥或研究沙箱凭证；Data Scheduler 不接收 TuShare token、webhook secret 或对象存储凭证，只接收归档开关和主机白名单以完成配置校验。任务、不可变数据、质量问题、血缘、策略健康批次、告警投递和原文归档状态以 PostgreSQL 为事实来源，发布健康检查会定向 ping `data-worker`。

公告 PDF 归档使用与研究制品相同的本地/S3 存储配置。production/staging 启用前必须注入 S3 凭证和精确小写主机白名单，确认 Data Worker 到白名单站点的受控 HTTPS 出口，并完成正常 PDF、超限文件、伪造媒体类型、跨主机重定向、私网 DNS 和上游超时演练。归档后正文提取在无应用 secret 的受限 `pypdf` 子进程中执行；还应演练损坏 PDF、加密 PDF、页数/字符截断、超时、纯扫描件 `requires_ocr` 和重试恢复。不要将 `DOCUMENT_ARCHIVE_ALLOWED_HOSTS` 配置为通配符，也不要为了通过抓取而关闭 TLS 或扩大到 CDN 全域。

策略健康任务按 `policy_version + scheduled_for` 日级幂等。每个活动用户 Python 版本只保存
一条批次检查：`attention` 仅要求人工复核，`blocked` 会保留原始 findings、写入系统审计，
并自动暂停新的研究采用和作为人工投资决策输入的资格，但不会自动恢复。历史实现若仍写入
名为“交易准入”或 live admission 的兼容状态，该字段只属于待审计的迁移数据，不代表
WealthOS 支持外部交易，也不得据此开放券商连接或订单入口；其调用图和运行时处置由
`P00-G02-T03`、`P00-G02-T05` 完成。异常批次保存为 `failed` 并让 Celery 任务失败；同日
人工重试会复用该批次并继续未完成版本。排障时检查 `data-scheduler` 是否投递
`wealth_quant.strategy_health.scan`、`data-worker` 是否注册并执行任务，以及
`strategy_health_scan_runs.error_message`；修复原因后重试任务，不能直接改数据库状态或
跳过人工恢复。

连续失败告警默认关闭。目标环境启用前必须从 secret manager 注入 `STRATEGY_HEALTH_ALERT_WEBHOOK_URL` 和至少 32 位的 `STRATEGY_HEALTH_ALERT_WEBHOOK_SECRET`，将阈值保持为 2 或按运维窗口显式调整。达到阈值时只为该失败周期创建一次 `failure_threshold_reached`，扫描恢复后创建一次 `recovered`；原始异常、用户邮箱、策略源码和 findings 不会发送到外部。接收端使用 `X-WealthQuant-Timestamp + "." + 原始 JSON body` 和 `X-WealthQuant-Signature: sha256=<hex>` 验签，并以 `X-WealthQuant-Event-Id` 去重。非 2xx 或网络失败按 5 分钟起始的指数退避重试，耗尽次数后系统状态显示“投递失败”，不得通过修改数据库伪造成功。

上线演练应依次验证：第一次失败不告警；第二个不同计划日失败只生成一个 incident；接收端重复 event ID 不重复通知；503 后投递记录进入等待重试；恢复扫描产生 recovery；关闭接收端直到耗尽重试后，设置中心显示失败且数据库保留响应状态、尝试次数、端点指纹和载荷哈希。演练期间只使用专用测试路由，完成后轮换 webhook secret。

`broker-worker`、`broker-scheduler`、broker connector、connection webhook、live admission
和 credential envelope 都属于 WealthQuant 历史交易实现。最终 WealthOS 不处理券商登录、
凭证或写接口。staging/production 不得启用相关 profile、队列、调度、endpoint、token 或
master key；发布检查应验证这些能力不可达且没有外部网络写权限。

只读离线账单导入仍由普通 API/Task 路径处理，不要求运行 broker 服务。历史服务的代码、
数据和环境变量将在完成调用图、历史事实迁移和用户批准后退役；当前处置顺序见
[开发主计划 P00](../project/wealth-os-development-plan.md#6-p00基线边界与产品验证)。

development/test 默认使用无凭证子进程沙箱。staging/production 的 `research-execution` profile 会同时启动 Research Worker、Scheduler 和独立 Sandbox Gateway：Worker 不持有 Docker socket，Gateway 是唯一容器控制面；每次研究运行使用无网络、只读、非 root、无挂载且限资源的独立容器。

部署环境默认 `RESEARCH_EXECUTION_ENABLED=false`。只有在独立 Gateway 镜像已推送、`/ready` 通过，并完成断网、超时、取消和残留容器清理演练后，才可将其改为 `true` 并启用 profile：

```bash
./scripts/wealth-os staging up --profile research-execution
```

Gateway 挂载 Docker socket，因此只能运行固定命令和固定研究镜像，不接收镜像名、命令、挂载或网络参数。不得把 Gateway 端口发布到宿主机或公网。

Qlib 原生研究使用与普通研究镜像分离的 `QLIB_SANDBOX_IMAGE`。该镜像必须由 `infra/docker/api.Dockerfile` 的 `qlib-sandbox` target 构建，固定 `pyqlib==0.9.7`，并与 API、Gateway 一起推送为同一发布版本：

```bash
docker build --target qlib-sandbox \
  -t "${QLIB_SANDBOX_IMAGE}" \
  -f infra/docker/api.Dockerfile .
docker push "${QLIB_SANDBOX_IMAGE}"
```

`pyqlib==0.9.7` 当前只提供 Linux x86_64 wheel，不提供 Linux arm64 wheel。因此
`qlib-sandbox` target 会在非 `linux/amd64` 目标上失败关闭；Qlib production 镜像必须在
受控的 `linux/amd64` 构建机生成并按 digest 部署。普通 API/Web 和不含 Qlib 原生冒烟的核心
test 镜像仍可在 arm64 构建，不能通过架构模拟或跳过记录伪造 Qlib 准入。

启用 `research-execution` profile 前必须确认最终 Compose 中 `SANDBOX_QLIB_CONTAINER_IMAGE` 等于审核过的镜像 tag/digest，并单独演练 Qlib 成功、版本不匹配、超时、内存超限和取消。Gateway 只在任务类型为 `qlib_workflow` 时选择该镜像；普通 Python 研究继续使用 `API_IMAGE`。Qlib 容器同样无网络、只读、非 root、无挂载且不接触应用 secret，临时 Recorder 不挂载到宿主机。

固定 project name：

```text
wealth-os-staging
wealth-os-production
```

新模板通过 `WEALTH_OS_COMPOSE_PROJECT_PREFIX=wealth-os` 使用上述命名。由 WealthQuant
原地升级的环境若没有该变量，会继续使用 `wealth-quant-<environment>`，避免 PostgreSQL、
Redis 和制品命名卷因 project name 变化而脱离。不得只修改此前缀来迁移运行中环境；应先完成
备份，核对卷和对象存储，再按独立迁移方案切换。`scripts/wealth-quant` 仅作为弃用兼容入口，
会明确提示迁移并强制使用旧前缀。

完整设计取舍见[Compose 架构档案](../archive/2026-07-14-compose-runtime-architecture.md)。

## 环境文件

部署环境必须提供真实文件，不回退 example：

```text
.env.staging
.env.production
```

建议从模板复制后设置权限：

```bash
cp .env.staging.example .env.staging
chmod 600 .env.staging
```

CLI 会拒绝缺失必填项、示例 secret、过短 JWT key、错误 `APP_ENV`，以及未显式设为 `false` 的 `BROKER_LIVE_TRADING_ENABLED`。字段说明见[配置参考](../reference/configuration.md)。

## 镜像交付

环境文件指定不可变版本镜像：

```dotenv
APP_VERSION=1.2.3
API_IMAGE=ghcr.io/example/wealth-os-api:1.2.3
WEB_IMAGE=ghcr.io/example/wealth-os-web:1.2.3
```

默认部署拉取镜像：

```bash
./scripts/wealth-os staging deploy
./scripts/wealth-os production deploy
```

仅在明确需要目标机从当前源码构建时使用：

```bash
./scripts/wealth-os staging deploy --local-build
```

`--local-build` 使用环境文件中的相同 tag，并以 `--pull never` 启动，防止刚构建的镜像被远端覆盖。

API 镜像可跨环境复用。`NEXT_PUBLIC_API_BASE_URL` 在 Next.js build 时固化；公开 API 地址不同时，staging 和 production 必须分别构建 Web 镜像。

## 可选 profiles

- `analytics`：ClickHouse。
- `object-storage`：MinIO。
- `monitoring`：Prometheus 与 Grafana。

`--profile` 可重复传入，并作用于配置、拉取、构建、启动和状态查询：

```bash
./scripts/wealth-os staging deploy \
  --profile object-storage \
  --profile monitoring \
  --profile analytics
```

使用内置 MinIO 时，先创建环境文件中 `ARTIFACT_S3_BUCKET` 指定的 bucket，再开启研究执行。外部 S3 则将 `ARTIFACT_S3_ENDPOINT_URL` 指向已完成 bucket、生命周期、备份和最小权限策略配置的端点。部署 CLI 会拒绝 staging/production 使用本地制品目录。

## 发布流程

`deploy` 按固定顺序执行：

1. 检查 Docker、Compose、环境文件和必填变量。
2. 解析最终 Compose 配置。
3. 拉取镜像，或在 `--local-build` 模式构建。
4. 已存在 PostgreSQL 时执行备份；首次部署明确记录跳过。
5. 启动 PostgreSQL、Redis 并等待健康。
6. 使用新 API 镜像执行 `alembic upgrade head`。
7. 启动 API、Web、Caddy 和已批准 profiles；当前部署环境不启用 `research-execution`。
8. 从容器网络检查 API、Web、Caddy 与服务健康。
9. 输出环境、版本、镜像和容器摘要。

发布前后检查见[发布验收](release-validation.md)，备份要求见[备份与恢复](backup-recovery.md)。

## 高影响操作

production 的 `down` 和 `restart` 要求显式确认：

```bash
./scripts/wealth-os production down --confirm-production
./scripts/wealth-os production restart --confirm-production
```

`deploy` 本身是明确发布动作，可供 CI 非交互调用，不额外要求确认参数。

## 失败处理

任一步失败会返回非零状态并保留容器、卷、日志和镜像，不自动 `down`、回滚镜像或回滚数据库。先执行：

```bash
./scripts/wealth-os <environment> ps
./scripts/wealth-os <environment> logs
./scripts/wealth-os <environment> health
```

API 健康检查会实时验证 PostgreSQL、Redis 和制品存储。数据库失败时 `/health` 返回 HTTP 503，Compose 和部署命令应视为发布阻断；Redis 或制品存储异常时返回 HTTP 200、整体状态 `DEGRADED`，应先暂停新的研究任务或制品操作并排查对应组件，不要通过反复重启 API 掩盖依赖故障。

处置顺序：确认失败阶段，保存日志和版本信息，判断数据迁移是否发生，再决定重试、修复前进或按演练方案恢复。不得在未知数据库状态下直接切换旧镜像。

异步任务故障时分别检查：

```bash
./scripts/wealth-os <environment> logs data-worker
./scripts/wealth-os <environment> logs data-scheduler
./scripts/wealth-os <environment> logs research-worker
./scripts/wealth-os <environment> logs research-scheduler
./scripts/wealth-os <environment> logs sandbox-gateway
./scripts/wealth-os <environment> logs api
./scripts/wealth-os <environment> ps
```

development 中 Redis 或 Worker 暂时不可用时，新异步请求返回 `503` 并保留失败 `JobRun`；Worker 异常退出后，Scheduler 默认在 heartbeat 超过 300 秒时回收，最多执行 2 次。部署环境若未显式开启强隔离执行开关则返回 `403`。同步 Python 研究端点已经移除，不能绕过队列降级为 API 进程内执行。

## GitHub Actions 与兼容入口

CI 使用 `./scripts/wealth-os test verify`，生产 workflow 使用 `./scripts/wealth-os production deploy`。production env file 优先读取 GitHub Environment secret `WEALTH_OS_PRODUCTION_ENV`，迁移期兼容 `WEALTH_QUANT_PRODUCTION_ENV`，并在 self-hosted runner 上设置为 `600`；完成切换后应删除旧 secret。

`scripts/ops/deploy_local.sh` 和 `scripts/ops/healthcheck.sh` 仅为过渡包装器；新自动化和人工操作直接使用统一 CLI。
