# 发布验收

类型：运维检查表
状态：维护中
最后核验：2026-11-25
权威范围：数据库迁移、部署配置、路由冒烟和发布准入

本文件回答“当前版本能否进入 staging 或 production”。开发期测试方法见[测试指南](../development/testing.md)，实际发布步骤见[部署手册](deployment.md)。

## 准入条件

- [ ] 当前代码、迁移、API 契约、前端类型和文档一致。
- [ ] production 与 staging 全绿候选的 Git commit、`APP_VERSION`、`API_IMAGE` 仓库 digest、WealthQuant 版本、wheel SHA-256 和发布清单 SHA-256 一致。保留现有 npm audit 结果。
- [ ] WealthQuant 发布方已交付并准入精确 release/v2 与源码对应证据。已执行消费方 conformance，API/Worker 镜像中的实际安装归档和运行时兼容检查通过。
- [ ] `./scripts/wealth-os test verify` 通过。
- [ ] 空库升级、最近迁移回退或等价恢复演练通过。
- [ ] 目标环境 Compose 配置可解析，secret 与镜像 tag 合格。
- [ ] production API/Web 镜像均为非 root、只读根；只允许受控 tmpfs 和业务卷。
- [ ] 启用 Quant Worker 时，固定 WealthQuant wheel、公共能力预检、成功、超时、取消和 stale recovery 演练通过。
- [ ] 在目标环境验证共同停写、Schema 更新、旧制品回读及升级前恢复点的隔离回滚，确认没有混合版本执行。
- [ ] production 制品和配置中没有启用 broker connector、券商写接口、live admission 或自动交易调度。
- [ ] 所有 `BROKER_*`、`QMT_*`、`PTRADE_*`、`IBKR_*` 和 `FUTU_*` 实时连接/交易变量为空或不存在；历史代码无法通过 profile、队列、路由或网络访问外部写接口。
- [ ] 离线账单导入不要求券商登录凭证、connector token、webhook secret 或 broker credential master key。
- [ ] Data Worker/Scheduler 均已运行，`health` 对 Data Worker 的定向 ping 通过；关闭研究执行 profile 后官方 FX 和 A 股停复牌调度仍存在。
- [ ] Data Worker 可读取 `TUSHARE_TOKEN`，Data Scheduler、Research Worker 与 Web 均不含该凭证；工作日 08:45、09:20、12:50 停复牌调度指向 `data` 队列。
- [ ] 外部事实导入能够识别缺失、未知标的、重复成交及价格、佣金、税费差异；只有用户确认后才写入或冲销历史事实。
- [ ] 调整建议、投资决定和手工行动清单不会创建 broker order、submission 或 cancel 请求。
- [ ] AI 候选不能直接修改组合事实、确定性数值、风险结果或批准状态。
- [ ] 部署后核心服务、API、Web、Caddy 和关键路由冒烟通过。

任一安全、迁移、备份或核心健康项失败时停止发布，不以人工忽略继续。

S07 的源码演练覆盖本地 PostgreSQL、Redis、API、平台 Worker 和本地制品。目标环境的发布验收需要实际镜像、独立发布包、实际制品后端及 secret provider 的证据。[S07 验收记录](../project/wealth-os-release-rollback-acceptance.md)

