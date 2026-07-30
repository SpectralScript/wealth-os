from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Instrument, InstrumentClassification
from app.services.instrument_classifications import get_instrument_classification_as_of

ONE = Decimal("1")
MODEL_VERSION = "instrument-industry-direct-v3"


class IndustryLookthroughError(ValueError):
    """证券行业暴露缺少可复现的正式证据。"""


@dataclass(frozen=True)
class IndustryExposureResolution:
    scheme: str
    exposures: dict[str, Decimal]
    classification_record_ids: tuple[str, ...]
    direct_classification: InstrumentClassification | None
    primary_industry: str | None
    lookthrough: dict[str, object]


def resolve_industry_exposure_as_of(
    db: Session,
    *,
    instrument: Instrument,
    scheme: str,
    level: int,
    as_of: date,
) -> IndustryExposureResolution | None:
    """解析正式证券主数据中的直接行业分类。

    ETF 持仓与指数代理必须由调用方经固定 Snapshot 的目标消费者显式提供；此处不再
    读取旧 ETF 快照、通用记录或任何热表作为隐式穿透来源。
    """

    normalized_scheme = scheme.strip().upper()
    direct = get_instrument_classification_as_of(
        db,
        instrument_id=instrument.id,
        scheme=normalized_scheme,
        level=level,
        as_of=as_of,
    )
    if direct is None:
        return None
    return IndustryExposureResolution(
        scheme=normalized_scheme,
        exposures={direct.name: ONE},
        classification_record_ids=(direct.id,),
        direct_classification=direct,
        primary_industry=direct.name,
        lookthrough={
            "model_version": MODEL_VERSION,
            "method": "direct_classification",
            "classification_record_id": direct.id,
            "classification_record_ids": [direct.id],
        },
    )
