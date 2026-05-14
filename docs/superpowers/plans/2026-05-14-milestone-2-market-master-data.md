# 里程碑 2 市场与证券主数据实施计划

> **给 agentic worker 的要求：** 实施本计划时必须使用 `superpowers:subagent-driven-development`（推荐）或 `superpowers:executing-plans`，并按 checkbox 步骤逐项推进。

**目标：** 建立 A 股和港股市场主数据基础，包括市场、交易所、证券、交易日历、交易时段、市场规则版本、只读 API 和最小前端页面。

**架构：** PostgreSQL 保存主数据，SQLAlchemy 负责模型，Alembic 负责迁移，FastAPI 暴露只读 API。市场规则选择逻辑放在 service 层，后续策略、回测、风控和订单模块都通过同一服务按交易日期查询有效规则。

**技术栈：** FastAPI、Pydantic、SQLAlchemy 2.x、Alembic、pytest、Next.js App Router、TypeScript、现有 UI primitives。

---

## 文档语言约束

本计划以及后续所有文档均使用中文说明背景、步骤、测试和验收。代码、API 路径、命令、类型名、字段名和第三方技术名保持原文。

## 文件结构

后端文件：

- 创建 `apps/api/app/models/market.py`：市场、交易所、证券、交易日历、交易时段和市场规则模型。
- 修改 `apps/api/app/models/__init__.py`：导出新增模型。
- 创建 `apps/api/alembic/versions/20260514_0002_market_master_data.py`：新增表和索引迁移。
- 创建 `apps/api/app/schemas/market.py`：市场主数据响应模型。
- 创建 `apps/api/app/services/market.py`：市场规则和交易日历查询服务。
- 创建 `apps/api/app/services/market_seed.py`：开发环境参考数据种子。
- 创建 `apps/api/app/api/v1/markets.py`：市场主数据只读 API。
- 创建 `apps/api/app/api/v1/dev_seed.py`：开发环境种子端点。
- 修改 `apps/api/app/main.py`：注册新 router。
- 创建 `apps/api/tests/test_market_master_data.py`：模型、服务、API 和种子测试。

前端文件：

- 创建 `apps/web/src/types/market.ts`：市场、交易所、证券、规则和交易时段 DTO。
- 修改 `apps/web/src/lib/api-client.ts`：增加市场和证券 API client。
- 创建 `apps/web/src/features/market/market-format.ts` 和测试。
- 创建 `apps/web/src/features/market/market-overview.tsx`：市场列表和规则摘要。
- 创建 `apps/web/src/features/market/instrument-list.tsx`：第一版证券列表。
- 创建 `apps/web/src/app/(main)/markets/page.tsx`。
- 创建 `apps/web/src/app/(main)/instruments/page.tsx`。
- 修改 `apps/web/src/components/layout/main-shell.tsx`：增加导航入口。

文档：

- 修改 `docs/api.md`：记录 M2 API。
- 修改 `docs/implementation_plan.md`：标记 M2 当前切片。
- 修改 `docs/testing.md`：加入市场主数据测试命令。

---

## 任务 1：后端模型与迁移

**文件：**

- 创建：`apps/api/app/models/market.py`
- 修改：`apps/api/app/models/__init__.py`
- 创建：`apps/api/alembic/versions/20260514_0002_market_master_data.py`
- 测试：`apps/api/tests/test_market_master_data.py`

### 步骤

- [ ] 先写失败测试：验证 `Market`、`Exchange`、`Instrument`、`MarketCalendar`、`MarketSession`、`MarketRule` 可以持久化并建立关系。
- [ ] 运行：

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_market_master_data_models_persist -q
```

预期：由于模型尚未创建，测试失败。

- [ ] 创建 `apps/api/app/models/market.py`，至少包含以下模型：

```python
class Market(Base): ...
class Exchange(Base): ...
class Instrument(Base): ...
class MarketCalendar(Base): ...
class MarketSession(Base): ...
class MarketRule(Base): ...
```

关键字段：

```text
Market: code, name, currency, timezone
Exchange: market_id, code, name
Instrument: market_id, exchange_id, symbol, name, instrument_type, lot_size, tick_size, listing_status
MarketCalendar: market_id, trade_date, is_open, note
MarketSession: market_id, name, start_time, end_time, order
MarketRule: market_id, exchange_id, rule_code, effective_from, effective_to, rules
```

- [ ] 在 `apps/api/app/models/__init__.py` 导出新增模型。
- [ ] 创建 Alembic 迁移，新增 `markets`、`exchanges`、`instruments`、`market_calendars`、`market_sessions`、`market_rules`。
- [ ] 为以下约束建唯一索引：

```text
markets.code
exchanges(market_id, code)
instruments(market_id, symbol)
market_calendars(market_id, trade_date)
market_sessions(market_id, name)
market_rules(market_id, exchange_id, rule_code, effective_from)
```

- [ ] 运行模型测试，预期通过。
- [ ] 运行迁移冒烟：

```bash
cd apps/api
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
```

预期：三个命令均退出 0。

- [ ] 提交：

```bash
git add apps/api/app/models apps/api/alembic apps/api/tests/test_market_master_data.py
git commit -m "feat: add market master data models"
```

## 任务 2：市场规则与交易日历服务

**文件：**

- 创建：`apps/api/app/services/market.py`
- 测试：`apps/api/tests/test_market_master_data.py`

### 步骤

- [ ] 先写失败测试：验证按交易日期选择有效市场规则。
- [ ] 先写失败测试：验证按 `market_code` 和 `trade_date` 判断市场是否开市。
- [ ] 运行：

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_get_active_market_rule_selects_by_trade_date tests/test_market_master_data.py::test_is_market_open_uses_calendar_date -q
```

