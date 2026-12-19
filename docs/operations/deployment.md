# Docker Compose 部署手册

类型：运行手册
状态：维护中
最后核验：2026-11-25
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

staging 与 production 部署在独立服务器，使用相同 Caddy 拓扑和 `80/443` 入口。数据库、Redis、Data Worker/Scheduler、ClickHouse、MinIO、Prometheus 和 Grafana 默认只在 Compose 网络中可见；Quant Worker/Scheduler 由当前兼容命名的 `research-execution` profile 启动。Broker Worker/Scheduler 与 connector profile 属于待退役历史能力，不得进入新的 staging/production 拓扑。

`research-worker` 是保留服务名的平台 Worker，使用与 API 相同的不可变镜像，以固定非 root 用户运行独立 Celery 进程，并消费配置的研究队列。核心验收追踪 `ProgramRun`、同一 Gateway 与受控执行环境。部署前须实测该镜像的非开发身份和隔离执行接线。[发布验收](release-validation.md)

production API 使用 UID 10001，Web 使用 node/UID 1000；两者根文件系统只读，只通过受控 tmpfs 写运行缓存。M6.11 已删除 Sandbox Gateway、`docker-cli` target 和 Docker socket 挂载；任何把 Docker socket 或任意源码执行能力重新引入 API、Worker 或 Web 的改动都应阻断发布。

API production 镜像直接执行冻结环境中的 `.venv/bin/uvicorn`；不要改回 `uv run`，否则 `uv` 会尝试在只读 home 创建缓存，导致 `read_only: true` 容器启动失败。

`signal-worker` 与研究调度器使用同一部署配置组 `research-execution`，仅消费 `CELERY_RESEARCH_QUEUE` 加 `.signals` 后缀的队列。`CELERY_SIGNAL_CONCURRENCY` 默认 2。先启动专用 Worker 并检查队列订阅，再重启调度器使新路由生效，避免重复运行 Beat。盘前核验、盘后实盘更新、红利周目标和 DDR 特征计算使用该队列。历史回放、因子和其他研究计算继续走研究队列。

`research-scheduler` 负责每日绩效重建和每分钟检查陈旧 Quant Worker heartbeat：未达到最大尝试次数的原生量化任务回到 `queued` 并重新投递，耗尽尝试次数的任务进入 `timed_out`。它不负责正式数据维护，因此停用兼容命名的 `research-execution` profile 不会中断官方汇率更新。

`data-worker` 只消费 `data` 核心队列；`data-scheduler` 默认每周二 08:30（Asia/Shanghai）投递 Federal Reserve H.10 FX 增量同步，在工作日 08:45、09:20、12:50 投递 A 股停复牌同步，在每日 07:30 投递策略健康扫描，并每 5 分钟唤醒一次到期告警重试。原文归档默认关闭；启用 `DOCUMENT_ARCHIVE_ENABLED` 后同样每 5 分钟投递一次公告 PDF 扫描。FX 回看 45 天，停复牌回看 7 天；对应开关和窗口为 `FX_AUTO_SYNC_*`、`TRADING_STATUS_AUTO_SYNC_*`、`STRATEGY_HEALTH_SCAN_*` 与 `DOCUMENT_ARCHIVE_*`。两者是始终运行的核心服务，不依赖 `research-execution` profile。Data Worker 仅接收数据库、Redis、数据源凭证、策略健康 webhook secret、归档对象存储凭证和核心任务配置，不接收 JWT 或券商密钥；Data Scheduler 不接收 TuShare token、webhook secret 或对象存储凭证，只接收归档开关和主机白名单以完成配置校验。任务、不可变数据、质量问题、血缘、策略健康批次、告警投递和原文归档状态以 PostgreSQL 为事实来源，发布健康检查会定向 ping `data-worker`。

公告 PDF 归档使用与研究制品相同的本地/S3 存储配置。production/staging 启用前必须注入 S3 凭证和精确小写主机白名单，确认 Data Worker 到白名单站点的受控 HTTPS 出口，并完成正常 PDF、超限文件、伪造媒体类型、跨主机重定向、私网 DNS 和上游超时演练。归档后正文提取在无应用 secret 的受限 `pypdf` 子进程中执行；还应演练损坏 PDF、加密 PDF、页数/字符截断、超时、纯扫描件 `requires_ocr` 和重试恢复。不要将 `DOCUMENT_ARCHIVE_ALLOWED_HOSTS` 配置为通配符，也不要为了通过抓取而关闭 TLS 或扩大到 CDN 全域。

