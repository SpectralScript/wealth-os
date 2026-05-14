# Milestone 2 Market Master Data Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first production-grade market and instrument master-data slice for A-share and Hong Kong markets, including versioned market rules, trading calendars, trading sessions, APIs, and minimal frontend views.

**Architecture:** Keep market structure in PostgreSQL through SQLAlchemy models and Alembic migrations. Put date-sensitive rule selection in a focused service layer so strategy, backtest, risk, and order modules can later depend on one stable contract. Expose read-first FastAPI endpoints and add lightweight Next.js pages behind the existing authenticated workspace.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy 2.x, Alembic, pytest, Next.js App Router, TypeScript, existing UI primitives.

---

## File Structure

Backend files:

- Create `apps/api/app/models/market.py` for `Market`, `Exchange`, `Instrument`, `MarketCalendar`, `MarketSession`, and `MarketRule`.
- Modify `apps/api/app/models/__init__.py` to export the new model classes.
- Create `apps/api/alembic/versions/20260514_0002_market_master_data.py` for database tables and indexes.
- Create `apps/api/app/schemas/market.py` for request/response models.
- Create `apps/api/app/services/market.py` for market rule and calendar lookup logic.
- Create `apps/api/app/api/v1/markets.py` for read APIs.
- Modify `apps/api/app/main.py` to include the market router.
- Create `apps/api/tests/test_market_master_data.py` for service and API tests.

Frontend files:

- Create `apps/web/src/types/market.ts` for market, exchange, instrument, calendar, session, and rule DTOs.
- Modify `apps/web/src/lib/api-client.ts` to add market/instrument fetch functions.
- Create `apps/web/src/features/market/market-overview.tsx` for the market list and rule summary.
- Create `apps/web/src/features/market/instrument-list.tsx` for the first instrument table.
- Create `apps/web/src/app/(main)/markets/page.tsx`.
- Create `apps/web/src/app/(main)/instruments/page.tsx`.
- Modify `apps/web/src/components/layout/main-shell.tsx` to add navigation entries.
- Create `apps/web/src/features/market/market-format.test.ts` for deterministic display helpers.

Docs:

- Modify `docs/api.md` to document M2 endpoints.
- Modify `docs/implementation_plan.md` to mark M2 as active once work starts.
- Modify `docs/testing.md` to add the market test commands.

---

## Task 1: Backend Models And Migration

**Files:**

- Create: `apps/api/app/models/market.py`
- Modify: `apps/api/app/models/__init__.py`
- Create: `apps/api/alembic/versions/20260514_0002_market_master_data.py`
- Test: `apps/api/tests/test_market_master_data.py`

- [ ] **Step 1: Write the failing model persistence test**

Add this to `apps/api/tests/test_market_master_data.py`:

```python
from collections.abc import Generator
from datetime import date, time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base
from app.db.session import get_db
from app.main import app
from app.models import Exchange, Instrument, Market, MarketCalendar, MarketRule, MarketSession

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_database() -> Generator[None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def test_market_master_data_models_persist() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with session_local() as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        instrument = Instrument(
            market=market,
            exchange=exchange,
            symbol="600000.SS",
            name="Pudong Development Bank",
            instrument_type="stock",
            lot_size=100,
            tick_size="0.01",
            listing_status="listed",
        )
        calendar = MarketCalendar(
            market=market,
            trade_date=date(2026, 5, 14),
            is_open=True,
            note="regular trading day",
        )
        session = MarketSession(
            market=market,
            name="continuous_am",
            start_time=time(9, 30),
            end_time=time(11, 30),
            order=1,
        )
        rule = MarketRule(
            market=market,
            exchange=exchange,
            rule_code="CN_A_MAIN_PRICE_LIMIT",
            effective_from=date(2026, 1, 1),
            effective_to=None,
            rules={"price_limit_pct": 0.1, "t_plus": 1, "lot_size": 100},
        )
        db.add_all([market, exchange, instrument, calendar, session, rule])
        db.commit()

        stored = db.scalar(select(Instrument).where(Instrument.symbol == "600000.SS"))

    assert stored is not None
    assert stored.market.code == "CN"
    assert stored.exchange.code == "SSE"
    assert stored.lot_size == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_market_master_data_models_persist -q
```

Expected: FAIL with an import error for `Exchange`, `Instrument`, `Market`, `MarketCalendar`, `MarketRule`, or `MarketSession`.

- [ ] **Step 3: Add the SQLAlchemy models**

Create `apps/api/app/models/market.py`:

