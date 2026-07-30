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

预期：PostgreSQL、Redis、API、Research Worker、Research Scheduler、Broker Worker、Broker Scheduler 和 Web 处于 running；Web 可访问 `http://localhost:3000`，API 健康检查可访问 `http://localhost:8000/health`。Worker 和 Scheduler 没有 HTTP 端点，统一 `health` 命令会额外定向 ping Broker Worker。

`development up` 会先等待 PostgreSQL 和 Redis 就绪，再自动执行 `alembic upgrade head`，迁移成功后才启动 API、Research Worker、Research Scheduler、Broker Worker、Broker Scheduler 和 Web。首次启动和拉取包含新迁移的代码后，无需额外手工执行迁移。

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

development/test 镜像包含固定的 Qlib 原生研究依赖，便于在无凭证子进程中完成纵向开发；production API 和普通研究镜像不包含 Qlib，部署环境只允许 Gateway 为 `qlib_workflow` 选择独立 `QLIB_SANDBOX_IMAGE`。

## 数据库迁移

```bash
./scripts/wealth-quant development migrate
```

该命令用于需要单独重跑或排查迁移的场景；正常执行 `development up` 时会自动完成。预期：Alembic 升级到当前 head。迁移失败时先查看 API 日志和 `DATABASE_URL`，不要通过手工改表绕过迁移。

## Qlib 原生工作流

本地虚拟环境需要显式安装受控依赖组：

```bash
uv sync --project apps/api --dev --extra qlib-native
```

该依赖组固定 `pyqlib==0.9.7`，并限制 Qlib 0.9.7 实际运行所需的 protobuf 与 setuptools 兼容范围。可执行原生冒烟测试：

```bash
uv run --project apps/api pytest -q \
  tests/test_qlib_workflow.py::test_native_qlib_097_executes_dataset_recorder_and_signal_record
```

研究中心的“Qlib 原生因子工作流”接收至少两个永久身份标的和显式 `train` / `valid` / `test` 分段。分段之间必须保留不小于预测期限的实际交易日 purge。运行只允许：

- 固定 `wealthquant_price_volume_v1` 九因子价量特征；
- `linear_ridge` 或参数白名单内的 `lightgbm`；
- `DatasetH → Model → Recorder → SignalRecord`；
- 从 WealthQuant 冻结日线快照构建的内存 `StaticDataLoader`。

接口不接受 `provider_uri`、`module_path`、任意类路径或 Qlib 组合回测配置。临时 MLflow Recorder 只在沙箱内存在，系统导出标准 JSON 模型状态、预测、Recorder 元数据、因子载荷与统一研究制品；不会把 pickle 当作产品制品。测试集训练标签会在沙箱外由正式复权与下一交易日标签重新计算，原生运行固定为 `promotion_eligible=false`，仍需人工复核，并在形成交易策略前继续执行 WealthQuant walk-forward 验收。

## Qlib 外部因子制品导入

CSV 导入使用 API 核心依赖；Parquet 需安装可选依赖：

```bash
uv sync --project apps/api --extra qlib-import
```

准备一个非空 JSON 数组声明列映射，例如：

```json
[
  {
    "code": "quality_zscore",
    "source_column": "quality_score",
    "name": "质量因子",
    "formula": "zscore(quality_score)"
  }
]
```

目标 `ResearchRun` 必须已完成、属于指定用户、仍处于 `pending`，其冻结 universe 必须覆盖文件里的全部证券，且尚无其他 `factor_exposures` 制品。导入命令：

```bash
uv run --project apps/api python -m app.cli.qlib_factor_import \
  --input-file /absolute/path/qlib-factors.parquet \
  --factor-config /absolute/path/factors.json \
  --research-run-id <research-run-id> \
  --owner-email <owner-email> \
  --market CN \
  --weight-column regression_weight \
  --industry-column industry_code \
  --industry-scheme QLIB_INDUSTRY \
  --control-config /absolute/path/controls.json
```

`controls.json` 是可选的多组分类列声明：

```json
[
  {
    "code": "country",
    "source_column": "country_code",
    "scheme": "ISO_3166_1_ALPHA2"
  },
  {
    "code": "fundamental_profitability",
    "source_column": "profitability_bucket",
    "scheme": "QLIB_PROFITABILITY_BUCKETS_V1"
  }
]
```

默认列为 `datetime`、`instrument`、`label`；可用 `--date-column`、`--symbol-column` 和 `--forward-return-column` 覆盖。权重和行业参数是可选项，但应成对提供可解释的来源口径：`--weight-column` 必须是有限正数，`--industry-column` 与 `--industry-scheme` 必须同时提供。`--control-config` 中每组必须使用唯一 code、非空来源列和明确 scheme。所有外部分类固定标记为 `external_review`，不会替代系统 point-in-time 正式主数据。转换器默认执行 3 倍 MAD 去极值和逐日横截面 zscore；只有输入已经按同一口径标准化时才使用 `--already-zscore`。导入只附加受审制品并把运行降为 `review`，仍需在研究工作台核对并批准后才能发布。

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
- 数据源失败：转到[数据平台运行手册](../operations/data-platform.md)。
