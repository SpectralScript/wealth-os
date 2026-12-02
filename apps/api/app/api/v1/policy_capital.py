"""市场环境下的政策资金监测入口。"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from wealth_quant.research.studies.policy_capital.catalog import BASKETS
from wealth_quant.research.studies.policy_capital.contracts import Mode

from app.api.dependencies.data_platform import require_market_viewer
from app.api.dependencies.market_stock_scope import require_supported_market_stock
from app.api.v1.auth import get_current_user
from app.application.policy_capital import PolicyCapitalStudies
from app.core.time import now_china
from app.db.session import get_db
from app.infrastructure.managed_data import DataSourceNotAdmittedError, standard_data_admission
from app.infrastructure.wealth_quant.policy_capital import public_catalog
from app.infrastructure.wealth_quant.policy_capital_live import (
    read_policy_etf,
    read_policy_notices,
    read_policy_stock,
)
from app.models.auth import User
from app.schemas.policy_capital import (
    PolicyCapitalCatalog,
    PolicyCapitalDetail,
    PolicyCapitalEtfFeed,
    PolicyCapitalInput,
    PolicyCapitalNoticesFeed,
    PolicyCapitalPage,
    PolicyCapitalStockFeed,
)

router = APIRouter(
    prefix="/market-monitor/policy-capital",
    tags=["markets"],
    dependencies=[Depends(require_market_viewer)],
)
UserAccess = Annotated[User, Depends(get_current_user)]
Database = Annotated[Session, Depends(get_db)]
_ETF_SYMBOLS = frozenset(symbol for _, _, symbols in BASKETS for symbol in symbols)


@router.get("/notices", summary="读取证监会政策资金公开要闻")
def get_policy_notices(
    db: Database, page: Annotated[int, Query(ge=1, le=100)] = 1
) -> PolicyCapitalNoticesFeed:
    return read_policy_notices(db, page, now_china())


@router.get("/stock-holdings", summary="查看个股定期报告披露的实名政策资金持股")
def get_policy_stock(
    db: Database,
    symbol: Annotated[str, Query(pattern=r"^\d{6}\.(SH|SZ|BJ)$")],
) -> PolicyCapitalStockFeed:
    require_supported_market_stock("stock", symbol)
    return read_policy_stock(db, symbol, now_china())


@router.get("/etf-shares", summary="查看宽基 ETF 总份额与相邻交易日变动")
def get_policy_etf(
    db: Database,
    symbol: str,
    days: Annotated[int, Query(ge=14, le=365)] = 120,
) -> PolicyCapitalEtfFeed:
    if symbol not in _ETF_SYMBOLS:
        raise HTTPException(status_code=422, detail="请选择登记在宽基观察池中的 ETF。")
    return read_policy_etf(db, symbol, now_china(), days)


@router.get("/catalog", summary="查看政策资金主体、宽基监测池与公开披露样本")
def get_policy_capital_catalog(db: Database, include_example: bool = True) -> PolicyCapitalCatalog:
    public = (
        standard_data_admission("policy_capital_disclosures", db=db) if include_example else None
    )
    imports = standard_data_admission("policy_capital_evidence_import", db=db)
    return public_catalog(include_example=public is not None).model_copy(
        update={"import_enabled": imports is not None}
    )


@router.get("/snapshots", summary="查看本人的政策资金冻结截面")
def list_policy_capital_snapshots(
    user: UserAccess,
    db: Database,
    mode: Mode | None = None,
    cursor: UUID | None = None,
) -> PolicyCapitalPage:
    try:
        return PolicyCapitalStudies(db, user.id).list(mode, cursor)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.post("/snapshots", summary="计算并保存政策资金冻结截面")
def save_policy_capital_snapshot(
    payload: PolicyCapitalInput, user: UserAccess, db: Database
) -> PolicyCapitalDetail:
    if not {role.code for role in user.roles} & {"researcher", "admin"}:
        raise HTTPException(status_code=403, detail="该账号没有保存政策资金研究的权限。")
    try:
        return PolicyCapitalStudies(db, user.id).save(payload, now_china())
    except DataSourceNotAdmittedError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None


@router.get("/snapshots/{snapshot_id}", summary="读取本人冻结的政策资金输入及结果")
def get_policy_capital_snapshot(
    snapshot_id: UUID, user: UserAccess, db: Database
) -> PolicyCapitalDetail:
    data = PolicyCapitalStudies(db, user.id).get(snapshot_id)
    if data is None:
        raise HTTPException(status_code=404, detail="未找到该政策资金研究截面。")
    return data