```python
from datetime import date, datetime, time
from uuid import uuid4

from sqlalchemy import JSON, Boolean, Date, DateTime, ForeignKey, Integer, String, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.utcnow()


class Market(Base):
    __tablename__ = "markets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    code: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), nullable=False)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    exchanges: Mapped[list["Exchange"]] = relationship(back_populates="market")
    instruments: Mapped[list["Instrument"]] = relationship(back_populates="market")
    calendars: Mapped[list["MarketCalendar"]] = relationship(back_populates="market")
    sessions: Mapped[list["MarketSession"]] = relationship(back_populates="market")
    rules: Mapped[list["MarketRule"]] = relationship(back_populates="market")


class Exchange(Base):
    __tablename__ = "exchanges"
    __table_args__ = (UniqueConstraint("market_id", "code", name="uq_exchanges_market_code"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    market: Mapped[Market] = relationship(back_populates="exchanges")
    instruments: Mapped[list["Instrument"]] = relationship(back_populates="exchange")
    rules: Mapped[list["MarketRule"]] = relationship(back_populates="exchange")


class Instrument(Base):
    __tablename__ = "instruments"
    __table_args__ = (UniqueConstraint("market_id", "symbol", name="uq_instruments_market_symbol"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    exchange_id: Mapped[str] = mapped_column(ForeignKey("exchanges.id"), index=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    instrument_type: Mapped[str] = mapped_column(String(40), nullable=False)
    lot_size: Mapped[int] = mapped_column(Integer, nullable=False)
    tick_size: Mapped[str] = mapped_column(String(32), nullable=False)
    listing_status: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    market: Mapped[Market] = relationship(back_populates="instruments")
    exchange: Mapped[Exchange] = relationship(back_populates="instruments")


class MarketCalendar(Base):
    __tablename__ = "market_calendars"
    __table_args__ = (UniqueConstraint("market_id", "trade_date", name="uq_market_calendars_market_date"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False)
    note: Mapped[str | None] = mapped_column(String(255))

    market: Mapped[Market] = relationship(back_populates="calendars")


class MarketSession(Base):
    __tablename__ = "market_sessions"
    __table_args__ = (UniqueConstraint("market_id", "name", name="uq_market_sessions_market_name"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False)

    market: Mapped[Market] = relationship(back_populates="sessions")


class MarketRule(Base):
    __tablename__ = "market_rules"
    __table_args__ = (
        UniqueConstraint("market_id", "exchange_id", "rule_code", "effective_from", name="uq_market_rules_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True, nullable=False)
    exchange_id: Mapped[str | None] = mapped_column(ForeignKey("exchanges.id"), index=True)
    rule_code: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, index=True)
    rules: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)

    market: Mapped[Market] = relationship(back_populates="rules")
    exchange: Mapped[Exchange | None] = relationship(back_populates="rules")
```

Modify `apps/api/app/models/__init__.py`:

```python
from app.models.auth import AuditLog, LoginSession, Role, User, UserRole
from app.models.market import Exchange, Instrument, Market, MarketCalendar, MarketRule, MarketSession

__all__ = [
    "AuditLog",
    "Exchange",
    "Instrument",
    "LoginSession",
    "Market",
    "MarketCalendar",
    "MarketRule",
    "MarketSession",
    "Role",
    "User",
    "UserRole",
]
```

- [ ] **Step 4: Add Alembic migration**

Create `apps/api/alembic/versions/20260514_0002_market_master_data.py`:

```python
"""market master data

Revision ID: 20260514_0002
Revises: 20260513_0001
Create Date: 2026-05-14 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260514_0002"
down_revision: str | None = "20260513_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "markets",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("timezone", sa.String(length=80), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_markets_code"), "markets", ["code"], unique=True)

    op.create_table(
        "exchanges",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("code", sa.String(length=24), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "code", name="uq_exchanges_market_code"),
    )
    op.create_index(op.f("ix_exchanges_code"), "exchanges", ["code"], unique=False)
    op.create_index(op.f("ix_exchanges_market_id"), "exchanges", ["market_id"], unique=False)

    op.create_table(
        "instruments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("exchange_id", sa.String(length=36), nullable=False),
        sa.Column("symbol", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("instrument_type", sa.String(length=40), nullable=False),
        sa.Column("lot_size", sa.Integer(), nullable=False),
        sa.Column("tick_size", sa.String(length=32), nullable=False),
        sa.Column("listing_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["exchange_id"], ["exchanges.id"]),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "symbol", name="uq_instruments_market_symbol"),
    )
    op.create_index(op.f("ix_instruments_exchange_id"), "instruments", ["exchange_id"], unique=False)
    op.create_index(op.f("ix_instruments_listing_status"), "instruments", ["listing_status"], unique=False)
    op.create_index(op.f("ix_instruments_market_id"), "instruments", ["market_id"], unique=False)
    op.create_index(op.f("ix_instruments_symbol"), "instruments", ["symbol"], unique=False)

    op.create_table(
        "market_calendars",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "trade_date", name="uq_market_calendars_market_date"),
    )
    op.create_index(op.f("ix_market_calendars_market_id"), "market_calendars", ["market_id"], unique=False)
    op.create_index(op.f("ix_market_calendars_trade_date"), "market_calendars", ["trade_date"], unique=False)

    op.create_table(
        "market_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "name", name="uq_market_sessions_market_name"),
    )
    op.create_index(op.f("ix_market_sessions_market_id"), "market_sessions", ["market_id"], unique=False)

    op.create_table(
        "market_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("market_id", sa.String(length=36), nullable=False),
        sa.Column("exchange_id", sa.String(length=36), nullable=True),
        sa.Column("rule_code", sa.String(length=80), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["exchange_id"], ["exchanges.id"]),
        sa.ForeignKeyConstraint(["market_id"], ["markets.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("market_id", "exchange_id", "rule_code", "effective_from", name="uq_market_rules_version"),
    )
    op.create_index(op.f("ix_market_rules_effective_from"), "market_rules", ["effective_from"], unique=False)
    op.create_index(op.f("ix_market_rules_effective_to"), "market_rules", ["effective_to"], unique=False)
    op.create_index(op.f("ix_market_rules_exchange_id"), "market_rules", ["exchange_id"], unique=False)
    op.create_index(op.f("ix_market_rules_market_id"), "market_rules", ["market_id"], unique=False)
    op.create_index(op.f("ix_market_rules_rule_code"), "market_rules", ["rule_code"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_market_rules_rule_code"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_market_id"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_exchange_id"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_effective_to"), table_name="market_rules")
    op.drop_index(op.f("ix_market_rules_effective_from"), table_name="market_rules")
    op.drop_table("market_rules")
    op.drop_index(op.f("ix_market_sessions_market_id"), table_name="market_sessions")
    op.drop_table("market_sessions")
    op.drop_index(op.f("ix_market_calendars_trade_date"), table_name="market_calendars")
    op.drop_index(op.f("ix_market_calendars_market_id"), table_name="market_calendars")
    op.drop_table("market_calendars")
    op.drop_index(op.f("ix_instruments_symbol"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_market_id"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_listing_status"), table_name="instruments")
    op.drop_index(op.f("ix_instruments_exchange_id"), table_name="instruments")
    op.drop_table("instruments")
    op.drop_index(op.f("ix_exchanges_market_id"), table_name="exchanges")
    op.drop_index(op.f("ix_exchanges_code"), table_name="exchanges")
    op.drop_table("exchanges")
    op.drop_index(op.f("ix_markets_code"), table_name="markets")
    op.drop_table("markets")
```

