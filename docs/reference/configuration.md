# 配置参考

类型：契约参考
状态：维护中
最后核验：2026-07-19
权威范围：环境文件加载、核心变量、安全级别和 Compose 配置入口

## 环境文件

| 环境 | 默认文件 | 缺失行为 |
| --- | --- | --- |
| development | `.env.development` | 回退 `.env.development.example` |
| test | `.env.test` | 回退 `.env.test.example` |
| staging | `.env.staging` | 失败，不允许回退 example |
| production | `.env.production` | 失败，不允许回退 example |

可用 `--env-file <path>` 显式覆盖。staging/production 仍执行必填项、弱 secret、`APP_ENV` 和实盘开关检查。

## 核心变量

| 变量 | 作用域 | 说明 |
| --- | --- | --- |
| `APP_ENV` | 全部 | 必须与 CLI 选择的环境一致 |
| `APP_VERSION` | 全部 | 应用/镜像版本标识 |
| `API_IMAGE` | Compose | API 镜像完整名称和 tag |
| `SANDBOX_GATEWAY_IMAGE` | Compose | 独立 Sandbox Gateway 镜像完整名称和 tag |
| `QLIB_SANDBOX_IMAGE` | Compose/Gateway | 固定 pyqlib 0.9.7 的独立研究镜像；部署环境必须使用不可变 tag 或 digest |
| `WEB_IMAGE` | Compose | Web 镜像完整名称和 tag |
| `DATABASE_URL` | API | SQLAlchemy 数据库连接 |
| `POSTGRES_DB` | PostgreSQL | 数据库名 |
| `POSTGRES_USER` | PostgreSQL | 数据库用户 |
| `POSTGRES_PASSWORD` | PostgreSQL | secret，不得提交 |
| `REDIS_URL` | API/Worker | Redis 与 Celery broker 连接 |
| `CELERY_RESEARCH_QUEUE` | API/Worker | 研究任务队列名，默认 `research` |
| `CELERY_DATA_QUEUE` | Data Worker/Scheduler | 自动数据维护任务队列名，默认 `data` |
| `CELERY_BROKER_QUEUE` | Broker Worker/Scheduler | 券商账户对账队列名，默认 `broker` |
| `BROKER_RECONCILIATION_SCAN_INTERVAL_SECONDS` | Broker Scheduler | 到期账户绑定扫描间隔，默认 900 秒，不能小于 60 秒 |
| `BROKER_FX_SCAN_INTERVAL_SECONDS` | Broker Scheduler | 活动券商换汇提交与结算轮询间隔，默认 15 秒，不能小于 5 秒 |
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
| `CELERY_TASK_SOFT_TIME_LIMIT_SECONDS` | Worker | 软超时，默认 840 秒 |
| `CELERY_TASK_TIME_LIMIT_SECONDS` | Worker | 强制终止超时，默认 900 秒，必须大于软超时 |
| `RESEARCH_SANDBOX_BACKEND` | API/Worker | `subprocess` 或 `gateway`；部署环境使用 `gateway` |
| `RESEARCH_EXECUTION_ENABLED` | API | 部署环境源码执行总开关，默认 `false` |
| `RESEARCH_ENVIRONMENT_ID` | Worker | 不可变研究镜像 digest 或版本标识，参与 `environment_hash` |
| `RESEARCH_SANDBOX_GATEWAY_URL` | API/Worker | Gateway 内网地址 |
| `RESEARCH_SANDBOX_GATEWAY_TOKEN` | API/Worker/Gateway | 至少 32 字符的内部认证 secret |
| `RESEARCH_SANDBOX_TIMEOUT_SECONDS` | Worker | 单次沙箱墙钟时间上限，默认 120 秒 |
| `RESEARCH_SANDBOX_CPU_SECONDS` | Worker | 单次沙箱 CPU 时间上限，默认 120 秒 |
| `RESEARCH_SANDBOX_MEMORY_MB` | Worker | Linux 子进程地址空间上限，默认 1024 MB |
| `RESEARCH_SANDBOX_INPUT_LIMIT_BYTES` | Worker | 单次输入快照上限，默认 64 MiB |
| `RESEARCH_SANDBOX_OUTPUT_LIMIT_BYTES` | Worker | 单次沙箱结果文件上限，默认 16 MiB |
| `RESEARCH_JOB_MAX_ATTEMPTS` | API | 研究任务最大执行次数，默认 2 |
| `RESEARCH_JOB_STALE_AFTER_SECONDS` | Scheduler | heartbeat 陈旧阈值，默认 300 秒 |
| `SANDBOX_GATEWAY_CONCURRENCY` | Gateway | 同时运行的研究容器数，个人部署默认 1 |
| `SANDBOX_CONTAINER_CPUS` | Gateway | 单个研究容器 CPU 配额，默认 1 |
| `SANDBOX_CONTAINER_PIDS_LIMIT` | Gateway | 单个研究容器进程数上限，默认 64 |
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

