# 发布验收

类型：运维检查表
状态：维护中
最后核验：2026-07-14
权威范围：数据库迁移、部署配置、路由冒烟和发布准入

本文件回答“当前版本能否进入 staging 或 production”。开发期测试方法见[测试指南](../development/testing.md)，实际发布步骤见[部署手册](deployment.md)。

## 准入条件

- [ ] 当前代码、迁移、API 契约、前端类型和文档一致。
- [ ] `./scripts/wealth-quant test verify` 通过。
- [ ] 空库升级、最近迁移回退或等价恢复演练通过。
- [ ] 目标环境 Compose 配置可解析，secret 与镜像 tag 合格。
- [ ] 备份成功且恢复路径已在可接受周期内演练。
- [ ] `BROKER_LIVE_TRADING_ENABLED=false`。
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

预期：PostgreSQL、Redis、API、Web 与 Caddy 达到 running/healthy；启用的 profile 服务也通过对应健康检查。

## 路由冒烟

在目标 Web host 上验证：

- 基础入口：`/`、`/login`。
- 核心工作区：`/dashboard`、`/data/items`、`/research`、`/trading`、`/reviews`、`/settings`。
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