- [ ] **Step 5: Run the model test to verify it passes**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_market_master_data_models_persist -q
```

Expected: PASS.

- [ ] **Step 6: Run migration smoke**

Run:

```bash
cd apps/api
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
```

Expected: each command exits 0.

- [ ] **Step 7: Commit**

Run:

```bash
git add apps/api/app/models apps/api/alembic apps/api/tests/test_market_master_data.py
git commit -m "feat: add market master data models"
```

## Task 2: Market Services For Rule And Calendar Lookup

**Files:**

- Create: `apps/api/app/services/market.py`
- Test: `apps/api/tests/test_market_master_data.py`

- [ ] **Step 1: Add failing service tests**

Append to `apps/api/tests/test_market_master_data.py`:

```python
from app.services.market import get_active_market_rule, is_market_open


def seed_market_rules(db: Session) -> Market:
    market = Market(code="HK", name="Hong Kong", currency="HKD", timezone="Asia/Hong_Kong")
    exchange = Exchange(code="HKEX", market=market, name="Hong Kong Exchange")
    old_rule = MarketRule(
        market=market,
        exchange=exchange,
        rule_code="HK_BOARD_LOT",
        effective_from=date(2025, 1, 1),
        effective_to=date(2026, 6, 30),
        rules={"lot_size_source": "instrument"},
    )
    new_rule = MarketRule(
        market=market,
        exchange=exchange,
        rule_code="HK_BOARD_LOT",
        effective_from=date(2026, 7, 1),
        effective_to=None,
        rules={"lot_size_source": "instrument", "auction_session": "closing"},
    )
    db.add_all([market, exchange, old_rule, new_rule])
    db.commit()
    return market


def test_get_active_market_rule_selects_by_trade_date() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with session_local() as db:
        market = seed_market_rules(db)
        rule = get_active_market_rule(db, market_code=market.code, rule_code="HK_BOARD_LOT", trade_date=date(2026, 7, 2))

    assert rule is not None
    assert rule.rules["auction_session"] == "closing"


def test_is_market_open_uses_calendar_date() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with session_local() as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        db.add_all(
            [
                market,
                MarketCalendar(market=market, trade_date=date(2026, 5, 14), is_open=True),
                MarketCalendar(market=market, trade_date=date(2026, 5, 15), is_open=False, note="holiday"),
            ]
        )
        db.commit()

        assert is_market_open(db, "CN", date(2026, 5, 14)) is True
        assert is_market_open(db, "CN", date(2026, 5, 15)) is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_get_active_market_rule_selects_by_trade_date tests/test_market_master_data.py::test_is_market_open_uses_calendar_date -q
```

Expected: FAIL with `ModuleNotFoundError: No module named 'app.services.market'`.

- [ ] **Step 3: Implement service functions**

Create `apps/api/app/services/market.py`:

```python
from datetime import date

from sqlalchemy import Select, and_, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.market import Market, MarketCalendar, MarketRule


def market_by_code_query(market_code: str) -> Select[tuple[Market]]:
    return select(Market).where(Market.code == market_code)


def get_market_by_code(db: Session, market_code: str) -> Market | None:
    return db.scalar(market_by_code_query(market_code))


def get_active_market_rule(
    db: Session,
    market_code: str,
    rule_code: str,
    trade_date: date,
    exchange_code: str | None = None,
) -> MarketRule | None:
    query = (
        select(MarketRule)
        .join(Market)
        .options(selectinload(MarketRule.market), selectinload(MarketRule.exchange))
        .where(
            Market.code == market_code,
            MarketRule.rule_code == rule_code,
            MarketRule.effective_from <= trade_date,
            or_(MarketRule.effective_to.is_(None), MarketRule.effective_to >= trade_date),
        )
        .order_by(MarketRule.effective_from.desc())
    )
    if exchange_code is not None:
        query = query.where(and_(MarketRule.exchange.has(code=exchange_code)))
    return db.scalar(query)


