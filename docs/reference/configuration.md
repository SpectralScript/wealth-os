# 配置参考

类型：契约参考
状态：维护中
最后核验：2026-08-18
权威范围：环境文件加载、核心变量、安全级别和 Compose 配置入口

## 环境文件

| 环境 | 默认文件 | 缺失行为 |
| --- | --- | --- |
| development | `.env.development` | 回退 `.env.development.example` |
| test | `.env.test` | 回退 `.env.test.example` |
| staging | `.env.staging` | 失败，不允许回退 example |
| production | `.env.production` | 失败，不允许回退 example |

可用 `--env-file <path>` 显式覆盖。staging/production 仍执行必填项、弱 secret、`APP_ENV` 和遗留 broker 能力禁用检查。

## 核心变量

| 变量 | 作用域 | 说明 |
| --- | --- | --- |
| `APP_ENV` | 全部 | 必须与 CLI 选择的环境一致 |
| `APP_VERSION` | 全部 | 应用/镜像版本标识 |
| `WEALTH_OS_COMPOSE_PROJECT_PREFIX` | Compose CLI | Compose project 前缀；新环境使用 `wealth-os`，从旧环境升级且未配置时保留 `wealth-quant` 以避免脱离既有命名卷 |
| `API_IMAGE` | Compose | API 镜像完整名称和 tag |
| `WEB_IMAGE` | Compose | Web 镜像完整名称和 tag |
| `DATABASE_URL` | API | SQLAlchemy 数据库连接 |
| `POSTGRES_DB` | PostgreSQL | 数据库名 |
| `POSTGRES_USER` | PostgreSQL | 数据库用户 |
| `POSTGRES_PASSWORD` | PostgreSQL | secret，不得提交 |
| `REDIS_URL` | API/Worker | Redis 与 Celery broker 连接 |
| `CELERY_RESEARCH_QUEUE` | API/Quant Worker | 量化长任务队列名，默认 `research`；变量名为历史兼容，队列只接受 `quant_*` 任务 |
| `CELERY_DATA_QUEUE` | Data Worker/Scheduler | 自动数据维护任务队列名，默认 `data` |
| `CELERY_BROKER_QUEUE`、`BROKER_*_SCAN_INTERVAL_SECONDS` | 遗留 Broker Worker/Scheduler | 迁移期历史任务配置；staging/production 不得运行，后续删除 |
| `FX_AUTO_SYNC_ENABLED` | Data Scheduler | 是否在每周二 08:30（Asia/Shanghai）自动同步 Federal Reserve H.10 FX，默认 `true` |
| `FX_AUTO_SYNC_LOOKBACK_DAYS` | Data Worker | 每次官方 FX 自动同步的回看天数，默认 45，允许 14–365 |
| `TRADING_STATUS_AUTO_SYNC_ENABLED` | Data Scheduler | 是否在工作日 08:45、09:20、12:50（Asia/Shanghai）自动同步 A 股停复牌状态，默认 `true` |
| `TRADING_STATUS_AUTO_SYNC_LOOKBACK_DAYS` | Data Worker | 每次停复牌自动同步的回看天数，默认 7，允许 1–31 |
| `STRATEGY_HEALTH_SCAN_ENABLED` | Data Scheduler | 是否每日扫描活动用户 Python 策略并执行健康政策，默认 `true` |
| `STRATEGY_HEALTH_SCAN_HOUR` | Data Scheduler | 策略健康扫描小时，Asia/Shanghai 口径，默认 `7`，允许 0–23 |
| `STRATEGY_HEALTH_SCAN_MINUTE` | Data Scheduler | 策略健康扫描分钟，默认 `30`，允许 0–59 |
| `STRATEGY_HEALTH_ALERT_ENABLED` | API/Data Worker | 是否启用连续策略健康扫描失败的外部签名 webhook，默认 `false` |
| `STRATEGY_HEALTH_ALERT_WEBHOOK_URL` | API/Data Worker | 外部告警 HTTPS 地址，不能包含用户信息、query 或 fragment；属于 secret 配置 |
| `STRATEGY_HEALTH_ALERT_WEBHOOK_SECRET` | API/Data Worker | webhook HMAC-SHA256 验签密钥，至少 32 位，不进入数据库、前端或告警载荷 |
| `STRATEGY_HEALTH_ALERT_FAILURE_THRESHOLD` | API/Data Worker | 连续失败触发阈值，默认 `2`，允许 2–30；同一失败周期只创建一次 incident |
| `STRATEGY_HEALTH_ALERT_MAX_ATTEMPTS` | API/Data Worker | 单个告警最大投递次数，默认 `5`，允许 1–10 |
| `STRATEGY_HEALTH_ALERT_TIMEOUT_SECONDS` | Data Worker | 单次 webhook 超时，默认 `5` 秒，允许 1–30 |
| `WEALTH_QUANT_PORTFOLIO_OPTIMIZATION_MODE` | API | 单项组合优化路由：`legacy`（默认）、`shadow` 或 `wealth_quant`；不得把它当全局量化开关 |
| `WEALTH_QUANT_PRODUCTION_INVENTORY_STATUS` | API | M6.1 环境证据分类：默认 `BLOCKED_NO_TARGET`；真实非开发环境只接受盘点后的 `COMPLETE`；`NOT_APPLICABLE_GREENFIELD` 仅允许从未部署 staging/production 的 development |
| `WEALTH_QUANT_CUTOVER_AUTHORIZED` | API | 能力权威切换显式授权，默认 `false`；shadow 不需要也不得借此自动切换 |
| `WEALTH_QUANT_CUTOVER_APPROVAL_REFERENCE` | API | 已批准变更单/审批引用；`wealth_quant` 模式必填 |
| `WEALTH_QUANT_CUTOVER_EVIDENCE_HASH` | API | 已批准 shadow assessment 的 `sha256:` 内容哈希；`wealth_quant` 模式必填 |
| `WEALTH_QUANT_DEVELOPMENT_AUTHORITY_ENABLED` | API/Worker | M6.8 development-only 权威总开关；非 development 启用会阻止启动 |
| `WEALTH_QUANT_DEVELOPMENT_AUTHORITY_CAPABILITIES` | API/Worker | 逗号分隔的精确能力清单；未知或空能力在启用时非法 |
| `WEALTH_QUANT_DEVELOPMENT_AUTHORITY_DECISION_REFERENCE` | API/Worker | 绿地权威决定引用；当前为 `WA-M6.8-DEV-001` |
| `WEALTH_QUANT_DEVELOPMENT_AUTHORITY_EVIDENCE_HASH` | API/Worker | M6.8 决策文件的 `sha256:` 内容哈希；不替代首次非开发部署的 M6.1/shadow 证据 |
| `WEALTH_QUANT_RUNTIME_ROOT` | API/Quant Worker | WealthQuant 本地 runtime 根目录；API 与 Worker 必须挂载同一持久卷，不能指向文件系统根目录 |
| `WEALTH_QUANT_QLIB_PROVIDER_URI` | Quant Worker | native Qlib provider URI；未配置时 Qlib 原生任务失败关闭，不影响其它量化任务 |
| `WEALTH_QUANT_QLIB_REGION` | Quant Worker | Qlib region，仅允许 `cn` 或 `us`，默认 `cn` |
| `CELERY_TASK_SOFT_TIME_LIMIT_SECONDS` | Worker | 软超时，默认 840 秒 |
| `CELERY_TASK_TIME_LIMIT_SECONDS` | Worker | 强制终止超时，默认 900 秒，必须大于软超时 |
| `RESEARCH_JOB_MAX_ATTEMPTS` | API/Quant Worker | 量化长任务最大执行次数，默认 2；变量名为历史兼容 |
| `RESEARCH_JOB_STALE_AFTER_SECONDS` | Quant Scheduler | heartbeat 陈旧阈值，默认 300 秒；变量名为历史兼容 |
| `ARTIFACT_STORAGE_BACKEND` | API/Worker | `local` 或 `s3`；部署环境强制为 `s3` |
| `ARTIFACT_LOCAL_ROOT` | API/Worker | development 本地制品根目录 |
| `ARTIFACT_S3_ENDPOINT_URL` | API/Worker | MinIO 或 S3 兼容端点 |
| `ARTIFACT_S3_REGION` | API/Worker | S3 region，MinIO 默认 `us-east-1` |
| `ARTIFACT_S3_BUCKET` | API/Worker | 研究制品 bucket |
| `ARTIFACT_S3_ACCESS_KEY` | API/Worker | S3 访问 key，属于 secret |
| `ARTIFACT_S3_SECRET_KEY` | API/Worker | S3 secret key，属于 secret |
| `ARTIFACT_DOWNLOAD_LIMIT_BYTES` | API | 单次制品代理下载上限，默认 128 MiB |
| `DOCUMENT_ARCHIVE_ENABLED` | Data Worker/Scheduler | 是否每 5 分钟扫描并归档研究 PDF，默认 `false`；启用时必须同时配置主机白名单 |
| `DOCUMENT_ARCHIVE_ALLOWED_HOSTS` | Data Worker/Scheduler | 逗号分隔的小写精确主机名白名单，不接受端口、通配符或 URL |
| `DOCUMENT_ARCHIVE_MAX_BYTES` | Data Worker | 单个 PDF 最大字节数，默认 16 MiB，允许 1 KiB–64 MiB |
| `DOCUMENT_ARCHIVE_TIMEOUT_SECONDS` | Data Worker | 单次 HTTP 请求超时，默认 10 秒，允许 1–60 秒 |
| `DOCUMENT_ARCHIVE_MAX_ATTEMPTS` | Data Worker | 单个证据版本最大归档尝试次数，默认 3，允许 1–10 |
| `DOCUMENT_ARCHIVE_RETRY_MINUTES` | Data Worker | 失败后的固定重试间隔，默认 30 分钟，允许 1–1440 分钟 |
| `DOCUMENT_EXTRACTION_TIMEOUT_SECONDS` | Data Worker | 单个 PDF 正文提取子进程时限，默认 20 秒，允许 1–120 秒 |
| `DOCUMENT_EXTRACTION_MAX_PAGES` | Data Worker | 单个 PDF 最多解析页数，默认 300，允许 1–1000 |
| `DOCUMENT_EXTRACTION_MAX_CHARS` | Data Worker | 单个解析版本最多保存字符数，默认 1,000,000，允许 1,000–5,000,000；达到上限显式标记截断 |
| `DOCUMENT_EXTRACTION_MAX_ATTEMPTS` | Data Worker | 单个归档与解析器版本组合最大尝试次数，默认 2，允许 1–5；重试间隔沿用归档配置 |
| `JWT_SECRET_KEY` | API | secret；部署环境至少 32 字符 |
| `DATA_SOURCE_CREDENTIAL_SECRET` | API/Data Worker | secret；至少 32 字符，用于加密用户在数据源页面提交的 TuShare Token；不得进入 Web、Scheduler 或日志 |
| `TUSHARE_TOKEN` | API/Data Worker | 仅用于兼容旧部署；新数据源应在页面直接填写 Token |
| `TUSHARE_BASE_URL` | API/Data Worker | TuShare API 地址 |

