from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.db.session import get_db
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    require_standard_data_admission,
)
from app.models import BrokerStatementImport, User
from app.schemas.broker_statement import (
    BrokerStatementImportCreate,
    BrokerStatementImportDecision,
    BrokerStatementImportDetailRead,
    BrokerStatementImportRead,
    BrokerStatementTemplateRead,
    FutuOpenDCashDividendImportCreate,
    FutuOpenDCashFlowPreviewCreate,
    FutuOpenDCashFlowPreviewRead,
    IbkrFlexCorporateActionImportCreate,
)
from app.services.broker_statement_imports import (
    SOURCE_FORMAT,
    BrokerStatementImportError,
    apply_broker_statement_import,
    create_broker_statement_import,
    create_futu_opend_cash_dividend_import,
    create_ibkr_flex_corporate_action_import,
    get_broker_statement_import,
    list_broker_statement_imports,
    preview_futu_opend_cash_flow,
    reject_broker_statement_import,
    statement_template,
)

router = APIRouter(
    prefix="/broker-statement-imports",
    tags=["broker-statement-imports"],
)

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.get(
    "/template",
    response_model=BrokerStatementTemplateRead,
    summary="获取历史券商账单标准模板",
)
def get_broker_statement_template(
    current_user: CurrentUser,
) -> BrokerStatementTemplateRead:
    del current_user
    return BrokerStatementTemplateRead(
        source_format=SOURCE_FORMAT,
        file_name="wealthquant-broker-history-template.csv",
        csv_content=statement_template(),
        instructions=[
            "历史迁移批次每个 record_date 必须且只能有一条 balance，并包含当日完整持仓。",
            "仅导入公司行动实际结算时可只提供 corporate_action 行，不创建或覆盖日终快照。",
            "第二个快照日起，现金和持仓必须与前一快照加成交、资金流和公司行动守恒。",
            "成交时间必须包含时区；证券按历史有效 ticker 解析。",
            "资金流只支持 deposit 与 withdrawal；股息、预扣税、现金替代和拆并股"
            "使用 corporate_action。",
            "每条公司行动实际结算必须提供券商唯一 external_id；多候选时填写 entitlement_id。",
            "应用只补建历史快照和证据，不改写当前账户余额或持仓。",
        ],
    )