策略健康任务按 `policy_version + scheduled_for` 日级幂等。每个活动用户 Python 版本只保存
一条批次检查：`attention` 仅要求人工复核，`blocked` 会保留原始 findings、写入系统审计，
并自动暂停新的研究采用和作为人工投资决策输入的资格，但不会自动恢复。历史实现若仍写入
名为“交易准入”或 live admission 的兼容状态，该字段只属于待审计的迁移数据，不代表
WealthOS 支持外部交易，也不得据此开放券商连接或订单入口；其历史调用图和当前隔离状态见
[遗留外部执行清单](../project/wealth-os-legacy-execution-inventory.md)。异常批次保存为 `failed` 并让 Celery 任务失败；同日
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
数据和环境变量将在完成调用图、历史事实迁移和用户批准后退役；当前处置条件见
[遗留执行最终处置清单](../project/wealth-os-legacy-execution-disposition.md)。

WealthOS 在所有环境均不执行任意 Python 源码。staging/production 的兼容命名 `research-execution`
profile 只启动 Quant Worker 与 Scheduler；启用前必须确认固定 WealthQuant wheel、公共契约、runtime 卷、
Qlib 可选依赖和 stale recovery 均通过验收：

```bash
./scripts/wealth-os staging deploy --profile research-execution
```

原生 Qlib 唯一通过 `quant_qlib_workflow` 交给安装 WealthQuant `qlib` extra 的 Quant Worker。本地
Python 研究则直接安装并导入 WealthQuant，不经过 WealthOS API 或 Worker。

固定 project name：

```text
wealth-os-staging
wealth-os-production
```

新模板与 CLI 缺省值都通过 `WEALTH_OS_COMPOSE_PROJECT_PREFIX=wealth-os` 使用上述命名。旧 project
不得靠隐式前缀回退继续运行，也不得只修改此前缀来迁移运行中环境；应先完成备份，核对数据库、
角色、卷和对象存储，再按独立迁移方案切换。`scripts/wealth-quant` 仅作为弃用兼容入口，会明确提示
迁移并强制使用 `wealth-os` 前缀。

Compose 的当前设计取舍以本节、当前 Compose 文件和配置测试为准。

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

环境文件指定不可变 API/Worker 镜像，以及发布方交付并经宿主准入的 WealthQuant release/v2 包。替换示例中的摘要与路径：

```dotenv
APP_VERSION=1.2.3
API_IMAGE=ghcr.io/example/wealth-os-api@sha256:<api-image-digest>
WEB_IMAGE=ghcr.io/example/wealth-os-web:1.2.3
WEALTH_QUANT_RELEASE_BUNDLE=/secure/releases/wealth-quant/0.2.0
WEALTH_QUANT_RELEASE_VERSION=0.2.0
WEALTH_QUANT_RELEASE_WHEEL_SHA256=<wheel-sha256>
WEALTH_QUANT_RELEASE_MANIFEST_SHA256=<release-manifest-sha256>
```

默认部署拉取镜像：

```bash
./scripts/wealth-os staging release-check
./scripts/wealth-os staging deploy
./scripts/wealth-os production deploy
```

`release-check` 核对发布清单、wheel 与实际解析的 Compose 角色。它在拉取镜像和数据库操作前结束，拒绝仅供内部验证的包。非开发应用启动和迁移统一使用 `deploy`。在独立构建环境生成并验收镜像，再使用仓库 digest 部署。

候选 API 镜像已按 digest 存在于当前 Docker 主机时，可在停写前追加镜像探针。

```bash
./scripts/wealth-os staging release-check --verify-image --env-file /secure/path/.env.staging
```

探针复用 `deploy` 的镜像检查，在禁网、只读的临时容器核对实际安装的 WealthQuant 归档、Gateway 兼容性和 ProgramRun 执行目录。探针禁止自动拉取镜像，缺少候选镜像时会失败。目标存储、凭证、真实 Worker 执行、升级及恢复按[发布验收](release-validation.md)单独验证。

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