S&P Global GICS 不使用仓库环境变量保存供应商账号或文件。管理员在受控 GICS 导入配置
`sp_global_gics` 中登记非秘密的 `license_reference` 与 `delivery_channel`，原始授权文件通过
受控导入请求短暂解析且不持久化。供应商下载凭证、SFTP/cloud delivery 密钥和原始交付文件仍由
目标环境的 secret manager 与受限文件落地区管理，不得写入 provider config；完整契约见
[GICS 授权分类导入](gics-classification-import.md)。
| `BROKER_LIVE_TRADING_ENABLED` | 遗留 API | 仅作迁移期失败关闭门禁；所有环境必须为 `false`，后续删除 |
| `BROKER_EVENT_*`、`BROKER_CONNECTION_*` | 遗留 API | 实时券商回调配置；staging/production 必须为空，后续删除 |
| `BROKER_CONNECTOR_*` | 遗留 Broker Worker | 实时 connector 配置；staging/production 必须为空，后续删除 |
| `BROKER_CREDENTIAL_*` | 遗留 API/Broker Worker | 券商登录或交易凭证配置；所有当前环境不得配置，后续删除 |
| `QMT_*`、`PTRADE_*`、`IBKR_*`、`FUTU_*` | 遗留兼容代码 | 不属于 WealthOS 产品支持；不得在 staging/production 配置 |
| `NEXT_PUBLIC_API_BASE_URL` | Web build | 浏览器可见 API 地址，构建时固化 |
| `CADDY_WEB_HOST` | deploy | Web 对外 host |
| `CADDY_API_HOST` | deploy | API 对外 host |
| `CADDY_EMAIL` | deploy | TLS 联系邮箱 |