@router.post(
    "",
    response_model=BrokerStatementImportDetailRead,
    status_code=status.HTTP_201_CREATED,
    summary="解析并校验历史券商账单",
    description=(
        "解析统一 CSV，校验证券身份、币种、逐日现金和持仓守恒并持久化待审证据；此步骤不会改写账本。"
    ),
)
def post_broker_statement_import(
    payload: BrokerStatementImportCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportDetailRead:
    _require_statement_import_operator(current_user)
    try:
        statement_import = create_broker_statement_import(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    statement_import = get_broker_statement_import(
        db,
        user_id=current_user.id,
        statement_import_id=statement_import.id,
        include_entries=True,
    )
    return BrokerStatementImportDetailRead.model_validate(statement_import)


@router.post(
    "/ibkr-flex-corporate-actions",
    response_model=BrokerStatementImportDetailRead,
    status_code=status.HTTP_201_CREATED,
    summary="解析 IBKR Flex 公司行动",
    description=(
        "受限解析官方 Flex XML/CSV 的 Corporate Actions 与 Cash Transactions，"
        "按 ActionID 转换为待审公司行动实际结算；原始文件不会持久化。"
    ),
)
def post_ibkr_flex_corporate_action_import(
    payload: IbkrFlexCorporateActionImportCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportDetailRead:
    _require_statement_import_operator(current_user)
    try:
        statement_import = create_ibkr_flex_corporate_action_import(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    statement_import = get_broker_statement_import(
        db,
        user_id=current_user.id,
        statement_import_id=statement_import.id,
        include_entries=True,
    )
    return BrokerStatementImportDetailRead.model_validate(statement_import)


@router.post(
    "/futu-opend-cash-flow/preview",
    response_model=FutuOpenDCashFlowPreviewRead,
    summary="预览富途 OpenD 资金流水",
    description=(
        "受限解析 get_acc_cash_flow 官方字段并返回可选择的 cashflow_id；"
        "不会持久化原始 CSV，也不会根据类型或备注猜测证券和税务语义。"
    ),
)
def post_futu_opend_cash_flow_preview(
    payload: FutuOpenDCashFlowPreviewCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> FutuOpenDCashFlowPreviewRead:
    _require_statement_import_operator(current_user)
    try:
        require_standard_data_admission("broker_statement_facts", db=db)
        return preview_futu_opend_cash_flow(content=payload.content)
    except (BrokerStatementImportError, DataSourceNotAdmittedError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/futu-opend-cash-dividends",
    response_model=BrokerStatementImportDetailRead,
    status_code=status.HTTP_201_CREATED,
    summary="解析富途 OpenD 现金股息",
    description=(
        "把用户显式选择的税前股息和预扣税 cashflow_id 绑定到唯一待结算权益；"
        "不解析 cashflow_type 或 remark 猜测含义，原始 CSV 不持久化。"
    ),
)
def post_futu_opend_cash_dividend_import(
    payload: FutuOpenDCashDividendImportCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportDetailRead:
    _require_statement_import_operator(current_user)
    try:
        statement_import = create_futu_opend_cash_dividend_import(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    statement_import = get_broker_statement_import(
        db,
        user_id=current_user.id,
        statement_import_id=statement_import.id,
        include_entries=True,
    )
    return BrokerStatementImportDetailRead.model_validate(statement_import)


@router.get(
    "",
    response_model=list[BrokerStatementImportRead],
    summary="列出历史券商账单导入批次",
)
def get_broker_statement_imports(
    current_user: CurrentUser,
    db: DbSession,
    portfolio_id: str | None = None,
) -> list[BrokerStatementImport]:
    return list_broker_statement_imports(
        db,
        user_id=current_user.id,
        portfolio_id=portfolio_id,
    )


@router.get(
    "/{statement_import_id}",
    response_model=BrokerStatementImportDetailRead,
    summary="查看历史券商账单导入证据",
)
def get_broker_statement_import_detail(
    statement_import_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportDetailRead:
    try:
        statement_import = get_broker_statement_import(
            db,
            user_id=current_user.id,
            statement_import_id=statement_import_id,
            include_entries=True,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return BrokerStatementImportDetailRead.model_validate(statement_import)


@router.post(
    "/{statement_import_id}/apply",
    response_model=BrokerStatementImportRead,
    summary="应用经审查的历史券商账单",
    description=(
        "使用乐观审查版本和人工理由原子生成历史成交/资金证据与不可变日终快照；"
        "不会改写当前账户余额或持仓。"
    ),
)
def post_broker_statement_import_apply(
    statement_import_id: str,
    payload: BrokerStatementImportDecision,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportRead:
    _require_statement_import_operator(current_user)
    try:
        statement_import = apply_broker_statement_import(
            db,
            user_id=current_user.id,
            statement_import_id=statement_import_id,
            expected_review_version=payload.expected_review_version,
            reason=payload.reason,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(statement_import)
    return BrokerStatementImportRead.model_validate(statement_import)


@router.post(
    "/{statement_import_id}/reject",
    response_model=BrokerStatementImportRead,
    summary="驳回历史券商账单导入",
)
def post_broker_statement_import_reject(
    statement_import_id: str,
    payload: BrokerStatementImportDecision,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerStatementImportRead:
    _require_statement_import_operator(current_user)
    try:
        statement_import = reject_broker_statement_import(
            db,
            user_id=current_user.id,
            statement_import_id=statement_import_id,
            expected_review_version=payload.expected_review_version,
            reason=payload.reason,
        )
    except BrokerStatementImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(statement_import)
    return BrokerStatementImportRead.model_validate(statement_import)


def _require_statement_import_operator(user: User) -> None:
    if {role.code for role in user.roles}.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前角色没有导入或处置历史券商账单的权限。",
        )
