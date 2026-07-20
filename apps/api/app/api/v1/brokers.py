from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.core.config import Settings, get_settings
from app.core.time import now_china
from app.db.session import get_db
from app.models import (
    BrokerAccountBinding,
    BrokerConnection,
    BrokerSafetySwitch,
    Order,
    Portfolio,
    User,
)
from app.schemas.broker import (
    BrokerAccountBindingCreate,
    BrokerAccountBindingRead,
    BrokerAccountBindingUpdate,
    BrokerAccountSnapshotCreate,
    BrokerConnectionRead,
    BrokerCredentialRead,
    BrokerCredentialRewrapRead,
    BrokerCredentialWrite,
    BrokerLiveAdmissionCreate,
    BrokerLiveAdmissionRead,
    BrokerLiveAdmissionRevoke,
    BrokerOrderEventCreate,
    BrokerOrderEventRead,
    BrokerSafetySwitchRead,
    BrokerSafetySwitchUpsert,
    BrokerShadowObservationRead,
    BrokerShadowReadinessRead,
    BrokerStatusRead,
    ReconciliationCreate,
    ReconciliationIssueRead,
    ReconciliationIssueResolve,
    ReconciliationRunRead,
)
from app.services.auth import write_audit
from app.services.broker_accounts import (
    BrokerAccountBindingError,
    get_broker_account_binding,
    ingest_broker_account_snapshot,
    list_broker_account_bindings,
    update_broker_account_binding,
    upsert_broker_account_binding,
)
from app.services.broker_admissions import (
    BrokerAdmissionError,
    approve_live_admission,
    get_shadow_readiness,
    list_live_admissions,
    list_shadow_observations,
    revoke_live_admission,
)
from app.services.broker_credentials import (
    BrokerCredentialError,
    BrokerCredentialVaultUnavailable,
    build_broker_credential_vault,
    list_broker_credentials,
    revoke_broker_credential,
    rewrap_broker_credentials,
    upsert_broker_credential,
)
from app.services.broker_events import BrokerEventError, ingest_broker_order_event
from app.services.broker_webhooks import (
    BrokerWebhookError,
    verify_broker_webhook_signature,
    verify_broker_webhook_signatures,
)
from app.services.reconciliation import (
    ReconciliationError,
    list_reconciliation_runs,
    resolve_reconciliation_issue,
    run_broker_reconciliation,
)

router = APIRouter(prefix="/brokers", tags=["brokers"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


@router.post(
    "/webhooks/{broker_type}/{environment}/users/{user_id}/orders/{broker_order_id}",
    response_model=BrokerOrderEventRead,
    summary="接收已验签券商订单回调",
    description=(
        "使用时间戳、请求路径和原始 body 的 HMAC-SHA256 签名接收券商回报；"
        "event ID 和 execution ID 继续提供业务幂等。"
    ),
)
async def post_broker_order_webhook(
    broker_type: str,
    environment: str,
    user_id: str,
    broker_order_id: str,
    request: Request,
    db: DbSession,
) -> BrokerOrderEventRead:
    settings = get_settings()
    if settings.environment == "production":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="生产环境必须使用连接级券商订单回调地址。",
        )
    if not settings.broker_event_webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="券商回调验签尚未配置。",
        )
    body = await request.body()
    try:
        verify_broker_webhook_signature(
            body=body,
            path=request.url.path,
            timestamp_header=request.headers.get("x-wealthquant-timestamp"),
            signature_header=request.headers.get("x-wealthquant-signature"),
            secret=settings.broker_event_webhook_secret.get_secret_value(),
            tolerance_seconds=settings.broker_event_webhook_tolerance_seconds,
        )
    except BrokerWebhookError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    try:
        payload = BrokerOrderEventCreate.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="券商回调 payload 不符合订单事件协议。",
        ) from exc
    order = db.scalar(
        select(Order).where(
            Order.user_id == user_id,
            Order.broker_type == broker_type,
            Order.environment == environment,
            Order.broker_order_id == broker_order_id,
        )
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到券商回调对应的订单。",
        )
    try:
        event = ingest_broker_order_event(db, order=order, payload=payload)
    except BrokerEventError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(event)
    return BrokerOrderEventRead.model_validate(event)