完整变量集合以四份 `.env.*.example`、`compose*.yml` 和 `app/core/config.py` 为准。本表只承担跨组件核心变量导航。

## Quant Worker 数值运行时固定项

以下变量是 WealthQuant 原生长任务的数值运行时固定项，不是面向策略作者的调优开关：

| 变量 | 固定值 | 作用 |
| --- | --- | --- |
| `NUMBA_CACHE_DIR` | `/tmp/numba-cache` | 让 WealthQuant 的可选 vectorbt/Numba 依赖在只读镜像中使用可写临时缓存；缓存不作为制品持久化 |
| `OPENBLAS_NUM_THREADS`、`BLIS_NUM_THREADS`、`MKL_NUM_THREADS`、`OMP_NUM_THREADS` | `1` | 禁止 BLAS/OMP 根据宿主 CPU 数量创建隐式线程池 |
| `NUMBA_NUM_THREADS`、`NUMEXPR_NUM_THREADS`、`VECLIB_MAXIMUM_THREADS` | `1` | 限制 JIT、表达式执行和 Apple Accelerate 的内部并行 |

这些值由镜像与 Compose 为 Quant Worker 设置。扩容应增加经过容量评估的 Worker 并发，不能通过提高单任务隐式线程数规避容量规划；强行覆盖可能造成资源争用或不可复现的数值差异。WealthOS 不再提供任意 Python 源码执行或 Sandbox 配置。

