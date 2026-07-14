# 本地开发

类型：运行手册
状态：维护中
最后核验：2026-07-14
适用环境：development

## 前置条件

- Docker Engine 可用。
- Docker Compose v2 可用。
- 本地端口 `3000`、`8000`、`5432`、`6379` 未被占用，或已在环境文件中调整。

检查：

```bash
docker version
docker compose version
./scripts/wealth-quant development config
```

预期：三条命令成功，最后一条能解析 development 最终配置。

## 首次启动

development 在 `.env.development` 不存在时自动回退到 `.env.development.example`。需要本地定制时再复制：

```bash
cp .env.development.example .env.development
./scripts/wealth-quant development build
./scripts/wealth-quant development up
./scripts/wealth-quant development health
```

预期：PostgreSQL、Redis、API 和 Web 处于 running/healthy；Web 可访问 `http://localhost:3000`，API 健康检查可访问 `http://localhost:8000/health`。

`development up` 会先等待 PostgreSQL 和 Redis 就绪，再自动执行 `alembic upgrade head`，迁移成功后才启动 API 和 Web。首次启动和拉取包含新迁移的代码后，无需额外手工执行迁移。

## 热更新

- `apps/api` 挂载到 API 容器，Uvicorn 使用 reload。
- `apps/web` 挂载到 Web 容器，Next.js 使用开发服务器与适合 Docker Desktop 的文件轮询。
- Python `.venv`、Node `node_modules` 和 `.next` 使用容器卷，避免被源码挂载覆盖。

修改代码后查看日志：

```bash
./scripts/wealth-quant development logs api
./scripts/wealth-quant development logs web
```

若依赖或 Dockerfile 变化，重新执行 `development build`；仅源码变化通常无需重建。

## 数据库迁移

```bash
./scripts/wealth-quant development migrate
```

该命令用于需要单独重跑或排查迁移的场景；正常执行 `development up` 时会自动完成。预期：Alembic 升级到当前 head。迁移失败时先查看 API 日志和 `DATABASE_URL`，不要通过手工改表绕过迁移。

## 常用操作

```bash
./scripts/wealth-quant development ps
./scripts/wealth-quant development logs
./scripts/wealth-quant development exec api <command...>
./scripts/wealth-quant development restart
./scripts/wealth-quant development down
```

`down` 默认保留 development 数据卷。确定需要清空本地数据时执行：

```bash
./scripts/wealth-quant development down --volumes
```

该操作不可恢复本地数据库和 Redis 数据，执行前应确认没有需要保留的开发数据。

## 测试

```bash
./scripts/wealth-quant test run api
./scripts/wealth-quant test run web
./scripts/wealth-quant test run all
./scripts/wealth-quant test verify
```

test 使用独立 project、网络和数据卷，成功或失败后都清理资源。测试目的和定向命令见[测试指南](testing.md)。

## 常见问题

- 端口占用：使用 `lsof -nP -iTCP:<port> -sTCP:LISTEN` 定位进程，或调整 `.env.development`。
- 修改未生效：确认文件位于挂载目录；依赖变化后重新 build。
- API 连错数据库：检查容器内 `DATABASE_URL`，不要混用宿主机临时 SQLite 与 Compose PostgreSQL。
- 数据库缺表：重新运行 `development up`；若仍失败，再单独运行 `development migrate` 并查看 Alembic 日志。
- test 残留：运行 `./scripts/wealth-quant test down --volumes` 清理同名 project。
- 数据源失败：转到[DataHub 运行手册](../operations/datahub.md)。