@router.post(
    "/webhooks/connections/{connection_id}/orders/{broker_order_id}",
    response_model=BrokerOrderEventRead,
    summary="接收连接级已验签券商订单回调",
    description=(
        "按券商连接选择独立 HMAC-SHA256 密钥；轮换期间可同时接受当前和上一把"
        " 密钥，event ID 和 execution ID 继续提供业务幂等。"
    ),
)
async def post_connection_broker_order_webhook(
    connection_id: str,
    broker_order_id: str,
    request: Request,
    db: DbSession,
) -> BrokerOrderEventRead:
    connection = db.scalar(
        select(BrokerConnection).where(
            BrokerConnection.id == connection_id,
            BrokerConnection.status == "connected",
        )
    )
    if connection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到启用中的券商连接。",
        )
    settings = get_settings()
    secrets = _connection_webhook_secrets(
        connection_id=connection.id,
        settings=settings,
    )
    if not secrets:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="该券商连接的回调验签尚未配置。",
        )
    body = await request.body()
    try:
        verify_broker_webhook_signatures(
            body=body,
            path=request.url.path,
            timestamp_header=request.headers.get("x-wealthquant-timestamp"),
            signature_header=request.headers.get("x-wealthquant-signature"),
            secrets=secrets,
            tolerance_seconds=settings.broker_event_webhook_tolerance_seconds,
        )
        payload = BrokerOrderEventCreate.model_validate_json(body)
    except BrokerWebhookError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="券商回调 payload 不符合订单事件协议。",
        ) from exc
    order = db.scalar(
        select(Order).where(
            Order.user_id == connection.user_id,
            Order.broker_type == connection.broker_type,
            Order.environment == connection.environment,
            Order.broker_order_id == broker_order_id,
        )
    )
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到券商回调对应的订单。",
        )
    try:
        event = ingest_broker_order_event(db, order=order, payload=payload)
    except BrokerEventError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(event)
    return BrokerOrderEventRead.model_validate(event)


@router.post(
    "/webhooks/connections/{connection_id}/accounts/{external_account_id}/snapshot",
    response_model=ReconciliationRunRead,
    summary="接收已验签券商账户快照",
    description=(
        "接收连接级现金、持仓和活动订单快照并立即对账；路径、时间戳和原始 body"
        " 共同参与 HMAC-SHA256 验签。"
    ),
)
async def post_broker_account_snapshot_webhook(
    connection_id: str,
    external_account_id: str,
    request: Request,
    db: DbSession,
) -> ReconciliationRunRead:
    connection = db.scalar(
        select(BrokerConnection).where(
            BrokerConnection.id == connection_id,
            BrokerConnection.status == "connected",
        )
    )
    if connection is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到启用中的券商连接。",
        )
    settings = get_settings()
    secrets = _connection_webhook_secrets(
        connection_id=connection.id,
        settings=settings,
    )
    if not secrets:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="该券商连接的回调验签尚未配置。",
        )
    body = await request.body()
    try:
        verify_broker_webhook_signatures(
            body=body,
            path=request.url.path,
            timestamp_header=request.headers.get("x-wealthquant-timestamp"),
            signature_header=request.headers.get("x-wealthquant-signature"),
            secrets=secrets,
            tolerance_seconds=settings.broker_event_webhook_tolerance_seconds,
        )
        snapshot = BrokerAccountSnapshotCreate.model_validate_json(body)
    except BrokerWebhookError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="券商账户快照 payload 不符合协议。",
        ) from exc
    binding = db.scalar(
        select(BrokerAccountBinding).where(
            BrokerAccountBinding.connection_id == connection_id,
            BrokerAccountBinding.external_account_id == external_account_id,
            BrokerAccountBinding.status == "active",
        )
    )
    if binding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到启用中的券商账户绑定。",
        )
    try:
        run = ingest_broker_account_snapshot(
            db,
            binding=binding,
            snapshot=snapshot,
        )
    except BrokerAccountBindingError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    return ReconciliationRunRead.model_validate(run)