预期：由于 `app.services.market` 尚未创建，测试失败。

- [ ] 创建 `apps/api/app/services/market.py`，实现：

```python
def get_market_by_code(db: Session, market_code: str) -> Market | None: ...

def get_active_market_rule(
    db: Session,
    market_code: str,
    rule_code: str,
    trade_date: date,
    exchange_code: str | None = None,
) -> MarketRule | None: ...

def is_market_open(db: Session, market_code: str, trade_date: date) -> bool: ...
```

规则选择要求：

- `effective_from <= trade_date`
- `effective_to is None` 或 `effective_to >= trade_date`
- 若传入 `exchange_code`，只返回对应交易所规则。
- 多个版本命中时选择 `effective_from` 最新的一条。

- [ ] 重新运行服务测试，预期通过。
- [ ] 提交：

```bash
git add apps/api/app/services/market.py apps/api/tests/test_market_master_data.py
git commit -m "feat: add market rule lookup service"
```

## 任务 3：市场主数据只读 API

**文件：**

- 创建：`apps/api/app/schemas/market.py`
- 创建：`apps/api/app/api/v1/markets.py`
- 修改：`apps/api/app/main.py`
- 测试：`apps/api/tests/test_market_master_data.py`

### 步骤

- [ ] 先写失败测试：`GET /api/v1/markets` 返回市场列表。
- [ ] 先写失败测试：`GET /api/v1/markets/{market_code}/rules?trade_date=YYYY-MM-DD` 返回该日期有效规则。
- [ ] 先写失败测试：`GET /api/v1/instruments?market=HK&q=Tencent` 可按市场和关键词筛选证券。
- [ ] 运行对应测试，预期由于路由未注册返回 404。
- [ ] 创建 `apps/api/app/schemas/market.py`，定义：

```python
class MarketRead(BaseModel): ...
class ExchangeRead(BaseModel): ...
class InstrumentRead(BaseModel): ...
class MarketCalendarRead(BaseModel): ...
class MarketSessionRead(BaseModel): ...
class MarketRuleRead(BaseModel): ...
```

所有 schema 使用：

```python
model_config = ConfigDict(from_attributes=True)
```

- [ ] 创建 `apps/api/app/api/v1/markets.py`，实现：

```text
GET /markets
GET /markets/{market_code}/calendar
GET /markets/{market_code}/sessions
GET /markets/{market_code}/rules
GET /instruments
```

查询约束：

- `calendar` 支持 `start` 和 `end`。
- `rules` 支持 `trade_date`，未传时返回全部规则版本。
- `instruments` 支持 `market`、`q` 和 `limit`，`limit` 范围为 1 到 200。

- [ ] 在 `apps/api/app/main.py` 注册 router：

```python
from app.api.v1.markets import router as markets_router

app.include_router(markets_router, prefix=settings.api_v1_prefix)
```

- [ ] 运行 API 测试，预期通过。
- [ ] 提交：

```bash
git add apps/api/app/schemas/market.py apps/api/app/api/v1/markets.py apps/api/app/main.py apps/api/tests/test_market_master_data.py
git commit -m "feat: expose market master data APIs"
```

## 任务 4：A 股与港股参考数据种子

**文件：**

- 创建：`apps/api/app/services/market_seed.py`
- 创建：`apps/api/app/api/v1/dev_seed.py`
- 修改：`apps/api/app/main.py`
- 测试：`apps/api/tests/test_market_master_data.py`

### 步骤

- [ ] 先写失败测试：`seed_reference_markets(db)` 连续执行两次后不会重复创建市场和交易所。
- [ ] 运行：

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_seed_reference_markets_is_idempotent -q
```

预期：由于 `app.services.market_seed` 尚未创建，测试失败。

- [ ] 创建 `apps/api/app/services/market_seed.py`，实现幂等 seed：

```python
def seed_reference_markets(db: Session) -> None: ...
```

必须写入：

```text
市场：
- CN / A Share / CNY / Asia/Shanghai
- HK / Hong Kong / HKD / Asia/Hong_Kong

交易所：
- SSE
- SZSE
- HKEX

交易时段：
- CN continuous_am 09:30-11:30
- CN continuous_pm 13:00-15:00
- HK auction_open 09:00-09:30
- HK continuous_am 09:30-12:00
- HK continuous_pm 13:00-16:00