def is_market_open(db: Session, market_code: str, trade_date: date) -> bool:
    calendar = db.scalar(
        select(MarketCalendar).join(Market).where(Market.code == market_code, MarketCalendar.trade_date == trade_date)
    )
    return bool(calendar and calendar.is_open)
```

- [ ] **Step 4: Run service tests to verify they pass**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_get_active_market_rule_selects_by_trade_date tests/test_market_master_data.py::test_is_market_open_uses_calendar_date -q
```

Expected: PASS.

- [ ] **Step 5: Commit**

Run:

```bash
git add apps/api/app/services/market.py apps/api/tests/test_market_master_data.py
git commit -m "feat: add market rule lookup service"
```

## Task 3: Market Read APIs

**Files:**

- Create: `apps/api/app/schemas/market.py`
- Create: `apps/api/app/api/v1/markets.py`
- Modify: `apps/api/app/main.py`
- Test: `apps/api/tests/test_market_master_data.py`

- [ ] **Step 1: Add failing API tests**

Append to `apps/api/tests/test_market_master_data.py`:

```python
def test_market_api_lists_markets_and_rules() -> None:
    with next(app.dependency_overrides[get_db]()) as db:
        market = Market(code="CN", name="A Share", currency="CNY", timezone="Asia/Shanghai")
        exchange = Exchange(code="SSE", market=market, name="Shanghai Stock Exchange")
        db.add_all(
            [
                market,
                exchange,
                MarketRule(
                    market=market,
                    exchange=exchange,
                    rule_code="CN_A_T_PLUS_1",
                    effective_from=date(2026, 1, 1),
                    rules={"sell_after_days": 1},
                ),
            ]
        )
        db.commit()

    markets = client.get("/api/v1/markets")
    rules = client.get("/api/v1/markets/CN/rules", params={"trade_date": "2026-05-14"})

    assert markets.status_code == 200
    assert markets.json()[0]["code"] == "CN"
    assert rules.status_code == 200
    assert rules.json()[0]["rule_code"] == "CN_A_T_PLUS_1"


def test_instrument_api_filters_by_market_and_query() -> None:
    with next(app.dependency_overrides[get_db]()) as db:
        market = Market(code="HK", name="Hong Kong", currency="HKD", timezone="Asia/Hong_Kong")
        exchange = Exchange(code="HKEX", market=market, name="Hong Kong Exchange")
        db.add_all(
            [
                market,
                exchange,
                Instrument(
                    market=market,
                    exchange=exchange,
                    symbol="00700.HK",
                    name="Tencent Holdings",
                    instrument_type="stock",
                    lot_size=100,
                    tick_size="0.01",
                    listing_status="listed",
                ),
            ]
        )
        db.commit()

    response = client.get("/api/v1/instruments", params={"market": "HK", "q": "Tencent"})

    assert response.status_code == 200
    assert response.json()[0]["symbol"] == "00700.HK"
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_market_api_lists_markets_and_rules tests/test_market_master_data.py::test_instrument_api_filters_by_market_and_query -q
```

Expected: FAIL with 404 responses because routes are not registered.

- [ ] **Step 3: Add schemas**

Create `apps/api/app/schemas/market.py`:

```python
from datetime import date, time

from pydantic import BaseModel, ConfigDict


class MarketRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    name: str
    currency: str
    timezone: str


class ExchangeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    market_id: str
    code: str
    name: str


class InstrumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    market_id: str
    exchange_id: str
    symbol: str
    name: str
    instrument_type: str
    lot_size: int
    tick_size: str
    listing_status: str


class MarketCalendarRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    market_id: str
    trade_date: date
    is_open: bool
    note: str | None


class MarketSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    market_id: str
    name: str
    start_time: time
    end_time: time
    order: int


class MarketRuleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    market_id: str
    exchange_id: str | None
    rule_code: str
    effective_from: date
    effective_to: date | None
    rules: dict[str, object]
```

- [ ] **Step 4: Add API router**

Create `apps/api/app/api/v1/markets.py`:

```python
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.market import Instrument, Market, MarketCalendar, MarketRule, MarketSession
from app.schemas.market import InstrumentRead, MarketCalendarRead, MarketRead, MarketRuleRead, MarketSessionRead

router = APIRouter(tags=["markets"])


@router.get("/markets", response_model=list[MarketRead])
def list_markets(db: Annotated[Session, Depends(get_db)]) -> list[Market]:
    return list(db.scalars(select(Market).order_by(Market.code)))


@router.get("/markets/{market_code}/calendar", response_model=list[MarketCalendarRead])
def market_calendar(
    market_code: str,
    db: Annotated[Session, Depends(get_db)],
    start: date | None = None,
    end: date | None = None,
) -> list[MarketCalendar]:
    query = select(MarketCalendar).join(Market).where(Market.code == market_code)
    if start is not None:
        query = query.where(MarketCalendar.trade_date >= start)
    if end is not None:
        query = query.where(MarketCalendar.trade_date <= end)
    return list(db.scalars(query.order_by(MarketCalendar.trade_date)))


@router.get("/markets/{market_code}/sessions", response_model=list[MarketSessionRead])
def market_sessions(market_code: str, db: Annotated[Session, Depends(get_db)]) -> list[MarketSession]:
    return list(
        db.scalars(
            select(MarketSession).join(Market).where(Market.code == market_code).order_by(MarketSession.order)
        )
    )


@router.get("/markets/{market_code}/rules", response_model=list[MarketRuleRead])
def market_rules(
    market_code: str,
    db: Annotated[Session, Depends(get_db)],
    trade_date: date | None = None,
) -> list[MarketRule]:
    query = select(MarketRule).join(Market).where(Market.code == market_code)
    if trade_date is not None:
        query = query.where(
            MarketRule.effective_from <= trade_date,
            or_(MarketRule.effective_to.is_(None), MarketRule.effective_to >= trade_date),
        )
    return list(db.scalars(query.order_by(MarketRule.rule_code, MarketRule.effective_from.desc())))


@router.get("/instruments", response_model=list[InstrumentRead])
def list_instruments(
    db: Annotated[Session, Depends(get_db)],
    market: str | None = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[Instrument]:
    query = select(Instrument).join(Market)
    if market is not None:
        query = query.where(Market.code == market)
    if q:
        pattern = f"%{q}%"
        query = query.where(or_(Instrument.symbol.ilike(pattern), Instrument.name.ilike(pattern)))
    return list(db.scalars(query.order_by(Instrument.symbol).limit(limit)))
```

Modify `apps/api/app/main.py`:

```python
from app.api.v1.markets import router as markets_router

# inside create_app after auth router:
app.include_router(markets_router, prefix=settings.api_v1_prefix)
```

- [ ] **Step 5: Run API tests to verify they pass**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_market_api_lists_markets_and_rules tests/test_market_master_data.py::test_instrument_api_filters_by_market_and_query -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
git add apps/api/app/schemas/market.py apps/api/app/api/v1/markets.py apps/api/app/main.py apps/api/tests/test_market_master_data.py
git commit -m "feat: expose market master data APIs"
```

## Task 4: Seed Minimal A Share And Hong Kong Reference Data

**Files:**

- Create: `apps/api/app/services/market_seed.py`
- Create: `apps/api/app/api/v1/dev_seed.py`
- Modify: `apps/api/app/main.py`
- Test: `apps/api/tests/test_market_master_data.py`

- [ ] **Step 1: Add failing idempotent seed test**

Append to `apps/api/tests/test_market_master_data.py`:

```python
from app.services.market_seed import seed_reference_markets


def test_seed_reference_markets_is_idempotent() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with session_local() as db:
        seed_reference_markets(db)
        seed_reference_markets(db)
        markets = list(db.scalars(select(Market).order_by(Market.code)))
        exchanges = list(db.scalars(select(Exchange).order_by(Exchange.code)))

    assert [market.code for market in markets] == ["CN", "HK"]
    assert [exchange.code for exchange in exchanges] == ["HKEX", "SSE", "SZSE"]
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_seed_reference_markets_is_idempotent -q
```

Expected: FAIL with missing `app.services.market_seed`.

- [ ] **Step 3: Implement seed service**

Create `apps/api/app/services/market_seed.py`:

```python
from datetime import date, time

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.market import Exchange, Market, MarketCalendar, MarketRule, MarketSession


def get_or_create_market(db: Session, code: str, name: str, currency: str, timezone: str) -> Market:
    market = db.scalar(select(Market).where(Market.code == code))
    if market is None:
        market = Market(code=code, name=name, currency=currency, timezone=timezone)
        db.add(market)
        db.flush()
    return market


def get_or_create_exchange(db: Session, market: Market, code: str, name: str) -> Exchange:
    exchange = db.scalar(select(Exchange).where(Exchange.market_id == market.id, Exchange.code == code))
    if exchange is None:
        exchange = Exchange(market=market, code=code, name=name)
        db.add(exchange)
        db.flush()
    return exchange


def seed_session(db: Session, market: Market, name: str, start_time: time, end_time: time, order: int) -> None:
    exists = db.scalar(select(MarketSession).where(MarketSession.market_id == market.id, MarketSession.name == name))
    if exists is None:
        db.add(MarketSession(market=market, name=name, start_time=start_time, end_time=end_time, order=order))


def seed_rule(
    db: Session,
    market: Market,
    exchange: Exchange | None,
    rule_code: str,
    effective_from: date,
    rules: dict[str, object],
) -> None:
    exists = db.scalar(
        select(MarketRule).where(
            MarketRule.market_id == market.id,
            MarketRule.exchange_id == (exchange.id if exchange else None),
            MarketRule.rule_code == rule_code,
            MarketRule.effective_from == effective_from,
        )
    )
    if exists is None:
        db.add(
            MarketRule(
                market=market,
                exchange=exchange,
                rule_code=rule_code,
                effective_from=effective_from,
                rules=rules,
            )
        )


