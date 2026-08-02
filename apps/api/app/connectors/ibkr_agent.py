from __future__ import annotations

import secrets
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, status

from app.api.error_handlers import register_api_error_handlers
from app.connectors.ibkr_client_portal import (
    IbkrClientPortalFxProvider,
    IbkrClientPortalSnapshotProvider,
    IbkrConnectorError,
    IbkrConnectorSettings,
)
from app.schemas.broker import BrokerAccountSnapshotCreate
from app.schemas.broker_fx import (
    BrokerFxConfirmationCreate,
    BrokerFxConversionCreate,
    BrokerFxStatusRead,
    BrokerFxSubmissionRead,
)

app = FastAPI(
    title="WealthQuant IBKR Connector",
    version="1.0.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
register_api_error_handlers(app)


@lru_cache
def get_connector_settings() -> IbkrConnectorSettings:
    return IbkrConnectorSettings.from_env()


@lru_cache
def get_snapshot_provider() -> IbkrClientPortalSnapshotProvider:
    settings = get_connector_settings()
    return IbkrClientPortalSnapshotProvider(settings=settings)


@lru_cache
def get_fx_provider() -> IbkrClientPortalFxProvider:
    settings = get_connector_settings()
    return IbkrClientPortalFxProvider(settings=settings)


def require_internal_token(
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    try:
        expected = get_connector_settings().internal_token
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="IBKR connector 尚未完成安全配置。",
        ) from exc
    supplied = ""
    if authorization and authorization.startswith("Bearer "):
        supplied = authorization.removeprefix("Bearer ")
    if not supplied or not secrets.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="IBKR connector 认证失败。",
            headers={"WWW-Authenticate": "Bearer"},
        )


@app.get("/health")
def health() -> dict[str, str]:
    try:
        get_connector_settings()
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="IBKR connector 尚未完成安全配置。",
        ) from exc
    return {"service": "wealthquant-ibkr-connector", "status": "OK"}


@app.get(
    "/v1/accounts/{external_account_id}/snapshot",
    response_model=BrokerAccountSnapshotCreate,
    dependencies=[Depends(require_internal_token)],
)
def get_account_snapshot(
    external_account_id: str,
) -> BrokerAccountSnapshotCreate:
    try:
        return get_snapshot_provider().get_snapshot(external_account_id)
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.post(
    "/v1/accounts/{external_account_id}/fx-conversions",
    response_model=BrokerFxSubmissionRead,
    dependencies=[Depends(require_internal_token)],
)
def post_fx_conversion(
    external_account_id: str,
    payload: BrokerFxConversionCreate,
) -> BrokerFxSubmissionRead:
    try:
        return get_fx_provider().submit(external_account_id, payload)
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.post(
    "/v1/accounts/{external_account_id}/fx-conversions/confirm",
    response_model=BrokerFxSubmissionRead,
    dependencies=[Depends(require_internal_token)],
)
def confirm_fx_conversion(
    external_account_id: str,
    payload: BrokerFxConfirmationCreate,
) -> BrokerFxSubmissionRead:
    try:
        return get_fx_provider().confirm(external_account_id, payload)
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@app.get(
    "/v1/accounts/{external_account_id}/fx-conversions/{client_order_id}",
    response_model=BrokerFxStatusRead,
    dependencies=[Depends(require_internal_token)],
)
def get_fx_conversion_status(
    external_account_id: str,
    client_order_id: str,
    broker_order_id: str,
    source_currency: str,
    destination_currency: str,
) -> BrokerFxStatusRead:
    try:
        return get_fx_provider().status(
            external_account_id,
            client_order_id=client_order_id,
            broker_order_id=broker_order_id,
            source_currency=source_currency,
            destination_currency=destination_currency,
        )
    except IbkrConnectorError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