规则：
- CN_A_T_PLUS_1
- HK_T_PLUS_0_TRADE
```

- [ ] 创建开发环境种子端点 `apps/api/app/api/v1/dev_seed.py`：

```text
POST /api/v1/dev/seed-market-reference
```

约束：

- `APP_ENV=production` 时返回 404。
- 非生产环境调用 `seed_reference_markets(db)`。

- [ ] 在 `apps/api/app/main.py` 注册 dev seed router。
- [ ] 运行 seed 测试，预期通过。
- [ ] 提交：

```bash
git add apps/api/app/services/market_seed.py apps/api/app/api/v1/dev_seed.py apps/api/app/main.py apps/api/tests/test_market_master_data.py
git commit -m "feat: seed reference markets"
```

## 任务 5：前端市场与证券页面

**文件：**

- 创建：`apps/web/src/types/market.ts`
- 修改：`apps/web/src/lib/api-client.ts`
- 创建：`apps/web/src/features/market/market-format.ts`
- 创建：`apps/web/src/features/market/market-format.test.ts`
- 创建：`apps/web/src/features/market/market-overview.tsx`
- 创建：`apps/web/src/features/market/instrument-list.tsx`
- 创建：`apps/web/src/app/(main)/markets/page.tsx`
- 创建：`apps/web/src/app/(main)/instruments/page.tsx`
- 修改：`apps/web/src/components/layout/main-shell.tsx`

### 步骤

- [ ] 先写失败测试：`formatMarketRuleValue` 可稳定格式化规则对象。
- [ ] 先写失败测试：`formatTradingSession` 可显示 `name start-end`。
- [ ] 运行：

```bash
npm run test --workspace web -- src/features/market/market-format.test.ts
```

预期：由于 `market-format` 尚未创建，测试失败。

- [ ] 创建 `apps/web/src/types/market.ts`：

```typescript
export type MarketRead = { ... };
export type InstrumentRead = { ... };
export type MarketRuleRead = { ... };
export type MarketSessionRead = { ... };
```

- [ ] 创建 `apps/web/src/features/market/market-format.ts`：

```typescript
export function formatMarketRuleValue(value: Record<string, unknown>) { ... }
export function formatTradingSession(session: { name: string; start_time: string; end_time: string }) { ... }
```

- [ ] 重新运行格式化测试，预期通过。
- [ ] 在 `apps/web/src/lib/api-client.ts` 增加：

```typescript
fetchMarkets(accessToken)
fetchMarketRules(accessToken, marketCode)
fetchMarketSessions(accessToken, marketCode)
fetchInstruments(accessToken, marketCode?)
```

- [ ] 创建 `MarketOverview`，展示市场、币种、时区、交易时段和规则摘要。
- [ ] 创建 `InstrumentList`，展示证券列表，列包含 `symbol`、`name`、`instrument_type`、`lot_size`、`tick_size`、`listing_status`。
- [ ] 创建 `/markets` 和 `/instruments` 页面，并使用 `MainShell` 包裹。
- [ ] 在主导航加入：

```text
Markets
Instruments
```

- [ ] 运行：

```bash
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

预期：全部通过。

- [ ] 提交：

```bash
git add apps/web/src/types/market.ts apps/web/src/lib/api-client.ts apps/web/src/features/market apps/web/src/app/'(main)'/markets apps/web/src/app/'(main)'/instruments apps/web/src/components/layout/main-shell.tsx
git commit -m "feat: add market master data views"
```

## 任务 6：文档与最终验证

**文件：**

- 修改：`docs/api.md`
- 修改：`docs/implementation_plan.md`
- 修改：`docs/testing.md`

### 步骤

- [ ] 在 `docs/api.md` 增加市场主数据端点：

```text
GET /api/v1/markets
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
POST /api/v1/dev/seed-market-reference
```

- [ ] 在 `docs/implementation_plan.md` 标记 M2 第一切片：

```text
SQLAlchemy 模型和 Alembic 迁移
按交易日期查询规则
按日期查询开闭市
只读 API
认证后前端市场和证券页面
非生产环境种子端点
```

- [ ] 在 `docs/testing.md` 增加市场主数据检查：

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
```

- [ ] 运行完整验证：

```bash
cd apps/api
uv run pytest -q
uv run ruff check .
uv run mypy app

cd ../..
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
docker compose -f compose.dev.yml config
```

预期：所有命令退出 0。

- [ ] 提交：

```bash
git add docs/api.md docs/implementation_plan.md docs/testing.md
git commit -m "docs: document market master data milestone"
```

## 自检

覆盖范围：

- 市场、交易所、证券、交易日历、交易时段和市场规则表由任务 1 覆盖。
- 按生效日期选择市场规则由任务 1 和任务 2 覆盖。
- 市场、规则、交易日历、交易时段和证券 API 由任务 3 覆盖。
- A 股和港股起始参考数据由任务 4 覆盖。
- 认证后前端页面由任务 5 覆盖。
- 文档和完整验证由任务 6 覆盖。

占位检查：

- 没有遗留占位说明。
- 每个任务都有明确文件路径、测试命令和预期结果。

类型一致性：

- 后端模型名与 schema、service 和测试导入保持一致。
- 前端 DTO 名与 API client 和组件导入保持一致。
