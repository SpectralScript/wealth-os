from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ
from app.db.base import Base
from app.models import DataProviderRecord, DataSourceSelection, FxRateRecord
from app.services.fx_rates import FxRateError, resolve_fx_rate_history


def test_fx_history_uses_latest_known_revision_and_inverse_conversion() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        provider = DataProviderRecord(
            code="official-fx",
            name="正式 FX 测试源",
            provider_type="file",
            config={},
            is_active=True,
        )
        db.add(provider)
        db.flush()
        db.add(
            DataSourceSelection(
                dataset="global_fx_rates",
                market=None,
                provider_code=provider.code,
                priority=10,
                is_enabled=True,
                purpose="primary",
                config={},
            )
        )
        first_date = date(2026, 7, 1)
        second_date = date(2026, 7, 2)
        old_known_at = datetime(2026, 7, 2, 8, tzinfo=CHINA_TZ)
        revised_known_at = datetime(2026, 7, 3, 8, tzinfo=CHINA_TZ)
        db.add_all(
            [
                FxRateRecord(
                    provider=provider,
                    base_currency="CNY",
                    quote_currency="USD",
                    rate_date=first_date,
                    rate=Decimal("0.1400000000"),
                    source_reference="旧版本",
                    source_hash="a" * 64,
                    known_at=old_known_at,
                    ingested_at=old_known_at,
                    created_at=old_known_at,
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="CNY",
                    quote_currency="USD",
                    rate_date=first_date,
                    rate=Decimal("0.1380000000"),
                    source_reference="修订版本",
                    source_hash="b" * 64,
                    known_at=revised_known_at,
                    ingested_at=revised_known_at,
                    created_at=revised_known_at,
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="CNY",
                    quote_currency="USD",
                    rate_date=second_date,
                    rate=Decimal("0.1370000000"),
                    source_reference="第二日",
                    source_hash="c" * 64,
                    known_at=revised_known_at,
                    ingested_at=revised_known_at,
                    created_at=revised_known_at,
                ),
            ]
        )
        db.commit()

        selection = resolve_fx_rate_history(
            db,
            currency="USD",
            base_currency="CNY",
            target_dates=[first_date, second_date],
            known_at=datetime(2026, 7, 4, 23, tzinfo=CHINA_TZ),
        )

        assert selection is not None
        assert selection.conversion_method == "inverse"
        assert selection.provider_code == "official-fx"
        assert selection.records_by_date[first_date].source_reference == "修订版本"
        assert selection.rates_by_date[first_date] == (
            Decimal("1") / Decimal("0.1380000000")
        ).quantize(Decimal("0.0000000001"))


def test_fx_history_rejects_stale_coverage() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        provider = DataProviderRecord(
            code="official-fx",
            name="正式 FX 测试源",
            provider_type="file",
            config={},
            is_active=True,
        )
        known_at = datetime(2026, 7, 1, 8, tzinfo=CHINA_TZ)
        db.add(provider)
        db.flush()
        db.add_all(
            [
                DataSourceSelection(
                    dataset="global_fx_rates",
                    market=None,
                    provider_code=provider.code,
                    priority=10,
                    is_enabled=True,
                    purpose="primary",
                    config={},
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="USD",
                    quote_currency="CNY",
                    rate_date=date(2026, 7, 1),
                    rate=Decimal("7.1000000000"),
                    source_reference="唯一汇率",
                    source_hash="d" * 64,
                    known_at=known_at,
                    ingested_at=known_at,
                    created_at=known_at,
                ),
            ]
        )
        db.commit()

        with pytest.raises(FxRateError, match="无法覆盖"):
            resolve_fx_rate_history(
                db,
                currency="USD",
                base_currency="CNY",
                target_dates=[date(2026, 7, 10)],
                known_at=datetime(2026, 7, 10, 23, tzinfo=CHINA_TZ),
            )


def test_fx_history_uses_provider_specific_max_age_policy() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        provider = DataProviderRecord(
            code="weekly-official-fx",
            name="每周发布的正式 FX 测试源",
            provider_type="official_api",
            config={},
            is_active=True,
        )
        known_at = datetime(2026, 7, 2, 8, tzinfo=CHINA_TZ)
        db.add(provider)
        db.flush()
        db.add_all(
            [
                DataSourceSelection(
                    dataset="global_fx_rates",
                    market=None,
                    provider_code=provider.code,
                    priority=10,
                    is_enabled=True,
                    purpose="primary",
                    config={"max_age_days": 10},
                ),
                FxRateRecord(
                    provider=provider,
                    base_currency="USD",
                    quote_currency="CNY",
                    rate_date=date(2026, 7, 1),
                    rate=Decimal("7.1000000000"),
                    source_reference="每周发布值",
                    source_hash="e" * 64,
                    known_at=known_at,
                    ingested_at=known_at,
                    created_at=known_at,
                ),
            ]
        )
        db.commit()

        selection = resolve_fx_rate_history(
            db,
            currency="USD",
            base_currency="CNY",
            target_dates=[date(2026, 7, 10)],
            known_at=datetime(2026, 7, 10, 23, tzinfo=CHINA_TZ),
        )

        assert selection is not None
        assert selection.max_age_days == 10
        assert selection.source_rate_dates_by_date[date(2026, 7, 10)] == date(
            2026, 7, 1
        )
