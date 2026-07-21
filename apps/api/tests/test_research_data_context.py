from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.application.research_data_context import build_research_data_context
from app.db.base import Base
from app.models import DataItemRecord, DataQualityIssue


def build_session() -> sessionmaker[Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def data_item_record(
    *,
    data_item_code: str,
    provider_code: str,
    key: dict[str, object],
    key_hash: str,
    values: dict[str, object],
    source_hash: str,
    known_at: datetime,
) -> DataItemRecord:
    return DataItemRecord(
        data_item_code=data_item_code,
        provider_code=provider_code,
        record_key=key,
        key_hash=key_hash,
        values=values,
        lineage={"provider": provider_code},
        source_hash=source_hash,
        observed_at=known_at,
        effective_at=known_at,
        known_at=known_at,
        ingested_at=known_at + timedelta(minutes=1),
    )


def test_research_data_context_returns_point_in_time_latest_evidence() -> None:
    session_local = build_session()
    cutoff = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

    with session_local() as db:
        db.add_all(
            [
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="tushare",
                    key={"indicator_code": "cn_cpi", "period": "2026-04"},
                    key_hash="macro-cpi-2026-04",
                    values={"nt_val": 102.1},
                    source_hash="sha256:macro-old",
                    known_at=cutoff - timedelta(days=10),
                ),
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="tushare",
                    key={"indicator_code": "cn_cpi", "period": "2026-04"},
                    key_hash="macro-cpi-2026-04",
                    values={"nt_val": 102.3},
                    source_hash="sha256:macro-revision",
                    known_at=cutoff - timedelta(days=2),
                ),
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="tushare",
                    key={"indicator_code": "cn_cpi", "period": "2026-05"},
                    key_hash="macro-cpi-2026-05",
                    values={"nt_val": 102.4},
                    source_hash="sha256:macro-current-old",
                    known_at=cutoff - timedelta(days=7),
                ),
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="tushare",
                    key={"indicator_code": "cn_cpi", "period": "2026-05"},
                    key_hash="macro-cpi-2026-05",
                    values={"nt_val": 102.5},
                    source_hash="sha256:macro-current-revision",
                    known_at=cutoff - timedelta(days=6),
                ),
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="akshare",
                    key={"indicator_code": "macro_china_pmi", "period": "2026-05"},
                    key_hash="macro-pmi-2026-05",
                    values={"今值": 50.4},
                    source_hash="sha256:macro-pmi",
                    known_at=cutoff - timedelta(days=5),
                ),
                data_item_record(
                    data_item_code="cn_macro_indicators",
                    provider_code="tushare",
                    key={"indicator_code": "cn_cpi", "period": "2026-06"},
                    key_hash="macro-cpi-2026-06",
                    values={"nt_val": 102.8},
                    source_hash="sha256:macro-future",
                    known_at=cutoff + timedelta(days=1),
                ),
                data_item_record(
                    data_item_code="cn_a_money_flow",
                    provider_code="tushare",
                    key={
                        "flow_scope": "stock",
                        "instrument_code": "600000.SH",
                        "trade_date": "2026-06-13",
                    },
                    key_hash="flow-600000-2026-06-13",
                    values={"net_mf_amount": 1200.5},
                    source_hash="sha256:flow-target",
                    known_at=cutoff - timedelta(days=1),
                ),
                data_item_record(
                    data_item_code="cn_a_money_flow",
                    provider_code="tushare",
                    key={
                        "flow_scope": "stock",
                        "instrument_code": "000001.SZ",
                        "trade_date": "2026-06-13",
                    },
                    key_hash="flow-000001-2026-06-13",
                    values={"net_mf_amount": 900.0},
                    source_hash="sha256:flow-other",
                    known_at=cutoff - timedelta(days=1),
                ),
                DataQualityIssue(
                    dataset="cn_a_money_flow",
                    provider_code="tushare",
                    market="CN",
                    symbol="600000.SH",
                    issue_type="freshness",
                    severity="WARN",
                    description="资金流数据需要更新。",
                    evidence={},
                    status="OPEN",
                ),
            ]
        )
        db.commit()

        context = build_research_data_context(
            db,
            symbol=" 600000.SH ",
            as_of=cutoff,
        )

    assert context.symbol == "600000.SH"
    assert [(item.provider_code, item.subject, item.period) for item in context.macro_records] == [
        ("akshare", "macro_china_pmi", "2026-05"),
        ("tushare", "cn_cpi", "2026-05"),
    ]
    cpi = context.macro_records[1]
    assert cpi.values == {"nt_val": 102.5}
    assert cpi.value_field_count == 1
    assert cpi.values_truncated is False
    assert cpi.revision_count == 2
    assert len(context.money_flow_records) == 1
    assert context.money_flow_records[0].subject == "600000.SH"
    assert context.money_flow_records[0].values == {"net_mf_amount": 1200.5}
    assert context.open_quality_issue_count == 1
    assert context.findings == [
        "宏观与资金流数据存在 1 个开放质量问题，研究判断前应先核对 DataHub。"
    ]


def test_research_data_context_reports_missing_evidence_without_inventing_values() -> None:
    session_local = build_session()

    with session_local() as db:
        context = build_research_data_context(
            db,
            symbol="600000.SH",
            as_of=datetime(2026, 6, 15, 12, 0, tzinfo=UTC),
        )

    assert context.macro_records == []
    assert context.money_flow_records == []
    assert context.findings == [
        "截至查询时点暂无可用宏观指标证据。",
        "截至查询时点暂无 600000.SH 的资金流证据。",
    ]


def test_research_data_context_bounds_provider_values() -> None:
    session_local = build_session()
    cutoff = datetime(2026, 6, 15, 12, 0, tzinfo=UTC)

    with session_local() as db:
        db.add(
            data_item_record(
                data_item_code="cn_macro_indicators",
                provider_code="tushare",
                key={"indicator_code": "cn_cpi", "period": "2026-05"},
                key_hash="macro-cpi-2026-05",
                values={
                    **{f"field_{index}": index for index in range(25)},
                    "nested": {"unexpected": True},
                },
                source_hash="sha256:macro-large",
                known_at=cutoff - timedelta(days=1),
            )
        )
        db.commit()

        context = build_research_data_context(db, as_of=cutoff)

    evidence = context.macro_records[0]
    assert evidence.value_field_count == 26
    assert len(evidence.values) == 20
    assert evidence.values_truncated is True