def _connection_webhook_secrets(
    *,
    connection_id: str,
    settings: Settings,
) -> list[str]:
    configured_secrets = settings.broker_connection_webhook_secrets.get(connection_id, [])
    if configured_secrets:
        return [secret.get_secret_value() for secret in configured_secrets]
    if settings.environment != "production" and settings.broker_event_webhook_secret:
        return [settings.broker_event_webhook_secret.get_secret_value()]
    return []


@router.get(
    "/status",
    response_model=BrokerStatusRead,
    summary="查看券商状态",
    description="返回当前用户的券商连接、安全开关摘要和实盘写入开关状态。",
)
def get_broker_status(current_user: CurrentUser, db: DbSession) -> BrokerStatusRead:
    switches = _list_visible_safety_switches(db, user_id=current_user.id)
    connections = list(
        db.scalars(
            select(BrokerConnection)
            .where(BrokerConnection.user_id == current_user.id)
            .order_by(BrokerConnection.created_at.desc())
        )
    )
    bindings = list_broker_account_bindings(db, user_id=current_user.id)
    return BrokerStatusRead(
        live_trading_enabled=get_settings().broker_live_trading_enabled,
        emergency_stop_active=any(
            switch.switch_code == "emergency_stop" and switch.is_active for switch in switches
        ),
        connections=[BrokerConnectionRead.model_validate(connection) for connection in connections],
        safety_switches=[BrokerSafetySwitchRead.model_validate(switch) for switch in switches],
        account_bindings=[BrokerAccountBindingRead.model_validate(binding) for binding in bindings],
    )


@router.get(
    "/connections/{connection_id}/credentials",
    response_model=list[BrokerCredentialRead],
    summary="列出券商凭证元数据",
    description="仅返回掩码、版本和轮换状态；密文与明文永不通过 API 返回。",
)
def get_broker_credentials(
    connection_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerCredentialRead]:
    try:
        credentials = list_broker_credentials(
            db,
            user_id=current_user.id,
            connection_id=connection_id,
        )
    except BrokerCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return [BrokerCredentialRead.model_validate(credential) for credential in credentials]


