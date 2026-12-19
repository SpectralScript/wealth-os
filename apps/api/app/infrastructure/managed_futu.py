"""富途行情的来源授权、Ed25519 签名及宿主观测身份。"""

from __future__ import annotations

import base64
import hashlib
import re
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Literal
from uuid import uuid4

import httpx
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    load_pem_private_key,
)

from app.application.managed_source_catalog import FUTU_CONNECTOR
from app.application.quant_gateway import QuantSourceProbeResult
from app.application.source_control_contracts import CatalogValidationError
from app.application.source_credentials import (
    ConnectorCredentialError,
    CredentialResolutionError,
    SourceCredentialRef,
)
from app.application.standard_data_catalog import STANDARD_DATA_ITEMS_BY_CODE
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.managed_data import (
    DataReadAdmission,
    DataSourceNotAdmittedError,
    current_data_source,
    require_registered_endpoint,
    require_standard_data_admission,
)
from app.infrastructure.source_control_composition import build_source_credential_resolver
from app.infrastructure.wealth_quant.contracts.futu import (
    SNAPSHOT_PATH,
    FutuOpenAPIError,
    FutuQuoteProvider,
    FutuSnapshot,
    futu_quote_endpoint,
)

_ORIGIN = "https://webapi.futunn.com"
_APP_KEY = re.compile(r"[A-Za-z0-9_-]{1,128}")


