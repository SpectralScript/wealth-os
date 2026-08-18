# 本地开发

类型：运行手册
状态：维护中
最后核验：2026-07-19
适用环境：development

## 前置条件

- Docker Engine 可用。
- Docker Compose v2 可用。
- 本地端口 `3000`、`8000`、`5432`、`6379` 未被占用，或已在环境文件中调整。

检查：

```bash
docker version
docker compose version
./scripts/wealth-os development config
```

预期：三条命令成功，最后一条能解析 development 最终配置。

## 首次启动

development 在 `.env.development` 不存在时自动回退到 `.env.development.example`。需要本地定制时再复制：

```bash
cp .env.development.example .env.development
./scripts/wealth-os development build
./scripts/wealth-os development up
./scripts/wealth-os development health
```

预期：PostgreSQL、Redis、API、Research Worker、Research Scheduler、Data Worker、Data Scheduler 和 Web 处于 running；Web 可访问 `http://localhost:3000`，API 健康检查可访问 `http://localhost:8000/health`。Worker 和 Scheduler 没有 HTTP 端点，统一 `health` 命令会定向 ping Research/Data Worker；遗留 Broker Worker/Scheduler 已退出运行装配。

`development up` 会先等待 PostgreSQL 和 Redis 就绪，再自动执行 `alembic upgrade head`，迁移成功后才启动 API、Research Worker、Research Scheduler、Data Worker、Data Scheduler 和 Web。首次启动和拉取包含新迁移的代码后，无需额外手工执行迁移。

## 热更新

- `apps/api` 挂载到 API 容器，Uvicorn 使用 reload。
- `apps/web` 挂载到 Web 容器，Next.js 使用开发服务器与适合 Docker Desktop 的文件轮询。
- Python `.venv`、Node `node_modules` 和 `.next` 使用容器卷，避免被源码挂载覆盖。

修改代码后查看日志：

```bash
./scripts/wealth-os development logs api
./scripts/wealth-os development logs web
```

若依赖或 Dockerfile 变化，重新执行 `development build`；仅源码变化通常无需重建。

Python 策略、Notebook、训练与回测脚本应在独立项目中直接安装并导入 WealthQuant。WealthOS 不再
接收或执行任意 Python 源码；Web 中的结构化量化请求只通过 QuantGateway/Quant Worker 运行。

## 数据库迁移

```bash
./scripts/wealth-os development migrate
```

该命令用于需要单独重跑或排查迁移的场景；正常执行 `development up` 时会自动完成。预期：Alembic 升级到当前 head。迁移失败时先查看 API 日志和 `DATABASE_URL`，不要通过手工改表绕过迁移。

## Qlib 原生工作流

Qlib 的数据集、分段、模型白名单、Recorder 和安全制品契约由 WealthQuant 提供。WealthOS development
通过 `POST /api/v1/quant/jobs` 提交 `quant_qlib_workflow`，并用 JobRun 管理取消、重试和审计；旧
`/research/qlib/workflows`、平台内执行器和专用 Sandbox 镜像已在 M6.9 删除。运行前需配置
`WEALTH_QUANT_QLIB_PROVIDER_URI`，并确保 Quant Worker 安装 WealthQuant `qlib` extra。

## 本地研究与外部因子

旧 `app.cli.qlib_factor_import` 已随 M6.11 退役。外部因子清洗、标准化、PIT 数据集构造和 Qlib
工作流均在独立 WealthQuant 项目中完成，并形成可复现的 Dataset/Artifact 引用。需要进入 Web 治理时，
只通过 QuantGateway 的稳定结构化契约登记引用和平台业务关联，不把 Python 源码或任意本地路径提交给
WealthOS。具体公共入口以 WealthQuant 的 `open_quant()` 与独立 CLI 文档为准。

## 常用操作

```bash
./scripts/wealth-os development ps
./scripts/wealth-os development logs
./scripts/wealth-os development exec api <command...>
./scripts/wealth-os development restart
./scripts/wealth-os development down
```

`down` 默认保留 development 数据卷。确定需要清空本地数据时执行：

```bash
./scripts/wealth-os development down --volumes
```

该操作不可恢复本地数据库和 Redis 数据，执行前应确认没有需要保留的开发数据。

## 测试

```bash
./scripts/wealth-os test run api
./scripts/wealth-os test run web
./scripts/wealth-os test run all
./scripts/wealth-os test verify
```

test 使用独立 project、网络和数据卷，成功或失败后都清理资源。测试目的和定向命令见[测试指南](testing.md)。

## 常见问题

- 端口占用：使用 `lsof -nP -iTCP:<port> -sTCP:LISTEN` 定位进程，或调整 `.env.development`。
- 修改未生效：确认文件位于挂载目录；依赖变化后重新 build。
- API 连错数据库：检查容器内 `DATABASE_URL`，不要混用宿主机临时 SQLite 与 Compose PostgreSQL。
- 数据库缺表：重新运行 `development up`；若仍失败，再单独运行 `development migrate` 并查看 Alembic 日志。
- test 残留：运行 `./scripts/wealth-os test down --volumes` 清理同名 project。
- 数据源失败：转到[数据平台运行手册](../operations/data-platform.md)。
