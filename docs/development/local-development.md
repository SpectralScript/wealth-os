# 本地开发

类型：运行手册
状态：维护中
最后核验：2026-10-24
适用环境：development

## 前置条件

- Docker Engine 可用。
- Docker Compose v2 可用。
- 相邻 `../wealth-quant` 工作树可读取；开发直接依赖其源码，不要求 wheel 或发布包。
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

## WealthQuant 源码开发

开发使用 `infra/quant-development/pyproject.toml` 与独立 `uv.lock`，通过
`wealth-quant = { path = "../../../wealth-quant", editable = true }` 直接加载工作树的 `src/wealth_quant`。
editable 安装只建立源码链接和包元数据；运行读取当前源码，不消费 `dist` 或 vendor wheel。
机制依据见 [uv editable 依赖说明](https://docs.astral.sh/uv/concepts/dependencies/#editable-dependencies)。

API 的依赖声明仍是唯一维护来源。开发配置由下列工具生成并校验，量化库版本与来源按开发目标替换，
其余平台依赖沿用既有锁版本；不要手工维护另一套依赖表，也不要用版本 override 丢弃 extras：

```bash
apps/api/.venv/bin/python scripts/verify_wealth_quant_development.py --write-project
uv lock --project infra/quant-development
uv sync --project infra/quant-development --frozen --dev
infra/quant-development/.venv/bin/python scripts/verify_wealth_quant_development.py \
  --python infra/quant-development/.venv/bin/python
```

第一次生成开发锁时，以 API 锁作为解析起点，可先执行
`cp apps/api/uv.lock infra/quant-development/uv.lock`；日常同步使用已跟踪的开发锁，不重建或覆盖已有锁。
需要来源或优化 extra 时，向 `uv sync` 显式追加 `--extra quant-sources-cn`、
`--extra quant-sources-akshare` 或 `--extra quant-optimization`；Qlib 仅在支持的目标平台追加 `--extra quant-qlib`。

核验输出包含实际模块位置、editable 标识、源码 commit、未提交状态、工作树内容摘要、依赖锁摘要和
公共风险黄金样本。源码路径缺失或导入落到其他位置时失败，不回退旧安装包。工作树可以未提交，
但同版本号和同 commit 不代表相同源码；运行身份还必须包含内容摘要。

Compose 的 API、Worker、Scheduler 都选择这一开发组合根，将相邻工作树只读挂载到 `/wealth-quant`，
使用新的 `api_source_venv` 卷，不覆盖旧 `api_venv` 或现有业务数据。特殊目录布局可在环境文件中设置
`WEALTH_QUANT_SOURCE_ROOT`；构建上下文和运行挂载使用同一路径。

宿主机直接启动 API 时先完成上述同步，再执行：

```bash
cd apps/api
../../infra/quant-development/.venv/bin/python -m uvicorn app.main:create_app --factory \
  --reload --reload-dir app --reload-dir ../../../wealth-quant/src
```

源码装配通过只证明依赖来源、公共风险样本及平台模块导入；不代表旧 a6 接口自动兼容。
当前 ProgramRun 固定目录/隔离入口仍绑定 S02—S09 的 wheel 身份，S10 须迁为源码身份并重验完整 Worker 链。
在完成前保留其明确阻断；不能移除身份校验、伪造 wheel hash 或把旧环境恢复成开发默认后端。
非开发发布继续单独验证不可变包、wheel/hash 和镜像，缺少发布包不阻断上述源码开发。

## 热更新

- `apps/api` 挂载到 API 容器，Uvicorn 使用 reload。
- WealthQuant 源码只读挂载，API 同时监视 `/wealth-quant/src`；Worker/Scheduler 修改后需重启相应进程。
- `apps/web` 挂载到 Web 容器，Next.js 使用开发服务器与适合 Docker Desktop 的文件轮询。
- Python `.venv`、Node `node_modules` 和 `.next` 使用容器卷，避免被源码挂载覆盖。

修改代码后查看日志：

```bash
./scripts/wealth-os development logs api
./scripts/wealth-os development logs web
```

仅源码变化无需重新安装 WealthQuant 或构建 wheel。容器运行使用 `uv run --no-sync`，防止 Worker
在只读挂载和离线环境中尝试重装库；显式依赖准备与运行分开。
依赖或 Dockerfile 变化时先重新 build；已有 `api_source_venv` 卷还需显式同步，再重启相应进程：

```bash
./scripts/wealth-os development exec api uv sync --frozen --dev \
  --extra quant-sources-cn --extra quant-optimization --inexact
./scripts/wealth-os development restart
```

支持 Qlib 的环境同步时显式追加 `--extra quant-qlib`。不要删除已有开发数据卷来更新 Python 依赖。

Python 策略、Notebook、训练与回测脚本应在独立项目中直接导入 WealthQuant，开发同样可引用工作树。WealthOS 不再
接收或执行任意 Python 源码；Web 中的结构化量化请求只通过 QuantGateway/Quant Worker 运行。

## 数据库迁移

```bash
./scripts/wealth-os development migrate
```

该命令用于需要单独重跑或排查迁移的场景；正常执行 `development up` 时会自动完成。预期：Alembic 升级到当前 head。迁移失败时先查看 API 日志和 `DATABASE_URL`，不要通过手工改表绕过迁移。

## Qlib 原生工作流

Qlib 的数据集、分段、模型和安全制品契约由 WealthQuant 提供。旧 a6 的 `quant_qlib_workflow`
接线不表示当前源码兼容；新版调用在 P05-S02 按公开数据集与模型契约迁移后才开放。
安装 `qlib` extra 只提供依赖，不会自动准入旧作业。旧 `/research/qlib/workflows`、平台内执行器和
专用 Sandbox 镜像已退役，不能为开发恢复。

## 本地研究与外部因子

旧 `app.cli.qlib_factor_import` 已随 M6.11 退役。外部因子清洗、标准化、PIT 数据集构造和 Qlib
工作流均在独立 WealthQuant 项目中完成，并形成可复现的 Dataset/Artifact 引用。需要进入 Web 治理时，
只通过 QuantGateway 的稳定结构化契约登记引用和平台业务关联，不把 Python 源码或任意本地路径提交给
WealthOS。具体公共入口以当前源码的 `open_workspace()`、领域 API 与独立 CLI 文档为准。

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

先执行源码消费检查：

```bash
./scripts/wealth-os-ci development
```

该入口在独立源码环境执行配置、来源、公共契约、黄金样本和消费守卫测试，不要求发布包。
它不把旧发布基线的全量 API 测试算作新版源码验收，也不代替 S10 的 Worker/Chrome 闭环。

既有发布基线的完整回归仍单独执行：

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
