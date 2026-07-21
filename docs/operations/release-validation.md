# 发布验收

类型：运维检查表
状态：维护中
最后核验：2026-07-19
权威范围：数据库迁移、部署配置、路由冒烟和发布准入

本文件回答“当前版本能否进入 staging 或 production”。开发期测试方法见[测试指南](../development/testing.md)，实际发布步骤见[部署手册](deployment.md)。

## 准入条件

- [ ] 当前代码、迁移、API 契约、前端类型和文档一致。
- [ ] `./scripts/wealth-quant test verify` 通过。
- [ ] 空库升级、最近迁移回退或等价恢复演练通过。
- [ ] 目标环境 Compose 配置可解析，secret 与镜像 tag 合格。
- [ ] production API/Web 镜像均为非 root、只读根；只允许受控 tmpfs 和业务卷。
- [ ] 启用研究执行时，Sandbox Gateway readiness、成功、超时、取消和残留容器演练通过。
- [ ] 备份成功且恢复路径已在可接受周期内演练。
- [ ] `BROKER_LIVE_TRADING_ENABLED=false`。
- [ ] API 与 Broker Worker 获得同一券商凭证密钥环；Data Worker/Scheduler、Research Worker/Scheduler、Broker Scheduler 和 Web 不含 `BROKER_CREDENTIAL_MASTER_KEYS`。
- [ ] production 实盘配置已验证缺少连接级回调密钥或凭证主密钥环都会 fail-closed。
- [ ] Broker Worker/Scheduler 均已运行，`health` 对 Broker Worker 的定向 ping 通过。
- [ ] Data Worker/Scheduler 均已运行，`health` 对 Data Worker 的定向 ping 通过；关闭研究执行 profile 后官方 FX 和 A 股停复牌调度仍存在。
- [ ] Data Worker 可读取 `TUSHARE_TOKEN`，Data Scheduler、Research/Broker Worker 与 Web 均不含该凭证；工作日 08:45、09:20、12:50 停复牌调度指向 `data` 队列。
- [ ] connection-scoped Webhook 使用独立密钥完成当前/上一把轮换演练，旧全局回调在 production 返回 410。
- [ ] 人工处置对账差异不会解除 `reconciliation_block`，只有后续完整快照通过才恢复提交。
- [ ] 乱序券商回报可在前序补齐后自动重放；终态冲突会启用 `broker_event_block`，且只有完整账户对账通过才解除。
- [ ] 主动补拉 connector 使用 connection-scoped HTTPS/token；超时、非 JSON、超限和 schema 无效均产生 `broker_snapshot_pull_failed` 并阻断提交。
- [ ] 所有 production connection 的 broker type 仅为 QMT（miniQMT）或 PTrade；遗留 IBKR/Futu/其它 Gateway、profile、endpoint 和交易凭证均不存在。
- [ ] QMT（miniQMT）/PTrade connector 账户白名单生效，进程不含数据库/JWT/研究变量，SDK 未登录或覆盖不完整时不会声明订单和成交完整覆盖。
- [ ] production 账户至少 20 个正式交易日的最后观察均完整通过；缺失、失败或部分覆盖不会显示/创建 L2 准入。
- [ ] L2 准入按账户、策略版本、标的、市场、单笔/单日金额、当地时段和到期时间重验；吊销后即使全局实盘开关开启也阻断。
- [ ] 券商账单窗口能识别缺失/未知 execution 及成交价、佣金、税费差异，且下一次完整一致窗口才能恢复提交。
- [ ] v2 费用模板的官方核验日期仍有效；港股印花税向上取整、美股 FINRA TAF 单笔封顶和 simulated 部分成交累计费用回归通过。
- [ ] staging 完成 adapter 请求前/请求后故障与 kill switch 演练；production 无法启用故障注入器。
- [ ] 部署后核心服务、API、Web、Caddy 和关键路由冒烟通过。

任一安全、迁移、备份或核心健康项失败时停止发布，不以人工忽略继续。

## 数据库迁移