def seed_reference_markets(db: Session) -> None:
    cn = get_or_create_market(db, "CN", "A Share", "CNY", "Asia/Shanghai")
    hk = get_or_create_market(db, "HK", "Hong Kong", "HKD", "Asia/Hong_Kong")
    sse = get_or_create_exchange(db, cn, "SSE", "Shanghai Stock Exchange")
    szse = get_or_create_exchange(db, cn, "SZSE", "Shenzhen Stock Exchange")
    hkex = get_or_create_exchange(db, hk, "HKEX", "Hong Kong Exchange")

    seed_session(db, cn, "continuous_am", time(9, 30), time(11, 30), 1)
    seed_session(db, cn, "continuous_pm", time(13, 0), time(15, 0), 2)
    seed_session(db, hk, "auction_open", time(9, 0), time(9, 30), 1)
    seed_session(db, hk, "continuous_am", time(9, 30), time(12, 0), 2)
    seed_session(db, hk, "continuous_pm", time(13, 0), time(16, 0), 3)

    seed_rule(db, cn, sse, "CN_A_T_PLUS_1", date(2026, 1, 1), {"sell_after_days": 1})
    seed_rule(db, cn, szse, "CN_A_T_PLUS_1", date(2026, 1, 1), {"sell_after_days": 1})
    seed_rule(db, hk, hkex, "HK_T_PLUS_0_TRADE", date(2026, 1, 1), {"sell_after_days": 0, "settlement": "T+2"})

    for market in (cn, hk):
        for trade_date in (date(2026, 5, 14), date(2026, 5, 15)):
            exists = db.scalar(
                select(MarketCalendar).where(
                    MarketCalendar.market_id == market.id,
                    MarketCalendar.trade_date == trade_date,
                )
            )
            if exists is None:
                db.add(MarketCalendar(market=market, trade_date=trade_date, is_open=True))

    db.commit()
```

- [ ] **Step 4: Add dev-only seed endpoint**

Create `apps/api/app/api/v1/dev_seed.py`:

```python
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.services.market_seed import seed_reference_markets

router = APIRouter(prefix="/dev", tags=["dev"])


@router.post("/seed-market-reference")
def seed_market_reference(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    settings = get_settings()
    if settings.environment == "production":
        raise HTTPException(status_code=404, detail="Not found.")
    seed_reference_markets(db)
    return {"status": "seeded"}
```

Modify `apps/api/app/main.py`:

```python
from app.api.v1.dev_seed import router as dev_seed_router

# inside create_app:
app.include_router(dev_seed_router, prefix=settings.api_v1_prefix)
```

- [ ] **Step 5: Run seed test**

Run:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py::test_seed_reference_markets_is_idempotent -q
```

Expected: PASS.

- [ ] **Step 6: Commit**

Run:

```bash
git add apps/api/app/services/market_seed.py apps/api/app/api/v1/dev_seed.py apps/api/app/main.py apps/api/tests/test_market_master_data.py
git commit -m "feat: seed reference markets"
```

## Task 5: Frontend Market And Instrument Views

**Files:**

- Create: `apps/web/src/types/market.ts`
- Modify: `apps/web/src/lib/api-client.ts`
- Create: `apps/web/src/features/market/market-format.test.ts`
- Create: `apps/web/src/features/market/market-format.ts`
- Create: `apps/web/src/features/market/market-overview.tsx`
- Create: `apps/web/src/features/market/instrument-list.tsx`
- Create: `apps/web/src/app/(main)/markets/page.tsx`
- Create: `apps/web/src/app/(main)/instruments/page.tsx`
- Modify: `apps/web/src/components/layout/main-shell.tsx`

- [ ] **Step 1: Add failing frontend format tests**

Create `apps/web/src/features/market/market-format.test.ts`:

```typescript
import { describe, expect, it } from "vitest";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

describe("market formatting", () => {
  it("formats nested market rule values predictably", () => {
    expect(formatMarketRuleValue({ sell_after_days: 1, settlement: "T+1" })).toBe(
      "sell_after_days: 1, settlement: T+1",
    );
  });

  it("formats trading sessions with start and end time", () => {
    expect(formatTradingSession({ name: "continuous_am", start_time: "09:30:00", end_time: "11:30:00" })).toBe(
      "continuous_am 09:30-11:30",
    );
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```bash
npm run test --workspace web -- src/features/market/market-format.test.ts
```

Expected: FAIL with missing `./market-format`.

- [ ] **Step 3: Add frontend market types and format helpers**

Create `apps/web/src/types/market.ts`:

```typescript
export type MarketRead = {
  id: string;
  code: string;
  name: string;
  currency: string;
  timezone: string;
};

export type InstrumentRead = {
  id: string;
  market_id: string;
  exchange_id: string;
  symbol: string;
  name: string;
  instrument_type: string;
  lot_size: number;
  tick_size: string;
  listing_status: string;
};

export type MarketRuleRead = {
  id: string;
  market_id: string;
  exchange_id: string | null;
  rule_code: string;
  effective_from: string;
  effective_to: string | null;
  rules: Record<string, unknown>;
};

export type MarketSessionRead = {
  id: string;
  market_id: string;
  name: string;
  start_time: string;
  end_time: string;
  order: number;
};
```

Create `apps/web/src/features/market/market-format.ts`:

```typescript
type SessionLike = {
  name: string;
  start_time: string;
  end_time: string;
};

export function formatMarketRuleValue(value: Record<string, unknown>) {
  return Object.entries(value)
    .sort(([left], [right]) => left.localeCompare(right))
    .map(([key, item]) => `${key}: ${String(item)}`)
    .join(", ");
}

export function formatTradingSession(session: SessionLike) {
  return `${session.name} ${session.start_time.slice(0, 5)}-${session.end_time.slice(0, 5)}`;
}
```

- [ ] **Step 4: Run format tests to verify they pass**

Run:

```bash
npm run test --workspace web -- src/features/market/market-format.test.ts
```

Expected: PASS.

- [ ] **Step 5: Add API client functions**

Modify `apps/web/src/lib/api-client.ts`:

```typescript
import type { InstrumentRead, MarketRead, MarketRuleRead, MarketSessionRead } from "@/types/market";

export async function fetchMarkets(accessToken: string): Promise<MarketRead[]> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/markets`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json() as Promise<MarketRead[]>;
}

export async function fetchMarketRules(accessToken: string, marketCode: string): Promise<MarketRuleRead[]> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/markets/${marketCode}/rules`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json() as Promise<MarketRuleRead[]>;
}

