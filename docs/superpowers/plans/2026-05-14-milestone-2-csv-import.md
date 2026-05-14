# 里程碑 2 CSV 导入实施计划

> **给 agentic worker 的要求：** 实施本计划时必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按 checkbox 步骤逐项推进。

**目标：** 为市场与证券主数据建立可重复执行的 CSV 导入能力，让 A 股、港股和后续证券 universe 可以从文件稳定进入 PostgreSQL。

**架构：** `app.services.market_import` 负责解析、校验和幂等 upsert，不直接提交事务；`app.cli.market_import` 提供 `python -m app.cli.market_import --input-dir <dir>` 命令并负责打开数据库会话、提交或回滚。CSV 文件使用英文字段名，面向前端或命令行的错误 message 使用中文。

**Tech Stack:** Python 标准库 `csv` / `json` / `argparse`，SQLAlchemy 2.x，pytest，Ruff，mypy。

---

## 文件结构

- 创建 `apps/api/app/services/market_import.py`：CSV 解析、字段校验、幂等 upsert 和导入摘要。
- 创建 `apps/api/app/cli/__init__.py`：CLI package 标记。
- 创建 `apps/api/app/cli/market_import.py`：市场主数据 CSV 导入命令。
- 修改 `apps/api/tests/test_market_master_data.py`：覆盖幂等导入、规则 JSON、缺失依赖和 CLI。
- 创建 `docs/market_master_csv.md`：记录 CSV 文件名、字段、示例和导入命令。
- 修改 `docs/testing.md`、`docs/development_handoff.md`：同步新增测试与下一步状态。

## CSV 文件约定

导入目录支持以下文件，文件不存在时跳过，存在时按顺序处理：

```text
markets.csv
exchanges.csv
instruments.csv
market_calendars.csv
market_sessions.csv
market_rules.csv
```

字段：

```text
markets.csv: code,name,currency,timezone
exchanges.csv: market_code,code,name
instruments.csv: market_code,exchange_code,symbol,name,instrument_type,lot_size,tick_size,listing_status
market_calendars.csv: market_code,trade_date,is_open,note
market_sessions.csv: market_code,name,start_time,end_time,order
market_rules.csv: market_code,exchange_code,rule_code,effective_from,effective_to,rules_json
```

## 任务 1：CSV 导入服务

- [ ] 写失败测试：`import_market_master_data(db, input_dir)` 可导入 markets、exchanges、instruments、calendars、sessions、rules，并且连续执行两次不重复。
- [ ] 运行单测，预期因 `app.services.market_import` 不存在失败。
- [ ] 创建 `apps/api/app/services/market_import.py`，实现 `MarketImportError`、`MarketImportSummary` 和 `import_market_master_data`。
- [ ] 运行单测，预期通过。
- [ ] 提交 `feat: add market master data CSV import service`。

## 任务 2：导入校验

- [ ] 写失败测试：缺失 market 或 exchange 依赖时抛出中文 `MarketImportError`，message 包含文件名和英文字段名。
- [ ] 写失败测试：`rules_json` 必须是 JSON object。
- [ ] 运行单测，预期失败。
- [ ] 在 service 中补齐校验、日期/时间/布尔解析和中文错误。
- [ ] 运行单测、ruff、mypy，预期通过。
- [ ] 提交 `test: cover market CSV import validation` 或并入服务提交。

## 任务 3：CLI 命令

- [ ] 写失败测试：通过 `python -m app.cli.market_import --input-dir <dir> --database-url sqlite:///...` 可导入数据并输出中文摘要。
- [ ] 运行单测，预期因 CLI 不存在失败。
- [ ] 创建 CLI package 和命令，支持 `--input-dir`、可选 `--database-url`。
- [ ] 运行单测，预期通过。
- [ ] 提交 `feat: add market CSV import command`。

## 任务 4：文档与验证

- [ ] 创建 `docs/market_master_csv.md`，写明字段、示例、导入顺序和命令。
- [ ] 更新 `docs/testing.md` 和 `docs/development_handoff.md`。
- [ ] 运行完整后端验证和必要前端验证。
- [ ] 提交 `docs: document market CSV import workflow`。