S&P Global GICS 不使用仓库环境变量保存供应商账号或文件。管理员在 DataHub provider
`sp_global_gics` 中配置非秘密的 `license_reference` 与 `delivery_channel`，原始授权文件通过
受控导入请求短暂解析且不持久化。供应商下载凭证、SFTP/cloud delivery 密钥和原始交付文件仍由
目标环境的 secret manager 与受限文件落地区管理，不得写入 provider config；完整契约见
[GICS 授权分类导入](gics-classification-import.md)。
| `BROKER_LIVE_TRADING_ENABLED` | API | 所有示例与当前部署必须为 `false` |
| `BROKER_EVENT_WEBHOOK_SECRET` | API | 仅供 development/test 兼容旧回调地址的全局 HMAC-SHA256 密钥；production 不接受该配置作为实盘准入 |
| `BROKER_CONNECTION_WEBHOOK_SECRETS` | API | connection ID 到 1–2 把 HMAC-SHA256 密钥的 JSON 映射；第一把为当前密钥，第二把仅用于无中断轮换窗口，每把至少 32 位 |
| `BROKER_EVENT_WEBHOOK_TOLERANCE_SECONDS` | API | 券商回调时间戳允许偏差，默认 300 秒，不能小于 30 秒 |
| `BROKER_CONNECTOR_ENDPOINTS` | Broker Worker | connection ID 到独立 connector HTTPS 根地址的 JSON 映射；地址不得含用户信息、query 或 fragment |
| `BROKER_CONNECTOR_TOKENS` | Broker Worker | 与 endpoint 完全同键的 Bearer token JSON 映射；每个 token 至少 32 位并自动脱敏 |
| `BROKER_CONNECTOR_TIMEOUT_SECONDS` | Broker Worker | 只读账户补拉超时，默认 15 秒 |
| `BROKER_CONNECTOR_RESPONSE_LIMIT_BYTES` | Broker Worker | 标准化账户快照响应上限，默认 4 MiB |
| `IBKR_CONNECTOR_*` | 遗留兼容代码 | 已退出真实交易支持范围；所有环境均不得为 production 配置，待代码清理后删除 |
| `BROKER_CREDENTIAL_MASTER_KEYS` | API/Broker Worker | 1–3 个版本化 AES-256 主密钥的 JSON 映射；值为 32 字节 URL-safe Base64，只从 secret manager 注入 |
| `BROKER_CREDENTIAL_CURRENT_KEY_ID` | API/Broker Worker | 新凭证与数据密钥重包裹使用的当前主密钥版本，必须存在于主密钥映射 |
| `NEXT_PUBLIC_API_BASE_URL` | Web build | 浏览器可见 API 地址，构建时固化 |
| `CADDY_WEB_HOST` | deploy | Web 对外 host |
| `CADDY_API_HOST` | deploy | API 对外 host |
| `CADDY_EMAIL` | deploy | TLS 联系邮箱 |

完整变量集合以四份 `.env.*.example`、`compose*.yml` 和 `app/core/config.py` 为准。本表只承担跨组件核心变量导航。

## 研究数值运行时固定项

以下变量是研究镜像和沙箱的资源隔离不变量，不是面向策略作者的调优开关：

| 变量 | 固定值 | 作用 |
| --- | --- | --- |
| `NUMBA_CACHE_DIR` | `/tmp/numba-cache` | 让 vectorbt/Numba 在只读镜像中使用任务级可写临时缓存；缓存不作为研究制品持久化 |
| `OPENBLAS_NUM_THREADS`、`BLIS_NUM_THREADS`、`MKL_NUM_THREADS`、`OMP_NUM_THREADS` | `1` | 禁止 BLAS/OMP 根据宿主 CPU 数量创建隐式线程池 |
| `NUMBA_NUM_THREADS`、`NUMEXPR_NUM_THREADS`、`VECLIB_MAXIMUM_THREADS` | `1` | 限制 JIT、表达式执行和 Apple Accelerate 的内部并行 |