export async function fetchMarketSessions(accessToken: string, marketCode: string): Promise<MarketSessionRead[]> {
  const response = await fetch(`${getApiBaseUrl()}/api/v1/markets/${marketCode}/sessions`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json() as Promise<MarketSessionRead[]>;
}

export async function fetchInstruments(accessToken: string, marketCode?: string): Promise<InstrumentRead[]> {
  const params = new URLSearchParams();
  if (marketCode) {
    params.set("market", marketCode);
  }
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const response = await fetch(`${getApiBaseUrl()}/api/v1/instruments${suffix}`, {
    headers: { Authorization: `Bearer ${accessToken}` },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new Error(await parseError(response));
  }
  return response.json() as Promise<InstrumentRead[]>;
}
```

- [ ] **Step 6: Add market overview component**

Create `apps/web/src/features/market/market-overview.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { StatusPill } from "@/components/ui/status-pill";
import { useSession } from "@/features/auth/session-context";
import { fetchMarketRules, fetchMarketSessions, fetchMarkets } from "@/lib/api-client";
import type { MarketRead, MarketRuleRead, MarketSessionRead } from "@/types/market";

import { formatMarketRuleValue, formatTradingSession } from "./market-format";

export function MarketOverview() {
  const { accessToken } = useSession();
  const [markets, setMarkets] = useState<MarketRead[]>([]);
  const [rules, setRules] = useState<Record<string, MarketRuleRead[]>>({});
  const [sessions, setSessions] = useState<Record<string, MarketSessionRead[]>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      if (!accessToken) {
        return;
      }
      try {
        const marketRows = await fetchMarkets(accessToken);
        setMarkets(marketRows);
        const rulePairs = await Promise.all(
          marketRows.map(async (market) => [market.code, await fetchMarketRules(accessToken, market.code)] as const),
        );
        const sessionPairs = await Promise.all(
          marketRows.map(async (market) => [market.code, await fetchMarketSessions(accessToken, market.code)] as const),
        );
        setRules(Object.fromEntries(rulePairs));
        setSessions(Object.fromEntries(sessionPairs));
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Failed to load markets.");
      }
    }
    void load();
  }, [accessToken]);

  return (
    <section className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Markets</CardTitle>
          <CardDescription>Configured markets, trading sessions, and date-versioned rules.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          {error ? <p className="rounded-md bg-danger/10 p-3 text-sm text-danger">{error}</p> : null}
          {markets.map((market) => (
            <article className="rounded-lg border border-border bg-white p-4 shadow-panel" key={market.id}>
              <div className="flex flex-wrap items-center gap-3">
                <h2 className="text-base font-semibold text-foreground">{market.name}</h2>
                <StatusPill tone="neutral">{market.code}</StatusPill>
                <span className="text-sm text-muted-foreground">
                  {market.currency} · {market.timezone}
                </span>
              </div>
              <div className="mt-4 grid gap-4 lg:grid-cols-2">
                <div>
                  <h3 className="text-sm font-semibold text-foreground">Sessions</h3>
                  <ul className="mt-2 flex flex-col gap-2 text-sm text-muted-foreground">
                    {(sessions[market.code] ?? []).map((session) => (
                      <li key={session.id}>{formatTradingSession(session)}</li>
                    ))}
                  </ul>
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-foreground">Rules</h3>
                  <ul className="mt-2 flex flex-col gap-2 text-sm text-muted-foreground">
                    {(rules[market.code] ?? []).map((rule) => (
                      <li key={rule.id}>
                        {rule.rule_code}: {formatMarketRuleValue(rule.rules)}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            </article>
          ))}
        </CardContent>
      </Card>
    </section>
  );
}
```

- [ ] **Step 7: Add instrument list component**

Create `apps/web/src/features/market/instrument-list.tsx`:

```tsx
"use client";

import { useEffect, useState } from "react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useSession } from "@/features/auth/session-context";
import { fetchInstruments } from "@/lib/api-client";
import type { InstrumentRead } from "@/types/market";

export function InstrumentList() {
  const { accessToken } = useSession();
  const [instruments, setInstruments] = useState<InstrumentRead[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    async function load() {
      if (!accessToken) {
        return;
      }
      try {
        setInstruments(await fetchInstruments(accessToken));
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : "Failed to load instruments.");
      }
    }
    void load();
  }, [accessToken]);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Instruments</CardTitle>
        <CardDescription>Tradable securities from the market master-data registry.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {error ? <p className="rounded-md bg-danger/10 p-3 text-sm text-danger">{error}</p> : null}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] border-collapse text-sm">
            <thead>
              <tr className="border-b border-border text-left text-muted-foreground">
                <th className="py-2 pr-4 font-medium">Symbol</th>
                <th className="py-2 pr-4 font-medium">Name</th>
                <th className="py-2 pr-4 font-medium">Type</th>
                <th className="py-2 pr-4 font-medium">Lot</th>
                <th className="py-2 pr-4 font-medium">Tick</th>
                <th className="py-2 pr-4 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {instruments.map((instrument) => (
                <tr className="border-b border-border" key={instrument.id}>
                  <td className="py-2 pr-4 font-medium text-foreground">{instrument.symbol}</td>
                  <td className="py-2 pr-4 text-foreground">{instrument.name}</td>
                  <td className="py-2 pr-4 text-muted-foreground">{instrument.instrument_type}</td>
                  <td className="py-2 pr-4 text-muted-foreground">{instrument.lot_size}</td>
                  <td className="py-2 pr-4 text-muted-foreground">{instrument.tick_size}</td>
                  <td className="py-2 pr-4 text-muted-foreground">{instrument.listing_status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}