当前开发周期已结项，生产环境无法测试，S07/S08 的正式验收尚未完成。恢复发布时按下列步骤核对目标环境，正式准入以同一候选的现场证据为准。[开发结项与发布交接](../project/wealth-os-development-plan.md#14-收尾交接与复验顺序)

P08 核心正式交付前运行 `./scripts/wealth-os-ci core-delivery --require-release`。门禁核对核心前置轮次、S07 准入以及绑定该候选的 S08 非开发 API、Web、CI、Chrome 与恢复证据。[S08 核心交付](../project/wealth-os-core-delivery.md)

## 数据库迁移

使用临时 SQLite 验证迁移链基本完整性：

```bash
cd apps/api
DATABASE_URL=sqlite:////private/tmp/wealth_os_alembic.sqlite uv run alembic upgrade head
DATABASE_URL=sqlite:////private/tmp/wealth_os_alembic.sqlite uv run alembic downgrade -1
DATABASE_URL=sqlite:////private/tmp/wealth_os_alembic.sqlite uv run alembic upgrade head
```

预期：空库可升级、最新迁移可回退一步并再次升级。若迁移包含不可逆数据转换，必须明确标注并改用“备份 -> 升级 -> 校验 -> 恢复”演练。

后端测试中的 `tests/test_migrations.py` 会在临时 SQLite 数据库自动执行空库升级、回退到 `20260718_0021`、重新升级，并核对当前 revision、关键列和外键。覆盖范围包括三时态数据项、永久证券身份、公司行动、目标组合与再平衡、投资政策、风险预算、订单预占与成本、部分成交、提交时市场状态、券商事件、两阶段撤单、券商账户绑定、目标风险与流动性门禁、绩效血缘、持仓批次与成交分配、政策绩效基准、每日账本快照、FX 版本与冻结估值，以及券商凭证加密与实盘准入元数据。`0048` 不会替历史预算伪造风险证据，两个新门禁默认关闭；`0049` 把旧绩效标为 `legacy/manual-v0`，不会伪造输入哈希；`0050` 只为具有永久证券身份的现有持仓按账面平均成本建立未分配批次，不猜测历史策略来源；`0051` 的基准字段保持可空，不替既有政策猜测基准；`0052` 只创建空快照表，不把当前账户状态回填为历史事实；`0053` 为旧快照补本位币汇率 1 和等值金额，但不伪造任何外币 FX record；`0055` 只把历史建议的既有单账户回填为一元素账户集合，并把历史调仓腿关联回原建议账户，不重新分配历史订单；`0056` 只从证券市场主数据回填旧目标的币种，行业和分类记录保持空值，暴露门禁默认关闭，不给历史目标伪造分类证据。该检查是提交级防回归，不能替代发布时对目标 PostgreSQL 的备份与迁移演练。

后续兼容迁移同样不伪造历史事实：`0070` 与 `0072` 只为旧风险快照提供空的历史尾部/前瞻情景 JSON，`0071` 保持旧现金流水 `occurred_at` 为空；`0073` 只为旧目标持仓增加空的行业暴露与穿透 JSON，不根据旧单值行业反推新证据；`0074` 只按已知市场代码回填 `CN`、`HK`、`US` 国家代码，并为旧因子发布/风险快照增加空的分类控制状态与体系 JSON，不从历史行业或财务结果反推类别。旧记录只有在重新生成目标/快照或重新摄取真实数据后才获得新证据。

先核对 staging 的发布包和角色配置，再通过 `deploy` 的停写、备份和 Schema 校验步骤迁移：

```bash
./scripts/wealth-os staging release-check --env-file /secure/path/.env.staging
# 候选 API 镜像已按 digest 载入目标 Docker 主机时，追加离线镜像探针。
./scripts/wealth-os staging release-check --verify-image --env-file /secure/path/.env.staging
./scripts/wealth-os staging deploy --env-file /secure/path/.env.staging
```

production 迁移由 `deploy` 流程在备份和依赖健康后执行，不应脱离发布流程手工抢跑。

## 配置与脚本

```bash
./scripts/wealth-os development config
./scripts/wealth-os test config
./scripts/wealth-os staging config --env-file /secure/path/.env.staging
./scripts/wealth-os production config --env-file /secure/path/.env.production
bash -n scripts/wealth-os
find scripts -type f -name '*.sh' -exec bash -n {} +
bash scripts/tests/test_wealth_os_cli.sh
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
./scripts/wealth-os <environment> ps
./scripts/wealth-os <environment> health
```

预期：PostgreSQL、Redis、API、Data Worker、Data Scheduler、Web 与 Caddy 达到 running/healthy；CLI 能定向收到 `data@<hostname>` 的 pong，启用的研究 profile 服务也通过对应健康检查。production 不运行 Broker Worker、Broker Scheduler 或 connector profile。

## Quant Worker 现场演练

启用兼容命名的 `research-execution` profile 前必须在目标主机验证：

- 实际 `GET /api/v1/program-runs/environments` 可读取获准的固定执行环境，API、Worker 和隔离执行环境均绑定精确发布 wheel 与运行配置。
- 使用固定输入走通 `ProgramRun`、平台 Worker、唯一 Gateway 与原生结果回读。对照同版 WealthQuant 的公开消费样本。
- 复验主动取消、资源上限、Worker 中断及恢复，检查运行状态、容器回收、幂等和已有原生制品的兼容性。
- API、Web 与 Worker 镜像不包含 Sandbox Gateway target，不挂载 Docker socket，也不暴露任意源码执行入口。

任一检查失败时保持 profile 关闭；不得用旧 Sandbox、旧 Celery task 或 API 进程内计算作为回退。

## 路由冒烟

在目标 Web host 上验证：

- 基础入口：`/`、`/login`。
- 当前核心工作区：`/home`、`/data/assets`、`/research/projects`、`/quant/projects`、`/portfolio/accounts`、`/risk/issues`、`/decisions/proposals`、`/reviews/decisions`、`/tasks/attention`、`/settings/onboarding`。九个模块根路径是导航容器，不是页面，应返回 404。
- 关键 API：`/health`、`/api/v1/health`，以及认证后的数据平台、研究、组合、风险和任务只读端点。

旧入口应为 404，不提供兼容重定向。图形化业务流验证按[测试指南](../development/testing.md)通过 Chrome 完成。

## 发布记录

每次 staging/production 发布至少记录：

- 环境、时间、版本和镜像 digest/tag。
- 数据库迁移起止 revision。
- 备份文件或 manifest。
- 完整验证、健康检查和冒烟结果。
- 未关闭风险、回退条件和负责人。

验收结果保存在当前发布制品或受控变更记录中，现场 secret 和完整环境文件不得进入仓库文档。