@router.post(
    "/connections/{connection_id}/credentials",
    response_model=BrokerCredentialRead,
    summary="新增或轮换券商凭证",
    description=("服务端使用每凭证独立数据密钥和 AES-256-GCM 信封加密；同名写入视为凭证值轮换。"),
)
def post_broker_credential(
    connection_id: str,
    payload: BrokerCredentialWrite,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerCredentialRead:
    _require_broker_operator(current_user)
    try:
        vault = build_broker_credential_vault(get_settings())
        credential = upsert_broker_credential(
            db,
            user_id=current_user.id,
            connection_id=connection_id,
            key_name=payload.key_name,
            secret_value=payload.secret_value.get_secret_value(),
            vault=vault,
        )
    except BrokerCredentialVaultUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except BrokerCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(credential)
    return BrokerCredentialRead.model_validate(credential)


@router.post(
    "/connections/{connection_id}/credentials/rewrap",
    response_model=BrokerCredentialRewrapRead,
    summary="重包裹券商凭证数据密钥",
    description=(
        "使用当前主密钥重新包裹连接下的凭证数据密钥，不解密或轮换凭证值；完成后可安全移除旧主密钥。"
    ),
)
def post_broker_credential_rewrap(
    connection_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerCredentialRewrapRead:
    _require_broker_operator(current_user)
    try:
        vault = build_broker_credential_vault(get_settings())
        result = rewrap_broker_credentials(
            db,
            user_id=current_user.id,
            connection_id=connection_id,
            vault=vault,
        )
    except BrokerCredentialVaultUnavailable as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except BrokerCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    return BrokerCredentialRewrapRead(
        rewrapped_count=result.rewrapped_count,
        key_version=result.key_version,
    )


@router.delete(
    "/connections/{connection_id}/credentials/{credential_id}",
    response_model=BrokerCredentialRead,
    summary="吊销券商凭证",
    description="吊销凭证并清除本地密文；保留不含秘密的版本元数据用于审计。",
)
def delete_broker_credential(
    connection_id: str,
    credential_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerCredentialRead:
    _require_broker_operator(current_user)
    try:
        credential = revoke_broker_credential(
            db,
            user_id=current_user.id,
            connection_id=connection_id,
            credential_id=credential_id,
        )
    except BrokerCredentialError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(credential)
    return BrokerCredentialRead.model_validate(credential)


@router.get(
    "/account-bindings",
    response_model=list[BrokerAccountBindingRead],
    summary="列出券商账户绑定",
    description="返回内部投资账户到券商连接及外部账户号的显式映射和对账调度状态。",
)
def get_broker_account_bindings(
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerAccountBindingRead]:
    return [
        BrokerAccountBindingRead.model_validate(binding)
        for binding in list_broker_account_bindings(db, user_id=current_user.id)
    ]


@router.get(
    "/account-bindings/{binding_id}/shadow-observations",
    response_model=list[BrokerShadowObservationRead],
    summary="列出券商影子运行观察",
    description="返回自动对账形成的逐次影子运行证据；同一交易日以最后一次观察参与准入。",
)
def get_broker_shadow_observations(
    binding_id: str,
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[BrokerShadowObservationRead]:
    try:
        observations = list_shadow_observations(
            db,
            user_id=current_user.id,
            binding_id=binding_id,
            limit=limit,
        )
    except BrokerAdmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    return [BrokerShadowObservationRead.model_validate(observation) for observation in observations]


@router.get(
    "/account-bindings/{binding_id}/shadow-readiness",
    response_model=BrokerShadowReadinessRead,
    summary="检查券商影子运行准入进度",
    description="按正式市场日历核对连续交易日、完整覆盖和对账结果，不以自然日计数。",
)
def get_broker_shadow_readiness(
    binding_id: str,
    current_user: CurrentUser,
    db: DbSession,
    market: Annotated[str, Query(pattern="^(CN|HK|US)$")],
    minimum_shadow_days: Annotated[int, Query(ge=20, le=60)] = 20,
) -> BrokerShadowReadinessRead:
    try:
        return get_shadow_readiness(
            db,
            user_id=current_user.id,
            binding_id=binding_id,
            market_code=market,
            minimum_shadow_days=minimum_shadow_days,
        )
    except BrokerAdmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "/live-admissions",
    response_model=list[BrokerLiveAdmissionRead],
    summary="列出有限实盘准入",
    description="返回账户、策略、标的、金额、时段和有效期均受限的版本化准入记录。",
)
def get_broker_live_admissions(
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerLiveAdmissionRead]:
    return [
        BrokerLiveAdmissionRead.model_validate(admission)
        for admission in list_live_admissions(db, user_id=current_user.id)
    ]


@router.post(
    "/live-admissions",
    response_model=BrokerLiveAdmissionRead,
    status_code=status.HTTP_201_CREATED,
    summary="批准有限实盘准入",
    description=(
        "仅管理员可在 production 连接完成至少 20 个正式交易日的完整影子运行后，"
        "批准 L2 人工确认提交；环境开关不能替代本准入。"
    ),
)
def post_broker_live_admission(
    payload: BrokerLiveAdmissionCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerLiveAdmissionRead:
    _require_broker_admission_admin(current_user)
    try:
        admission = approve_live_admission(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except BrokerAdmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(admission)
    return BrokerLiveAdmissionRead.model_validate(admission)


@router.post(
    "/live-admissions/{admission_id}/revoke",
    response_model=BrokerLiveAdmissionRead,
    summary="吊销有限实盘准入",
    description="管理员可立即吊销账户准入；吊销后即使全局实盘开关开启也会失败关闭。",
)
def post_broker_live_admission_revoke(
    admission_id: str,
    payload: BrokerLiveAdmissionRevoke,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerLiveAdmissionRead:
    _require_broker_admission_admin(current_user)
    try:
        admission = revoke_live_admission(
            db,
            user_id=current_user.id,
            admission_id=admission_id,
            reason=payload.reason,
        )
    except BrokerAdmissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(admission)
    return BrokerLiveAdmissionRead.model_validate(admission)


@router.patch(
    "/reconciliation-issues/{issue_id}",
    response_model=ReconciliationIssueRead,
    summary="记录券商对账差异处置",
    description=(
        "保存已修复或忽略的人工处置说明并写入审计；该动作不会解除"
        " reconciliation_block，仍需下一次完整账户快照通过。"
    ),
)
def patch_broker_reconciliation_issue(
    issue_id: str,
    payload: ReconciliationIssueResolve,
    current_user: CurrentUser,
    db: DbSession,
) -> ReconciliationIssueRead:
    _require_safety_switch_operator(current_user)
    try:
        issue = resolve_reconciliation_issue(
            db,
            user_id=current_user.id,
            issue_id=issue_id,
            payload=payload,
        )
    except ReconciliationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(issue)
    return ReconciliationIssueRead.model_validate(issue)


@router.post(
    "/account-bindings",
    response_model=BrokerAccountBindingRead,
    summary="创建或确认券商账户绑定",
    description="绑定前验证连接归属、账户归属和账户快照能力，并写入审计。",
)
def post_broker_account_binding(
    payload: BrokerAccountBindingCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerAccountBindingRead:
    _require_safety_switch_operator(current_user)
    try:
        binding = upsert_broker_account_binding(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except BrokerAccountBindingError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    db.refresh(binding)
    return BrokerAccountBindingRead.model_validate(binding)


@router.patch(
    "/account-bindings/{binding_id}",
    response_model=BrokerAccountBindingRead,
    summary="更新券商账户对账策略",
    description="允许暂停/恢复绑定，或调整对账间隔和快照最大年龄。",
)
def patch_broker_account_binding(
    binding_id: str,
    payload: BrokerAccountBindingUpdate,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerAccountBindingRead:
    _require_safety_switch_operator(current_user)
    binding = get_broker_account_binding(
        db,
        user_id=current_user.id,
        binding_id=binding_id,
    )
    if binding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到券商账户绑定。",
        )
    update_broker_account_binding(db, binding=binding, payload=payload)
    db.commit()
    db.refresh(binding)
    return BrokerAccountBindingRead.model_validate(binding)


@router.get(
    "/safety-switches",
    response_model=list[BrokerSafetySwitchRead],
    summary="列出券商安全开关",
    description="返回当前用户可见的全局、组合和 adapter 安全开关。",
)
def get_broker_safety_switches(
    current_user: CurrentUser,
    db: DbSession,
) -> list[BrokerSafetySwitch]:
    return _list_visible_safety_switches(db, user_id=current_user.id)


@router.post(
    "/safety-switches",
    response_model=BrokerSafetySwitchRead,
    summary="更新券商安全开关",
    description="创建或更新全局、组合或 adapter 级别的安全开关，并写入审计日志。",
)
def post_broker_safety_switch(
    payload: BrokerSafetySwitchUpsert,
    current_user: CurrentUser,
    db: DbSession,
) -> BrokerSafetySwitchRead:
    _require_safety_switch_operator(current_user)
    portfolio = _require_portfolio_scope(db, user_id=current_user.id, payload=payload)
    safety_switch = db.scalar(
        select(BrokerSafetySwitch).where(
            BrokerSafetySwitch.scope_type == payload.scope_type,
            BrokerSafetySwitch.scope_id == payload.scope_id,
            BrokerSafetySwitch.broker_type == payload.broker_type,
            BrokerSafetySwitch.environment == payload.environment,
            BrokerSafetySwitch.switch_code == payload.switch_code,
        )
    )
    now = now_china()
    if safety_switch is None:
        safety_switch = BrokerSafetySwitch(
            portfolio=portfolio,
            portfolio_id=portfolio.id if portfolio is not None else None,
            scope_type=payload.scope_type,
            scope_id=payload.scope_id,
            broker_type=payload.broker_type,
            environment=payload.environment,
            switch_code=payload.switch_code,
            is_active=payload.is_active,
            reason=payload.reason,
            activated_at=now if payload.is_active else None,
            deactivated_at=None if payload.is_active else now,
        )
        db.add(safety_switch)
    else:
        safety_switch.portfolio = portfolio
        safety_switch.portfolio_id = portfolio.id if portfolio is not None else None
        safety_switch.is_active = payload.is_active
        safety_switch.reason = payload.reason
        safety_switch.activated_at = now if payload.is_active else safety_switch.activated_at
        safety_switch.deactivated_at = None if payload.is_active else now

    db.flush()
    write_audit(
        db,
        action="broker.safety_switch_upsert",
        entity_type="broker_safety_switch",
        entity_id=safety_switch.id,
        user_id=current_user.id,
        message="券商安全开关已更新。",
        details={
            "scope_type": safety_switch.scope_type,
            "scope_id": safety_switch.scope_id,
            "broker_type": safety_switch.broker_type,
            "environment": safety_switch.environment,
            "switch_code": safety_switch.switch_code,
            "is_active": safety_switch.is_active,
            "reason": safety_switch.reason,
        },
    )
    db.commit()
    db.refresh(safety_switch)
    return BrokerSafetySwitchRead.model_validate(safety_switch)


@router.get(
    "/reconciliations",
    response_model=list[ReconciliationRunRead],
    summary="列出券商对账记录",
    description="返回当前用户最近的现金、持仓和活动订单对账结果及差异。",
)
def get_broker_reconciliations(
    current_user: CurrentUser,
    db: DbSession,
) -> list[ReconciliationRunRead]:
    return [
        ReconciliationRunRead.model_validate(run)
        for run in list_reconciliation_runs(db, user_id=current_user.id)
    ]


@router.post(
    "/reconciliations",
    response_model=ReconciliationRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="执行券商快照对账",
    description=(
        "比较内部现金、持仓、活动订单与券商快照；重大差异自动启用组合级"
        " reconciliation_block，下一次提交会被安全门阻断。"
    ),
)
def post_broker_reconciliation(
    payload: ReconciliationCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> ReconciliationRunRead:
    _require_safety_switch_operator(current_user)
    try:
        run = run_broker_reconciliation(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except ReconciliationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    db.commit()
    return ReconciliationRunRead.model_validate(run)


def _require_safety_switch_operator(user: User) -> None:
    role_codes = {role.code for role in user.roles}
    if role_codes.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前用户无权更新券商安全开关。",
        )


def _require_broker_operator(user: User) -> None:
    role_codes = {role.code for role in user.roles}
    if role_codes.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="当前用户无权管理券商凭证。",
        )


def _require_broker_admission_admin(user: User) -> None:
    if "admin" not in {role.code for role in user.roles}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="只有管理员可以批准或吊销有限实盘准入。",
        )


def _list_visible_safety_switches(db: Session, *, user_id: str) -> list[BrokerSafetySwitch]:
    portfolio_ids = select(Portfolio.id).where(Portfolio.user_id == user_id)
    return list(
        db.scalars(
            select(BrokerSafetySwitch)
            .where(
                or_(
                    BrokerSafetySwitch.scope_type.in_(["global", "adapter"]),
                    BrokerSafetySwitch.portfolio_id.in_(portfolio_ids),
                )
            )
            .order_by(BrokerSafetySwitch.created_at.desc())
        )
    )


def _require_portfolio_scope(
    db: Session,
    *,
    user_id: str,
    payload: BrokerSafetySwitchUpsert,
) -> Portfolio | None:
    if payload.scope_type != "portfolio":
        return None
    portfolio_id = payload.portfolio_id or payload.scope_id
    portfolio = db.scalar(
        select(Portfolio).where(Portfolio.id == portfolio_id, Portfolio.user_id == user_id)
    )
    if portfolio is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到组合。")
    if payload.scope_id != portfolio.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="组合安全开关 scope 不匹配。",
        )
    return portfolio