@dataclass(frozen=True, slots=True)
class FutuCredentials:
    app_key: str = field(repr=False)
    private_key: Ed25519PrivateKey = field(repr=False)

    @classmethod
    def parse(cls, values: Mapping[str, str]) -> FutuCredentials:
        app_key = values.get("app_key", "").strip()
        pem = values.get("private_key", "").strip()
        if not _APP_KEY.fullmatch(app_key) or not pem or len(pem) > 2048:
            raise FutuOpenAPIError("auth", "富途 AppKey ID 或 Ed25519 私钥格式无效。")
        try:
            key = load_pem_private_key(pem.encode(), password=None)
        except (ValueError, TypeError, UnsupportedAlgorithm):
            raise FutuOpenAPIError("auth", "富途 Ed25519 私钥格式无效。") from None
        if not isinstance(key, Ed25519PrivateKey):
            raise FutuOpenAPIError("auth", "富途凭证须使用 Ed25519 私钥。")
        return cls(app_key, key)

    def sign(self, request: httpx.Request) -> None:
        timestamp = str(time.time_ns() // 1_000_000)
        path, _, query = request.url.raw_path.partition(b"?")
        body = hashlib.sha256(request.content).hexdigest().encode() if request.content else b""
        message = b"\n".join((timestamp.encode(), request.method.encode(), path, query, body))
        request.headers.update(
            {
                "X-Api-Key": self.app_key,
                "X-Timestamp": timestamp,
                "X-Nonce": uuid4().hex,
                "Authorization": base64.b64encode(self.private_key.sign(message)).decode(),
            }
        )


def normalize_futu_credentials(values: Mapping[str, str]) -> Mapping[str, str]:
    try:
        credentials = FutuCredentials.parse(values)
    except FutuOpenAPIError as exc:
        raise CatalogValidationError(str(exc)) from None
    key = credentials.private_key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
    return {"app_key": credentials.app_key, "private_key": key.decode("ascii")}


def _http_client(timeout: float) -> httpx.Client:
    return httpx.Client(timeout=timeout, trust_env=False)


@dataclass(frozen=True, slots=True)
class FutuSignedTransport:
    client: httpx.Client = field(repr=False)
    credentials: FutuCredentials = field(repr=False)
    authorize: Callable[[str], None] = field(repr=False)

    def __call__(
        self,
        method: Literal["GET", "POST"],
        path: str,
        *,
        params: Mapping[str, str | int] | None = None,
        body: Mapping[str, object] | None = None,
    ) -> object:
        endpoint = futu_quote_endpoint(method, path)
        if endpoint is None:
            raise FutuOpenAPIError("permission", "该富途接口未准入。")
        self.authorize(endpoint)
        request = self.client.build_request(method, f"{_ORIGIN}{path}", params=params, json=body)
        self.credentials.sign(request)
        try:
            response = self.client.send(request, follow_redirects=False)
        except httpx.RequestError:
            raise FutuOpenAPIError("upstream", "暂时无法连接富途行情。") from None

        if response.status_code == 401:
            raise FutuOpenAPIError("auth", "富途鉴权失败，请核对 AppKey、私钥和服务器时钟。")
        if response.status_code in (403, 439):
            raise FutuOpenAPIError("permission", "富途未授权访问此行情。")
        if response.status_code == 429:
            raise FutuOpenAPIError("limited", "富途请求频率达到限制，请稍后再试。")
        if not response.is_success:
            raise FutuOpenAPIError("upstream", "富途行情服务暂不可用。")
        try:
            return response.json()
        except ValueError:
            raise FutuOpenAPIError("invalid_data", "富途行情响应格式无效。") from None


@contextmanager
def admitted_futu_provider(
    item_code: str,
    *,
    bound: DataReadAdmission | None = None,
    guard_current: Callable[[], bool] | None = None,
) -> Iterator[tuple[FutuQuoteProvider, DataReadAdmission]]:
    with _admitted_transport(item_code, bound=bound, guard_current=guard_current) as (
        transport,
        admission,
    ):
        yield FutuQuoteProvider(transport), admission


def bond_snapshot() -> tuple[FutuSnapshot, bool, str, DataReadAdmission]:
    """保留同一次已签名快照的停牌字段，价格和时间仍由公共行情适配器解析。"""
    with _admitted_transport("futu_etf_auction") as (transport, admission):
        payload = transport("POST", SNAPSHOT_PATH, body={"code_list": ["SH.511010"]})
        rows = FutuQuoteProvider(lambda *args, **kwargs: payload).snapshots(["SH.511010"])
        if not isinstance(payload, dict) or len(rows) != 1:
            raise FutuOpenAPIError("invalid_data", "国债 ETF 快照缺失。")
        items = payload["data"]["snapshot_list"]
        if len(items) != 1 or items[0].get("code") != "SH.511010":
            raise FutuOpenAPIError("invalid_data", "国债 ETF 快照范围异常。")
        stopped, status = items[0].get("suspension"), items[0].get("sec_status")
        if not isinstance(stopped, bool) or not isinstance(status, str) or not status:
            raise FutuOpenAPIError("invalid_data", "国债 ETF 交易状态缺失。")
        return rows[0], stopped, status, admission


@contextmanager
def _admitted_transport(
    item_code: str,
    *,
    bound: DataReadAdmission | None = None,
    guard_current: Callable[[], bool] | None = None,
) -> Iterator[tuple[FutuSignedTransport, DataReadAdmission]]:
    settings = get_settings()
    with SessionLocal() as session:
        admission = require_standard_data_admission(item_code, db=session)
        if bound is not None and (admission.source_id, admission.source_revision) != (
            bound.source_id,
            bound.source_revision,
        ):
            raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")
        record = current_data_source(session, FUTU_CONNECTOR)
        if record is None or (record.id, record.lock_version) != (
            admission.source_id,
            admission.source_revision,
        ):
            raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")
        timeout_value = record.config.get("timeout_seconds", 5)
        timeout = min(float(timeout_value), 15) if isinstance(timeout_value, (int, float)) else 5
        try:
            secret = build_source_credential_resolver(settings).resolve(
                SourceCredentialRef(record.credential_ref)
            )
            credentials = FutuCredentials.parse(
                {name: secret.require(name) for name in ("app_key", "private_key")}
            )
        except (ValueError, ConnectorCredentialError, CredentialResolutionError):
            raise FutuOpenAPIError("auth", "富途来源凭证不可用，请重新配置。") from None
    endpoints = {source.api_name for source in STANDARD_DATA_ITEMS_BY_CODE[item_code].sources}

    def verify_admission() -> None:
        with SessionLocal() as session:
            if require_standard_data_admission(item_code, db=session) != admission:
                raise DataSourceNotAdmittedError("富途来源配置已变更，请重新读取。")

    def authorize(endpoint: str) -> None:
        require_registered_endpoint(FUTU_CONNECTOR, endpoint)
        if endpoint not in endpoints:
            raise DataSourceNotAdmittedError("富途接口与读取契约不匹配。")
        verify_admission()
        if endpoint in {"cur_kline", "order_book", "rt_ticker"} and (
            guard_current is None or not guard_current()
        ):
            raise FutuOpenAPIError("permission", "该实时行情仅在正常交易时段按需读取。")

    with _http_client(timeout) as client:
        yield FutuSignedTransport(client, credentials, authorize), admission
        verify_admission()


def probe_futu_source(values: Mapping[str, str]) -> QuantSourceProbeResult:
    start = time.monotonic()
    kind = None
    try:
        credentials = FutuCredentials.parse(values)
        with _http_client(8) as client:

            def authorize(endpoint: str) -> None:
                require_registered_endpoint(FUTU_CONNECTOR, endpoint)
                if endpoint != "snapshot":
                    raise FutuOpenAPIError("permission", "连通性测试仅可访问行情快照。")

            provider = FutuQuoteProvider(FutuSignedTransport(client, credentials, authorize))
            rows = provider.snapshots(("HK.00700",))
            if not rows or rows[0].last is None:
                raise FutuOpenAPIError("permission", "富途港股样例无可用报价。")
    except FutuOpenAPIError as exc:
        kind = exc.kind
    code, category = {
        "auth": ("invalid_credentials", "authentication"),
        "permission": ("permission_denied", "authorization"),
        "limited": ("rate_limited", "rate_limited"),
    }.get(kind or "", ("source_unavailable", "upstream"))
    return QuantSourceProbeResult(
        "data.source.futu_openapi.snapshot",
        "quote",
        "healthy" if kind is None else "unhealthy",
        round((time.monotonic() - start) * 1000),
        error_category=category if kind is not None else None,
        error_code=code if kind is not None else None,
    )