这些值同时由镜像、Compose、普通研究子进程和 Sandbox Gateway 强隔离容器设置。扩容应增加经过容量评估的 Research Worker 并发，不能在单个受限沙箱内提高这些值；强行覆盖可能触发进程上限、内存争用或不可复现的运行时差异。

## 安全分级

### Secret

数据库密码、JWT key、数据源 token、对象存储凭证、Grafana 密码和券商凭证属于 secret：

- 不提交 Git。
- 不进入 `NEXT_PUBLIC_*`。
- 不作为 Docker build arg。
- 不完整输出到日志或错误信息。
- staging/production 文件权限建议为 `600`。

连接级券商回调密钥只能由 secret manager 生成并注入 API 容器，示例结构如下：

```dotenv
BROKER_CONNECTION_WEBHOOK_SECRETS='{"39f481f9-dba8-4f4b-a95d-f06d9f37c908":["current-secret-at-least-32-characters","previous-secret-at-least-32-characters"]}'
```

轮换时先把新密钥置于数组首位、旧密钥保留在第二位；adapter 切换并确认旧签名流量归零后删除旧密钥。不得长期保留两把密钥，也不得在连接之间复用密钥。

独立 connector 配置同样以 connection ID 隔离：

```dotenv
BROKER_CONNECTOR_ENDPOINTS='{"39f481f9-dba8-4f4b-a95d-f06d9f37c908":"https://broker-agent.internal"}'
BROKER_CONNECTOR_TOKENS='{"39f481f9-dba8-4f4b-a95d-f06d9f37c908":"connector-token-at-least-32-characters"}'
```

production 强制使用 HTTPS。connector token 只授予标准化只读快照接口；交易命令需要单独的最小权限协议和准入，不能复用该 token。

真实交易 connector 只允许 QMT（miniQMT）和 PTrade。核心系统继续使用 connection ID 隔离的 `BROKER_CONNECTOR_ENDPOINTS` / `BROKER_CONNECTOR_TOKENS` 主动补拉；独立 Windows agent 只接收 `QMT_CONNECTOR_INTERNAL_TOKEN` / `QMT_CONNECTOR_ALLOWED_ACCOUNTS` 或对应的 `PTRADE_*` 变量，不接收数据库、PostgreSQL、Redis、JWT、Celery、券商凭证主密钥、核心回调密钥或研究环境变量。当前原生 SDK bridge 尚未完成，这些变量只配置安全控制面，不能作为生产支持证明；完整规则见[真实交易接入边界](../operations/qmt-ptrade-connectors.md)。遗留 `IBKR_CONNECTOR_*` 即使仍出现在示例或代码中，也不代表可配置或受支持。

券商登录或交易凭证采用应用层信封加密。每条凭证使用随机 256-bit 数据密钥和独立 nonce，数据密钥再由版本化主密钥包裹；`connection_id + key_name` 作为附加认证数据，密文不能在连接或字段之间互换。主密钥示例生成方式：

```bash
python -c 'import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))'
```

生成结果只写入 secret manager，不写入仓库、数据库迁移、命令历史共享记录或工单。配置结构如下，key ID 应使用可审计的版本名：

```dotenv
BROKER_CREDENTIAL_MASTER_KEYS='{"2026-07":"<secret-manager-injected-url-safe-base64>"}'
BROKER_CREDENTIAL_CURRENT_KEY_ID=2026-07
```

密钥映射与 current ID 必须同时配置；不同 key ID 不得复用同一密钥。生产实盘除连接级 Webhook 密钥外，还必须配置该密钥环。Compose 只向 API 和 Broker Worker 注入这两个变量；Research Worker、Research Scheduler、Broker Scheduler 与 Web 不持有主密钥。完整轮换与失钥处置见[券商凭证运行手册](../operations/broker-credentials.md)。

### 公开构建变量

`NEXT_PUBLIC_*` 会进入浏览器制品，只能存放公开配置。`NEXT_PUBLIC_API_BASE_URL` 不同时，staging 与 production 需要分别构建 Web 镜像。

## 校验

```bash
./scripts/wealth-quant <environment> config [--env-file <path>]
```

development/test 可使用默认解析规则；staging/production 应传入对应真实环境文件。预期最终 Compose 配置可解析且不输出 secret。完整发布检查见[发布验收](../operations/release-validation.md)，部署流程与失败处理见[部署手册](../operations/deployment.md)。