## 安全分级

### Secret

数据库密码、JWT key、数据源 token、对象存储凭证、Grafana 密码和外部连接凭证属于 secret：

- 不提交 Git。
- 不进入 `NEXT_PUBLIC_*`。
- 不作为 Docker build arg。
- 不完整输出到日志或错误信息。
- staging/production 文件权限建议为 `600`。

### 遗留 broker 配置

所有 `BROKER_*`、`QMT_*`、`PTRADE_*`、`IBKR_*` 和 `FUTU_*` 实时连接、回调、
credential 或交易变量均属于待隔离/退役的历史配置。即使代码或示例环境文件暂时仍含
这些 key，也不得在 staging/production 赋有效值，不得据此启动 connector、broker
profile 或自动任务。

离线历史文件导入不需要券商登录凭证、connector token、webhook secret 或 broker
credential master key。历史配置清理与迁移按
[遗留执行最终处置清单](../project/wealth-os-legacy-execution-disposition.md)执行。

### 公开构建变量

`NEXT_PUBLIC_*` 会进入浏览器制品，只能存放公开配置。`NEXT_PUBLIC_API_BASE_URL` 不同时，staging 与 production 需要分别构建 Web 镜像。

## 校验

```bash
./scripts/wealth-os <environment> config [--env-file <path>]
```

development/test 可使用默认解析规则；staging/production 应传入对应真实环境文件。预期最终 Compose 配置可解析且不输出 secret。完整发布检查见[发布验收](../operations/release-validation.md)，部署流程与失败处理见[部署手册](../operations/deployment.md)。
