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
需要数据来源、优化或模型依赖时，向 `uv sync` 显式追加 `--extra quant-sources-cn`、
`--extra quant-sources-akshare`、`--extra quant-optimization` 或 `--extra quant-lightgbm`。
Qlib 仅在支持的目标平台追加 `--extra quant-qlib`。

核验输出包含实际模块位置、editable 标识、源码 commit、未提交状态、工作树内容摘要、依赖锁摘要和
公共风险黄金样本。源码路径缺失或导入落到其他位置时失败，不回退旧安装包。工作树可以未提交，
但同版本号和同 commit 不代表相同源码；运行身份还必须包含内容摘要。

Compose 的 API、Worker、Scheduler 都选择这一开发组合根，将相邻工作树只读挂载到 `/wealth-quant`，
使用新的 `api_source_venv` 卷，不覆盖旧 `api_venv` 或现有业务数据。特殊目录布局可在环境文件中设置
`WEALTH_QUANT_SOURCE_ROOT`；构建上下文和运行挂载使用同一路径。

五个开发服务共用源码虚拟环境，并只读挂载 `infra/quant-development/pyproject.toml` 和 `uv.lock`。修改 Python 依赖后要同步共享环境，单独更新挂载文件不会安装新依赖。开发服务启用了 `UV_NO_SYNC`，启动时不会自行下载安装。单纯修改 WealthQuant 的 Python 源码无需重新构建发布包。

宿主机直接启动 API 时先完成上述同步，再执行：

```bash
cd apps/api
../../infra/quant-development/.venv/bin/python -m uvicorn app.main:create_app --factory \
  --reload --reload-dir app --reload-dir ../../../wealth-quant/src
```

源码风险运行已通过 [S10 验收](../project/wealth-os-source-runtime.md)。开发 API 与现有平台 Celery Worker
必须使用同一个源码环境；不能用 `apps/api/.venv` 的历史 a6 环境执行当前测试或运行调用。
ProgramRun 冻结源码 commit、内容摘要、开发锁和调用配置；源码变化后旧请求只能查询，不能悄悄用新源码重试。
Compose 开发环境中，Uvicorn 自动加载新的 API 源码，研究 Worker 监听 API 和相邻 WealthQuant 源码并重启
Celery 进程。单独启动的 Worker 及 Scheduler 变更后需要更新对应的进程。

当前实际验收拓扑为宿主 API/平台 Worker 与受限 Linux arm64 子容器。准备好固定镜像并核对
`app/infrastructure/program_runs/catalog.json` 与宿主隔离政策后，在独立开发库/队列中显式设置
`PROGRAM_RUN_DISPATCH_ENABLED=true` 和仅宿主可访问的绝对 `PROGRAM_RUN_RESULT_ROOT`。
已有服务默认不会自动开启或迁移。API 的有界公共结果读取不需要 Docker 控制权；执行 Worker 需要本机 Docker CLI 与 daemon。
Compose 已统一源码依赖和只读挂载，但没有自动给容器内 Worker 挂载 Docker socket；不能据此宣称该拓扑已可执行。

在已注入同一 `DATABASE_URL`、`REDIS_URL`、队列和上述运行配置的终端中，启动既有 Worker/Beat：

```bash
cd apps/api
../../infra/quant-development/.venv/bin/python -m celery -A app.workers.celery_app:celery_app \
  worker --pool=solo --concurrency=1 --queues=research
../../infra/quant-development/.venv/bin/python -m celery -A app.workers.celery_app:celery_app \
  worker --concurrency=2 --queues=research.signals --hostname=signals@%h
../../infra/quant-development/.venv/bin/python -m celery -A app.workers.celery_app:celery_app beat
```