部署前须确认批准记录覆盖精确包、镜像与环境，并记录 PostgreSQL、量化 runtime、结果库、远端制品及 secret 引用的恢复点。对已有环境，关闭流量入口和调度派发，排空在途运行，停止旧 API、Worker 和调度器。保持该停写窗口直到新版本验收。实际切换通过 `deploy` 执行。

1. 校验 WealthQuant 发布清单和 wheel 的固定 SHA-256，及 Compose 实际解析的盘点、授权、镜像、队列和数据库连接配置。API、Worker、Scheduler 使用同一组切换准入字段，制品初始化使用同一 API 镜像。
2. 拉取候选镜像。在无网络的临时容器内核对安装归档的版本和 SHA-256，再调用同一个 Gateway 与 ProgramRun 执行环境目录。
3. 检查旧 API、Worker、Scheduler 已退出。检查 PostgreSQL 客户端与未终结 ProgramRun，备份现有数据库。数据库容器停止或存在未接入的旧卷时失败关闭。
4. 启动或确认 PostgreSQL 与 Redis 健康。
5. 使用新 API 镜像中的 Alembic 执行 `upgrade head` 和 `current --check-heads`。
6. 启动 API、Web、Caddy 和已批准 profiles。记录实际角色镜像 digest 及运行闭环。
7. 从容器网络检查 API、Web、Caddy 与服务健康，并输出环境、版本、镜像和容器摘要。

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

API 健康检查会实时验证 PostgreSQL、Redis 和制品存储。数据库失败时 `/health` 返回 HTTP 503，Redis 或制品存储异常时可能返回 HTTP 200 和 `DEGRADED`。发布健康检查要求 `OK` 以及匹配的环境与版本。出现降级时保持发布阻断并排查对应组件。

处置顺序：确认失败阶段，保存日志和版本信息，判断数据迁移是否发生，再决定重试、修复前进或按演练方案恢复。不得在未知数据库状态下直接切换旧镜像。

迁移后需回滚时，保持写入停止，保留升级后的数据库、制品与审计，向新目标恢复升级前的同一数据库与制品恢复点。按当时的 API/Worker digest 和配置完成读回和运行验收，再切换流量。恢复点之后的写入须由业务确认如何保留或补录。详见[备份与恢复](backup-recovery.md)。

异步任务故障时分别检查：

```bash
./scripts/wealth-os <environment> logs data-worker
./scripts/wealth-os <environment> logs data-scheduler
./scripts/wealth-os <environment> logs research-worker
./scripts/wealth-os <environment> logs signal-worker
./scripts/wealth-os <environment> logs research-scheduler
./scripts/wealth-os <environment> logs api
./scripts/wealth-os <environment> ps
```

development 中 Redis 或 Worker 暂时不可用时，新异步请求返回 `503` 并保留失败 `JobRun`；Worker 异常退出后，Scheduler 默认在 heartbeat 超过 300 秒时回收，最多执行 2 次。同步 Python 研究端点已经移除，不能绕过 QuantGateway 将源码或旧任务降级为 API 进程内执行。

## GitHub Actions 与兼容入口

CI 使用 `./scripts/wealth-os test verify`。发布 workflow 在同一次运行中先使用 staging environment 的
`WEALTH_OS_STAGING_ENV` 执行 `./scripts/wealth-os staging deploy`；只有部署、迁移和健康检查全部成功，
才进入受保护的 production environment。production 使用 `WEALTH_OS_PRODUCTION_ENV`，迁移期兼容
`WEALTH_QUANT_PRODUCTION_ENV`。两个环境文件均在 self-hosted runner 上设置为 `600`，并通过
Git commit、`APP_VERSION` 与 `API_IMAGE` 的组合 SHA-256 证明 production 接收的正是 staging 验证过的
后端候选版本；完成切换后应删除旧 secret。Web 镜像可因 build-time API URL 不同而使用环境专属制品，
但两个 job 仍从同一 Git commit checkout。

`scripts/ops/deploy_local.sh` 和 `scripts/ops/healthcheck.sh` 仅为过渡包装器；新自动化和人工操作直接使用统一 CLI。
