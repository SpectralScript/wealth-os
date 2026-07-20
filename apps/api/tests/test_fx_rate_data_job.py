import asyncio
import hashlib
from datetime import date
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.datahub.jobs.fx_rates import (
    FxRateDataJobRequest,
    run_fred_fx_data_job,
)
from app.datahub.providers.common import NormalizedFxRate
from app.db.base import Base
from app.models import (
    DataJob,
    DataLineageEvent,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
    FxRateRecord,
    User,
)


class StaticFxProvider:
    def __init__(self, rates: list[NormalizedFxRate]) -> None:
        self.rates = rates

    async def fetch_fx_rates(
        self,
        *,
        pairs: list[str],
        start: date,
        end: date,
    ) -> list[NormalizedFxRate]:
        _ = pairs, start, end
        return self.rates


def normalized_rate(rate_date: date, value: str) -> NormalizedFxRate:
    source_hash = hashlib.sha256(
        f"USD/CNY|{rate_date.isoformat()}|{value}".encode()
    ).hexdigest()
    return NormalizedFxRate(
        base_currency="USD",
        quote_currency="CNY",
        rate_date=rate_date,
        rate=Decimal(value),
        source_reference=f"FRED DEXCHUS {rate_date.isoformat()}",
        source_hash=source_hash,
        lineage={
            "series_ids": ["DEXCHUS"],
            "source_values": {"DEXCHUS": value},
            "transform": "direct",
        },
    )


def test_fred_fx_job_is_idempotent_and_freezes_lineage() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            email="fx-job@example.com",
            display_name="FX 任务用户",
            password_hash="test",
        )
        db.add(user)
        db.flush()
        rates = [
            normalized_rate(date(2026, 7, 1), "6.8000"),
            normalized_rate(date(2026, 7, 2), "6.8100"),
        ]
        request = FxRateDataJobRequest(
            user_id=user.id,
            job_code="fred-h10-first",
            pairs=["USD/CNY"],
            start=date(2026, 7, 1),
            end=date(2026, 7, 2),
        )

        first = asyncio.run(
            run_fred_fx_data_job(
                db,
                request=request,
                provider=StaticFxProvider(rates),
            )
        )
        second = asyncio.run(
            run_fred_fx_data_job(
                db,
                request=FxRateDataJobRequest(
                    **{
                        **request.__dict__,
                        "job_code": "fred-h10-repeat",
                    }
                ),
                provider=StaticFxProvider(rates),
            )
        )
        db.commit()

        assert first.records_inserted == 2
        assert first.records_reused == 0
        assert second.records_inserted == 0
        assert second.records_reused == 2
        assert db.scalar(select(func.count(FxRateRecord.id))) == 2
        assert db.scalar(select(func.count(DataJob.id))) == 2
        assert db.scalar(select(func.count(DataLineageEvent.id))) == 4
        selection = db.scalar(
            select(DataSourceSelection).where(
                DataSourceSelection.provider_code == "fred_h10"
            )
        )
        assert selection is not None
        assert selection.priority == 20
        assert selection.config["max_age_days"] == 10
        provider_record = db.scalar(
            select(DataProviderRecord).where(
                DataProviderRecord.code == "fred_h10"
            )
        )
        assert provider_record is not None
        assert provider_record.provider_type == "official_api"
        repeated_job = db.get(DataJob, second.job_id)
        assert repeated_job is not None
        assert repeated_job.lineage["records_reused"] == 2


def test_fred_fx_job_appends_revision_and_records_gap_quality_issue() -> None:
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        user = User(
            email="fx-revision@example.com",
            display_name="FX 修订用户",
            password_hash="test",
        )
        db.add(user)
        db.flush()
        first_date = date(2026, 7, 1)
        second_date = date(2026, 7, 18)
        initial_rates = [
            normalized_rate(first_date, "6.8000"),
            normalized_rate(second_date, "6.9000"),
        ]
        asyncio.run(
            run_fred_fx_data_job(
                db,
                request=FxRateDataJobRequest(
                    user_id=user.id,
                    job_code="fred-h10-initial",
                    pairs=["USD/CNY"],
                    start=first_date,
                    end=second_date,
                ),
                provider=StaticFxProvider(initial_rates),
            ),
        )
        revised_rates = [
            normalized_rate(first_date, "6.8200"),
            normalized_rate(second_date, "6.9000"),
        ]
        revision = asyncio.run(
            run_fred_fx_data_job(
                db,
                request=FxRateDataJobRequest(
                    user_id=user.id,
                    job_code="fred-h10-revision",
                    pairs=["USD/CNY"],
                    start=first_date,
                    end=second_date,
                ),
                provider=StaticFxProvider(revised_rates),
            ),
        )
        db.commit()

        assert revision.records_inserted == 1
        assert revision.records_reused == 1
        first_date_versions = list(
            db.scalars(
                select(FxRateRecord).where(
                    FxRateRecord.rate_date == first_date
                )
            )
        )
        assert {record.rate for record in first_date_versions} == {
            Decimal("6.8000000000"),
            Decimal("6.8200000000"),
        }
        open_issues = list(
            db.scalars(
                select(DataQualityIssue).where(
                    DataQualityIssue.status == "OPEN"
                )
            )
        )
        assert len(open_issues) == 1
        assert open_issues[0].issue_type == "FX_RATE_GAP"
        assert open_issues[0].symbol == "USD/CNY"