```

- [ ] **Step 8: Add pages and nav**

Create `apps/web/src/app/(main)/markets/page.tsx`:

```tsx
import { MainShell } from "@/components/layout/main-shell";
import { MarketOverview } from "@/features/market/market-overview";

export default function MarketsPage() {
  return (
    <MainShell>
      <MarketOverview />
    </MainShell>
  );
}
```

Create `apps/web/src/app/(main)/instruments/page.tsx`:

```tsx
import { MainShell } from "@/components/layout/main-shell";
import { InstrumentList } from "@/features/market/instrument-list";

export default function InstrumentsPage() {
  return (
    <MainShell>
      <InstrumentList />
    </MainShell>
  );
}
```

Modify `apps/web/src/components/layout/main-shell.tsx`:

```tsx
const navItems = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/markets", label: "Markets" },
  { href: "/instruments", label: "Instruments" },
  { href: "/watchlist", label: "Watchlist" },
  { href: "/strategies", label: "Strategies" },
  { href: "/risk", label: "Risk" },
  { href: "/reviews", label: "Reviews" },
  { href: "/settings/sessions", label: "Sessions" },
];
```

- [ ] **Step 9: Run frontend checks**

Run:

```bash
npm run test --workspace web
npm run lint --workspace web
npm run typecheck --workspace web
npm run build --workspace web
```

Expected: all commands exit 0.

- [ ] **Step 10: Commit**

Run:

```bash
git add apps/web/src/types/market.ts apps/web/src/lib/api-client.ts apps/web/src/features/market apps/web/src/app/'(main)'/markets apps/web/src/app/'(main)'/instruments apps/web/src/components/layout/main-shell.tsx
git commit -m "feat: add market master data views"
```

## Task 6: Documentation And Final Verification

**Files:**

- Modify: `docs/api.md`
- Modify: `docs/implementation_plan.md`
- Modify: `docs/testing.md`

- [ ] **Step 1: Update API docs**

Add to `docs/api.md`:

````markdown
## Market Master Data

Current M2 endpoints:

```text
GET /api/v1/markets
GET /api/v1/markets/{market_code}/calendar
GET /api/v1/markets/{market_code}/sessions
GET /api/v1/markets/{market_code}/rules
GET /api/v1/instruments
POST /api/v1/dev/seed-market-reference
```

Market rules are date-versioned with `effective_from` and `effective_to`. Any future strategy, backtest, risk, or order code must resolve rules by market, exchange when applicable, rule code, and trade date.
````

- [ ] **Step 2: Update implementation plan**

In `docs/implementation_plan.md`, set M2 status to active and add:

```markdown
M2 first slice includes:

- SQLAlchemy models and Alembic migration for markets, exchanges, instruments, calendars, sessions, and rules.
- Rule lookup by trade date.
- Calendar open/closed lookup.
- Read APIs and minimal authenticated frontend pages.
- Seed endpoint restricted away from production.
```

- [ ] **Step 3: Update testing docs**

Add to `docs/testing.md`:

````markdown
Market master-data checks:

```bash
cd apps/api
uv run pytest tests/test_market_master_data.py -q
uv run alembic upgrade head
uv run alembic downgrade 20260513_0001
uv run alembic upgrade head
```
````

- [ ] **Step 4: Run full verification**

Run:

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

Expected: every command exits 0.

- [ ] **Step 5: Commit docs**

Run:

```bash
git add docs/api.md docs/implementation_plan.md docs/testing.md
git commit -m "docs: document market master data milestone"
```

## Self-Review

Spec coverage:

- Market, exchange, instrument, calendar, session, and market rule tables are covered by Task 1.
- Rule versioning by effective date is covered by Tasks 1 and 2.
- API endpoints for markets, rules, calendars, sessions, and instruments are covered by Task 3.
- A-share and Hong Kong starter reference data are covered by Task 4.
- Frontend authenticated pages are covered by Task 5.
- Documentation and full verification are covered by Task 6.

Placeholder scan:

- No placeholder tokens or cross-task shorthand steps are used.
- Every code-writing step includes concrete file paths and code blocks.

Type consistency:

- Backend model names match schema, service, and test imports.
- Frontend DTO names match API client and component imports.