三个长期进程分别在终端启动。研究进程监听 `CELERY_RESEARCH_QUEUE`，实盘进程仅监听同名队列加 `.signals` 后缀。源码库无需启动 HTTP 服务。
首次构建源码执行镜像可复用开发 Dockerfile 的 `development` target 与 `wealth_quant` 命名构建上下文，
核对实际镜像 ID、Python/平台和 editable 来源，再固定允许目录/隔离政策并重跑资源探针；不得用可变 tag 自动接受旧请求。
非开发发布继续独立验证不可变包、wheel/hash、镜像和发布回滚，缺少发布包不阻断源码开发。

量化策略目录使用同一源码环境。需要验收时，将 `STRATEGY_PACKAGE_ROOT` 设为可读取的受管绝对目录，由管理员先安装制品。在 Compose 环境中，可通过本地覆盖给 API 设置同名容器内路径，并以只读方式挂载该目录。安装命令与样本见[策略目录与版本](../project/wealth-os-strategy-directory.md)。

## 热更新

- Web 和 API 容器直接监听宿主机源码。日常修改源码时，保持原容器运行即可。
- Web 绑定 `apps/web`。Turbopack 会把页面和样式更新推送给已打开的浏览器，使用 Fast Refresh。宿主机直接运行 `npm run dev` 使用 Webpack，文件事件无法传递时可设置 `WATCHPACK_POLLING=true`。
- API 绑定 `apps/api` 并只读挂载相邻 WealthQuant 工作树。Uvicorn 监听 `/app/apps/api/app` 和 `/wealth-quant/src`，在原容器内自动换用加载了新源码的服务进程。
- Celery Worker 和 Scheduler 各自加载代码。修改其执行逻辑时，按任务状态更新对应的进程。
- 开发 API 与研究 Worker 以 `10001:10001` 共用量化运行卷。通过宿主命令补录盘后批次时，从 `research-worker` 执行采集，以便后续读取和刷新同一份归档。
- Python `.venv`、Node `node_modules` 和 `.next` 使用容器卷，避免被源码挂载覆盖。

调整开发命令或挂载后，在宿主机分别修改一处前端和 API 源码，确认浏览器和接口能看到新值，再恢复原值。
对比修改前后的容器 ID 和启动时间，并检查 Uvicorn 重载日志：

```bash
./scripts/wealth-os development ps
./scripts/wealth-os development logs api
./scripts/wealth-os development logs web
```

仅源码变化无需重新安装 WealthQuant 或构建 wheel。容器运行使用 `uv run --no-sync`，防止 Worker
在只读挂载和离线环境中尝试重装库；显式依赖准备与运行分开。
依赖或 Dockerfile 变化时先重新 build；已有 `api_source_venv` 卷还需显式同步，再重启相应进程：

```bash
./scripts/wealth-os development exec api uv sync --frozen --dev \
  --extra quant-sources-cn --extra quant-optimization --extra quant-lightgbm --inexact
./scripts/wealth-os development restart
```

使用 G02 的宿主机环境还需安装 LightGBM 所需的 OpenMP 运行库，开发镜像已自带。支持 Qlib 的环境同步时显式追加 `--extra quant-qlib`。不要删除已有开发数据卷来更新 Python 依赖。

Python 策略、Notebook、训练与回测脚本应在独立项目中直接导入 WealthQuant，开发同样可引用工作树。WealthOS 不再
接收或执行任意 Python 源码；Web 中的结构化量化请求只通过 QuantGateway/Quant Worker 运行。

## 数据库迁移

```bash
./scripts/wealth-os development migrate
```

正常执行 `development up` 时会自动迁移。已有容器通过热更新加载包含新表或新列的代码时，先在当前开发库执行上述命令，再验证业务页面。API 热更新不会执行数据库迁移。

`/health` 会同时核对数据库连接和 Alembic 版本。数据库迁移与当前源码版本不一致时，健康检查返回 503。迁移完成后核对 `alembic current` 与 `alembic heads`，再复验出错页面。若仍有内部错误，可用页面的请求编号在 API JSON 日志中定位对应的方法、路由模板和异常类型。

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
完整 API 门禁也使用源码锁；装配检查仍不代替实际 Worker/Chrome 验证，S10 的已验收范围及未验证边界见当轮证据。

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
