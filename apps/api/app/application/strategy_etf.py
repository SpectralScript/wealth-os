"""仅消费本人准备并授权的 ETF 完整股票披露，保留固定输入依据。"""

import json
import math
import re
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.input_configuration import InputConfigurations
from app.application.quant_gateway import QuantFixedDataQuery, QuantGateway
from app.core.time import now_china
from app.domain.strategy_kernel import Row
from app.models.fixed_data import FixedDataAccessReference

ASSET = "etf_equity_portfolio_snapshots"


def bindings(db: Session, owner: str) -> list[FixedDataAccessReference]:
    refs = db.scalars(
        select(FixedDataAccessReference)
        .filter_by(owner_subject="user:" + owner, item_code="cn_a_daily_bars")
        .where(FixedDataAccessReference.input_versions_json.is_not(None))
        .order_by(FixedDataAccessReference.registered_at.desc())
    )
    return [ref for ref in refs if ASSET in json.loads(ref.input_versions_json or "{}")]


def members(raw: str) -> dict[str, float]:
    rows = json.loads(raw)
    if not isinstance(rows, list) or not rows:
        raise ValueError("缺少完整股票成分")
    result: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("无效成分")
        code = row.get("symbol")
        value = row.get("weight_fraction")
        if (
            not isinstance(code, str)
            or not re.fullmatch(r"\d{6}\.(SH|SZ|BJ)", code)
            or code in result
            or isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not 0 < value <= 1
        ):
            raise ValueError("成分、单位或权重不符")
        result[code] = float(value)
    if abs(math.fsum(result.values()) - 1) > 1e-8:
        raise ValueError("股票权重不完整")
    return result


def lookthrough(db: Session, owner: str, reference: str, symbol: str, gateway: QuantGateway) -> Row:
    ref = next((r for r in bindings(db, owner) if r.id == reference), None)
    if not ref or not InputConfigurations._source_binding(db, ref):
        raise ValueError("固定版本不可用")
    version = json.loads(ref.input_versions_json or "{}")[ASSET]["version_id"]
    info = gateway.describe_data_version(version, workspace_key=ref.workspace_key, expanded=True)
    if (
        info.data_name != ASSET
        or info.kind != "standard"
        or set(info.source_names) != {"tushare"}
        or info.version_id != version
    ):
        raise ValueError("数据绑定不匹配")
    now = now_china()
    end = now.date() + timedelta(days=1)
    packet = gateway.query_data_version(
        QuantFixedDataQuery(
            version_id=version,
            workspace_key=ref.workspace_key,
            expanded=True,
            range_field="reporting_period",
            range_start=end - timedelta(days=365),
            range_end=end,
            symbol_field="symbol",
            symbols=(symbol,),
            columns=(
                "symbol",
                "reporting_period",
                "published_on",
                "known_at",
                "members",
                "complete_equity_sleeve",
                "disclosed_weight_sum",
            ),
            revision_view="physical_history",
        )
    )
    if packet.version_id != version or packet.source_identity != info.source_identity:
        raise ValueError("版本已变化")
    valid = []
    for row in packet.rows:
        stamp = datetime.fromisoformat(str(row["known_at"]))
        period = date.fromisoformat(str(row["reporting_period"]))
        published = date.fromisoformat(str(row["published_on"]))
        if (
            row["symbol"] != symbol
            or not stamp.tzinfo
            or period > published
            or stamp.date() < published
        ):
            raise ValueError("披露时间不匹配")
        if stamp <= now:
            valid.append((period, stamp, row))
    if not valid:
        raise ValueError("暂无已知披露")
    period, stamp, row = max(valid, key=lambda item: item[:2])
    disclosed = float(str(row["disclosed_weight_sum"]))
    if (
        row["complete_equity_sleeve"] is not True
        or not math.isfinite(disclosed)
        or abs(disclosed - 1) > 0.005
        or sum(item[:2] == (period, stamp) for item in valid) != 1
    ):
        raise ValueError("最新披露不完整或版本冲突")
    return dict(
        symbol=symbol,
        period=period,
        known=stamp,
        version=version,
        query=packet.query_hash,
        weights=members(str(row["members"])),
    )