使用临时 SQLite 验证迁移链基本完整性：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic downgrade -1
DATABASE_URL=sqlite:////private/tmp/wealth_quant_alembic.sqlite uv run alembic upgrade head
```

预期：空库可升级、最新迁移可回退一步并再次升级。若迁移包含不可逆数据转换，必须明确标注并改用“备份 -> 升级 -> 校验 -> 恢复”演练。

后端测试中的 `tests/test_migrations.py` 会在临时 SQLite 数据库自动执行空库升级、回退到 `20260718_0021`、重新升级，并核对当前 revision、关键列和外键。覆盖范围包括三时态数据项、永久证券身份、公司行动、目标组合与再平衡、投资政策、风险预算、订单预占与成本、部分成交、提交时市场状态、券商事件、两阶段撤单、券商账户绑定、目标风险与流动性门禁、绩效血缘、持仓批次与成交分配、政策绩效基准、每日账本快照、FX 版本与冻结估值，以及券商凭证加密与实盘准入元数据。`0048` 不会替历史预算伪造风险证据，两个新门禁默认关闭；`0049` 把旧绩效标为 `legacy/manual-v0`，不会伪造输入哈希；`0050` 只为具有永久证券身份的现有持仓按账面平均成本建立未分配批次，不猜测历史策略来源；`0051` 的基准字段保持可空，不替既有政策猜测基准；`0052` 只创建空快照表，不把当前账户状态回填为历史事实；`0053` 为旧快照补本位币汇率 1 和等值金额，但不伪造任何外币 FX record；`0055` 只把历史建议的既有单账户回填为一元素账户集合，并把历史调仓腿关联回原建议账户，不重新分配历史订单；`0056` 只从证券市场主数据回填旧目标的币种，行业和分类记录保持空值，暴露门禁默认关闭，不给历史目标伪造分类证据。该检查是提交级防回归，不能替代发布时对目标 PostgreSQL 的备份与迁移演练。

后续兼容迁移同样不伪造历史事实：`0070` 与 `0072` 只为旧风险快照提供空的历史尾部/前瞻情景 JSON，`0071` 保持旧现金流水 `occurred_at` 为空；`0073` 只为旧目标持仓增加空的行业暴露与穿透 JSON，不根据旧单值行业反推新证据；`0074` 只按已知市场代码回填 `CN`、`HK`、`US` 国家代码，并为旧因子发布/风险快照增加空的分类控制状态与体系 JSON，不从历史行业或财务结果反推类别。旧记录只有在重新生成目标/快照或重新摄取真实数据后才获得新证据。

目标环境迁移必须由统一 CLI 执行：

```bash
./scripts/wealth-quant staging migrate --env-file /secure/path/.env.staging
```

production 迁移由 `deploy` 流程在备份和依赖健康后执行，不应脱离发布流程手工抢跑。

## 配置与脚本

```bash
./scripts/wealth-quant development config
./scripts/wealth-quant test config
./scripts/wealth-quant staging config --env-file /secure/path/.env.staging
./scripts/wealth-quant production config --env-file /secure/path/.env.production
bash -n scripts/wealth-quant
find scripts -type f -name '*.sh' -exec bash -n {} +
bash scripts/tests/test_wealth_quant_cli.sh
bash scripts/tests/test_compose_config.sh
```

预期：四环境配置可解析、脚本语法和 CLI/Compose 测试通过，输出不包含完整 secret。

镜像用户和只读根至少验证：

```bash
docker image inspect <api-image> | jq -r '.[0].Config.User'
docker image inspect <web-image> | jq -r '.[0].Config.User'
docker run --rm --read-only --tmpfs /tmp:size=16m <api-image> id
docker run --rm --read-only --tmpfs /tmp:size=16m <web-image> id
```

预期 API 为 UID 10001，Web 为 node/UID 1000。随后必须使用目标 Compose 配置实际启动服务，确认 API `/health` 与 Web 首页可用；只检查镜像 metadata 不算完成。

备份脚本可在非生产数据上 dry run：

```bash
DRY_RUN=1 bash scripts/ops/backup_postgres.sh
DRY_RUN=1 bash scripts/ops/restore_postgres.sh
DRY_RUN=1 bash scripts/ops/backup_clickhouse.sh
DRY_RUN=1 bash scripts/ops/sync_minio.sh
```

## 部署后健康检查

```bash
./scripts/wealth-quant <environment> ps
./scripts/wealth-quant <environment> health
```

预期：PostgreSQL、Redis、API、Data Worker、Data Scheduler、Broker Worker、Broker Scheduler、Web 与 Caddy 达到 running/healthy；CLI 能定向收到 `data@<hostname>` 与 `broker@<hostname>` 的 pong，启用的 profile 服务也通过对应健康检查。

## Sandbox Gateway 现场演练

启用 `research-execution` 前必须在目标主机验证：

- `/ready` 返回 `{"status":"ready"}`，证明镜像内 `docker` CLI 可连接运行时。
- 一次带行情快照的最小回测返回 `status=succeeded`，研究容器确实收到 stdin，策略 `print()` 可在 `stdout_log` 找到。
- 运行中容器 inspect 显示 `NetworkMode=none`、`ReadonlyRootfs=true`、`User=10001:10001`、`CapDrop=["ALL"]`、`no-new-privileges:true`、空 `Mounts`，且 CPU、内存和 PIDs 与配置一致。
- 无限循环策略在墙钟上限后返回 `research_timeout`；主动取消返回 `cancelled`。
- 成功、失败、超时和取消后，`docker ps -a --filter name=wealthquant-sandbox` 均无残留研究容器。

Gateway 自身因需要访问 Docker socket 显式以 root 运行，必须保持独立镜像、独立内部服务、只读根、固定 API、无公网入口和 `research-execution` profile；API、Worker、Web 不得挂载 Docker socket。

## 路由冒烟

在目标 Web host 上验证：

- 基础入口：`/`、`/login`。
- 核心工作区：`/dashboard`、`/data/items`、`/research`、`/trading`、`/trading/rebalance`、`/reviews`、`/settings`。
- 关键 API：`/health`、`/api/v1/health`，以及认证后的 DataHub、研究和交易只读端点。

旧兼容入口若仍存在，应返回约定重定向；不存在的旧入口不应被文档继续承诺。图形化业务流验证按[测试指南](../development/testing.md)通过 Chrome 完成。

## 发布记录

每次 staging/production 发布至少记录：

- 环境、时间、版本和镜像 digest/tag。
- 数据库迁移起止 revision。
- 备份文件或 manifest。
- 完整验证、健康检查和冒烟结果。
- 未关闭风险、回退条件和负责人。

历史结果写入[变更记录](../project/change-log.md)，现场 secret 和完整环境文件不得进入记录。
