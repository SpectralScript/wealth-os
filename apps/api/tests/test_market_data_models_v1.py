from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db.base import Base


def build_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    return session_local()


def create_provider_record(db: Session):
    from app.models import DataProviderRecord

    provider = DataProviderRecord(
        code="tushare",
        name="TuShare",
        provider_type="primary",
        config={},
        is_active=True,
    )
    db.add(provider)
    db.flush()
    return provider


def test_adjustment_factor_records_are_unique_by_source_version() -> None:
    from app.models import AdjustmentFactorRecord

    with build_session() as db:
        provider = create_provider_record(db)
        first = AdjustmentFactorRecord(
            provider=provider,
            market="CN_A",
            symbol="600000.SH",
            trade_date=date(2026, 5, 14),
            adj_factor=Decimal("1.2345"),
            source_hash="a" * 64,
        )
        duplicate = AdjustmentFactorRecord(
            provider=provider,
            market="CN_A",
            symbol="600000.SH",
            trade_date=date(2026, 5, 14),
            adj_factor=Decimal("1.2346"),
            source_hash="a" * 64,
        )
        db.add_all([first, duplicate])

        with pytest.raises(IntegrityError):
            db.commit()


def test_finance_basic_records_persist_and_are_unique_by_period() -> None:
    from app.models import FinanceBasicRecord

    with build_session() as db:
        provider = create_provider_record(db)
        first = FinanceBasicRecord(
            provider=provider,
            market="CN_A",
            symbol="600000.SH",
            period_end=date(2026, 3, 31),
            announcement_date=date(2026, 4, 30),
            eps=Decimal("0.4200"),
            bps=Decimal("12.3400"),
            roe=Decimal("3.2100"),
            roa=Decimal("0.4200"),
            gross_profit_margin=Decimal("35.1000"),
            net_profit_margin=Decimal("18.2000"),
            debt_to_assets=Decimal("64.5000"),
        )
        duplicate = FinanceBasicRecord(
            provider=provider,
            market="CN_A",
            symbol="600000.SH",
            period_end=date(2026, 3, 31),
            announcement_date=date(2026, 5, 1),
            eps=Decimal("0.4300"),
            bps=Decimal("12.3500"),
            roe=Decimal("3.2200"),
            roa=Decimal("0.4300"),
            gross_profit_margin=Decimal("35.2000"),
            net_profit_margin=Decimal("18.3000"),
            debt_to_assets=Decimal("64.6000"),
        )
        db.add(first)
        db.commit()
        stored = db.scalar(
            select(FinanceBasicRecord).where(FinanceBasicRecord.symbol == "600000.SH")
        )
        assert stored is not None
        assert stored.eps == Decimal("0.420000")
        assert stored.gross_profit_margin == Decimal("35.100000")

        db.add(duplicate)
        with pytest.raises(IntegrityError):
            db.commit()
