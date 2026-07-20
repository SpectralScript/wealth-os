from __future__ import annotations

import json
import os
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from http.cookiejar import CookieJar
from typing import Literal, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlparse
from urllib.request import (
    HTTPCookieProcessor,
    HTTPSHandler,
    Request,
    build_opener,
)

from app.schemas.broker import (
    BrokerAccountSnapshotCreate,
    BrokerExecutionSnapshot,
    BrokerOrderSnapshot,
    BrokerPositionSnapshot,
    BrokerSnapshotCoverage,
)
from app.schemas.broker_fx import (
    BrokerFxConfirmationCreate,
    BrokerFxConversionCreate,
    BrokerFxExecutionRead,
    BrokerFxLedgerEntry,
    BrokerFxStatusRead,
    BrokerFxSubmissionRead,
)

IBKR_STATUS_MAP = {
    "inactive": "pending_submit",
    "pendingsubmit": "pending_submit",
    "pending_submit": "pending_submit",
    "presubmitted": "submitted",
    "pre_submitted": "submitted",
    "submitted": "submitted",
    "filled": "filled",
    "pendingcancel": "cancel_pending",
    "pending_cancel": "cancel_pending",
    "precancelled": "cancel_pending",
    "pre_cancelled": "cancel_pending",
    "cancelled": "canceled",
    "canceled": "canceled",
    "warnstate": "submitted",
    "warn_state": "submitted",
}
SUPPORTED_COUNTRY_MARKETS = {
    "CN": "CN",
    "HK": "HK",
    "US": "US",
}


class IbkrConnectorError(RuntimeError):
    """IBKR Client Portal 快照无法安全标准化。"""


class IbkrJsonTransport(Protocol):
    def request_json(
        self,
        *,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: dict[str, object] | None = None,
    ) -> object:
        """调用本机 Client Portal Gateway 并返回 JSON。"""


@dataclass(frozen=True)
class IbkrConnectorSettings:
    internal_token: str
    allowed_accounts: frozenset[str]
    upstream_base_url: str = "https://127.0.0.1:5000/v1/api"
    upstream_timeout_seconds: int = 15
    upstream_response_limit_bytes: int = 4 * 1024 * 1024
    verify_upstream_tls: bool = False
    include_brokerage_data: bool = False
    trade_history_days: int = 7

    @classmethod
    def from_env(cls) -> IbkrConnectorSettings:
        token = os.environ.get("IBKR_CONNECTOR_INTERNAL_TOKEN", "")
        raw_accounts = os.environ.get("IBKR_CONNECTOR_ALLOWED_ACCOUNTS", "[]")
        try:
            parsed_accounts = json.loads(raw_accounts)
        except json.JSONDecodeError as exc:
            raise IbkrConnectorError(
                "IBKR_CONNECTOR_ALLOWED_ACCOUNTS 必须是账户号 JSON 数组。"
            ) from exc
        if not isinstance(parsed_accounts, list) or not all(
            isinstance(account, str) and account.strip() for account in parsed_accounts
        ):
            raise IbkrConnectorError(
                "IBKR_CONNECTOR_ALLOWED_ACCOUNTS 必须是非空账户号组成的 JSON 数组。"
            )
        settings = cls(
            internal_token=token,
            allowed_accounts=frozenset(account.strip() for account in parsed_accounts),
            upstream_base_url=os.environ.get(
                "IBKR_CONNECTOR_UPSTREAM_BASE_URL",
                "https://127.0.0.1:5000/v1/api",
            ),
            upstream_timeout_seconds=_env_int(
                "IBKR_CONNECTOR_UPSTREAM_TIMEOUT_SECONDS",
                default=15,
            ),
            upstream_response_limit_bytes=_env_int(
                "IBKR_CONNECTOR_RESPONSE_LIMIT_BYTES",
                default=4 * 1024 * 1024,
            ),
            verify_upstream_tls=_env_bool(
                "IBKR_CONNECTOR_VERIFY_UPSTREAM_TLS",
                default=False,
            ),
            include_brokerage_data=_env_bool(
                "IBKR_CONNECTOR_INCLUDE_BROKERAGE_DATA",
                default=False,
            ),
            trade_history_days=_env_int(
                "IBKR_CONNECTOR_TRADE_HISTORY_DAYS",
                default=7,
            ),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if len(self.internal_token) < 32:
            raise IbkrConnectorError("IBKR connector 内部 token 长度必须至少为 32 位。")
        if not self.allowed_accounts:
            raise IbkrConnectorError("IBKR connector 必须配置账户白名单。")
        parsed = urlparse(self.upstream_base_url)
        if (
            parsed.scheme != "https"
            or parsed.hostname is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise IbkrConnectorError(
                "IBKR Client Portal Gateway 地址必须是无凭证、查询和片段的 HTTPS 根地址。"
            )
        if not self.verify_upstream_tls and parsed.hostname not in {
            "127.0.0.1",
            "::1",
            "host.docker.internal",
            "localhost",
        }:
            raise IbkrConnectorError(
                "只有本机或 Docker Desktop 主机上的 IBKR Gateway 可以关闭 TLS 证书校验。"
            )
        if self.upstream_timeout_seconds < 1:
            raise IbkrConnectorError("IBKR Gateway 超时必须大于 0 秒。")
        if self.upstream_response_limit_bytes < 1024:
            raise IbkrConnectorError("IBKR Gateway 响应上限不能小于 1 KiB。")
        if not 1 <= self.trade_history_days <= 7:
            raise IbkrConnectorError("IBKR 成交账单窗口必须在 1 到 7 日之间。")


class UrlLibIbkrJsonTransport:
    def __init__(self, settings: IbkrConnectorSettings) -> None:
        self._settings = settings
        context = ssl.create_default_context()
        if not settings.verify_upstream_tls:
            context.check_hostname = False
            context.verify_mode = ssl.CERT_NONE
        self._opener = build_opener(
            HTTPCookieProcessor(CookieJar()),
            HTTPSHandler(context=context),
        )

    def request_json(
        self,
        *,
        method: str,
        path: str,
        query: dict[str, str] | None = None,
        body: dict[str, object] | None = None,
    ) -> object:
        suffix = f"?{urlencode(query)}" if query else ""
        url = f"{self._settings.upstream_base_url.rstrip('/')}/{path.lstrip('/')}{suffix}"
        encoded_body = json.dumps(body).encode() if body is not None else None
        request = Request(
            url,
            data=encoded_body,
            method=method,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "WealthQuant-IBKR-Connector/1",
            },
        )
        try:
            with self._opener.open(
                request,
                timeout=self._settings.upstream_timeout_seconds,
            ) as response:
                content_type = response.headers.get_content_type()
                if content_type != "application/json":
                    raise IbkrConnectorError("IBKR Gateway 返回的内容类型不是 JSON。")
                payload = response.read(self._settings.upstream_response_limit_bytes + 1)
        except HTTPError as exc:
            raise IbkrConnectorError(f"IBKR Gateway 请求失败，HTTP 状态码 {exc.code}。") from exc
        except (TimeoutError, URLError, OSError) as exc:
            raise IbkrConnectorError("IBKR Client Portal Gateway 当前不可达。") from exc
        if len(payload) > self._settings.upstream_response_limit_bytes:
            raise IbkrConnectorError("IBKR Gateway 响应超过允许大小。")
        try:
            return json.loads(payload)
        except json.JSONDecodeError as exc:
            raise IbkrConnectorError("IBKR Gateway 返回了无效 JSON。") from exc


class IbkrClientPortalSnapshotProvider:
    def __init__(
        self,
        *,
        settings: IbkrConnectorSettings,
        transport: IbkrJsonTransport | None = None,
    ) -> None:
        settings.validate()
        self._settings = settings
        self._transport = transport or UrlLibIbkrJsonTransport(settings)

    def get_snapshot(self, external_account_id: str) -> BrokerAccountSnapshotCreate:
        account_id = external_account_id.strip()
        if account_id not in self._settings.allowed_accounts:
            raise IbkrConnectorError("该 IBKR 账户不在 connector 白名单中。")

        accounts_payload = self._transport.request_json(
            method="GET",
            path="/portfolio/accounts",
        )
        account = _find_account(accounts_payload, account_id)
        currency = _required_text(account, "currency").upper()
        ledger_payload = self._transport.request_json(
            method="GET",
            path=f"/portfolio/{quote(account_id, safe='')}/ledger",
        )
        positions_payload = self._transport.request_json(
            method="GET",
            path=f"/portfolio2/{quote(account_id, safe='')}/positions",
            query={"direction": "a", "sort": "position"},
        )
        positions_raw = _required_list(positions_payload, "IBKR 持仓响应")
        contract_details = self._load_contract_details(positions_raw)

        orders: list[BrokerOrderSnapshot] = []
        executions: list[BrokerExecutionSnapshot] = []
        execution_window_start: datetime | None = None
        session_authenticated = False
        is_paper: bool | None = None
        if self._settings.include_brokerage_data:
            auth_payload = self._transport.request_json(
                method="POST",
                path="/iserver/auth/status",
                body={},
            )
            auth = _required_mapping(auth_payload, "IBKR 认证状态")
            session_authenticated = auth.get("authenticated") is True
            if not session_authenticated:
                raise IbkrConnectorError(
                    "IBKR brokerage session 未认证，不能声明订单和成交完整覆盖。"
                )
            brokerage_accounts_payload = self._transport.request_json(
                method="GET",
                path="/iserver/accounts",
            )
            brokerage_accounts = _required_mapping(
                brokerage_accounts_payload,
                "IBKR brokerage 账户响应",
            )
            available_accounts = brokerage_accounts.get("accounts")
            if not isinstance(available_accounts, list) or account_id not in available_accounts:
                raise IbkrConnectorError("当前 IBKR brokerage session 无权访问目标账户。")
            is_paper_value = brokerage_accounts.get("isPaper")
            is_paper = is_paper_value if isinstance(is_paper_value, bool) else None
            selected_account = brokerage_accounts.get("selectedAccount")
            if selected_account != account_id and len(available_accounts) > 1:
                switch_payload = self._transport.request_json(
                    method="POST",
                    path="/iserver/account",
                    body={"acctId": account_id},
                )
                switch_result = _required_mapping(switch_payload, "IBKR 账户切换响应")
                if switch_result.get("set") is not True:
                    raise IbkrConnectorError("IBKR brokerage account 切换失败。")
            orders_payload = self._transport.request_json(
                method="GET",
                path="/iserver/account/orders",
            )
            trades_payload = self._transport.request_json(
                method="GET",
                path="/iserver/account/trades",
                query={"days": str(self._settings.trade_history_days)},
            )
            orders, order_refs = _normalize_orders(orders_payload, account_id)
            executions = _normalize_executions(
                trades_payload,
                account_id=account_id,
                currency=currency,
                order_refs=order_refs,
            )
            now = datetime.now(UTC)
            execution_window_start = datetime.combine(
                now.date() - timedelta(days=self._settings.trade_history_days - 1),
                time.min,
                tzinfo=UTC,
            )

        cash_balance, available_cash = _normalize_ledger(
            ledger_payload,
            currency=currency,
        )
        positions = _normalize_positions(
            positions_raw,
            contract_details=contract_details,
            account_currency=currency,
        )
        coverage = BrokerSnapshotCoverage(
            cash=True,
            positions=True,
            orders=self._settings.include_brokerage_data,
            executions=self._settings.include_brokerage_data,
        )
        return BrokerAccountSnapshotCreate(
            as_of=datetime.now(UTC),
            cash_balance=cash_balance,
            available_cash=available_cash,
            currency=currency,
            positions=positions,
            orders=orders,
            execution_window_start=execution_window_start,
            executions=executions,
            coverage=coverage,
            raw_payload={
                "provider": "ibkr-client-portal-v1",
                "account_id": account_id,
                "position_count": len(positions),
                "order_count": len(orders),
                "execution_count": len(executions),
                "brokerage_session_authenticated": session_authenticated,
                "is_paper": is_paper,
                "coverage": coverage.model_dump(),
            },
        )

    def _load_contract_details(
        self,
        positions: list[object],
    ) -> dict[str, dict[str, object]]:
        conids = sorted(
            {
                str(position["conid"])
                for item in positions
                if isinstance(item, dict)
                and (position := cast(dict[str, object], item)).get("conid") is not None
            }
        )
        if not conids:
            return {}
        if len(conids) > 100:
            raise IbkrConnectorError("IBKR connector 单账户持仓超过 100 个，拒绝不完整映射。")
        payload = self._transport.request_json(
            method="GET",
            path="/trsrv/secdef",
            query={"conids": ",".join(conids)},
        )
        mapping = _required_mapping(payload, "IBKR 证券定义响应")
        definitions = mapping.get("secdef")
        if not isinstance(definitions, list):
            raise IbkrConnectorError("IBKR 证券定义响应缺少 secdef。")
        result: dict[str, dict[str, object]] = {}
        for item in definitions:
            if not isinstance(item, dict) or item.get("conid") is None:
                continue
            result[str(item["conid"])] = cast(dict[str, object], item)
        if set(conids) != set(result):
            raise IbkrConnectorError("IBKR 部分持仓缺少证券定义，不能安全标准化。")
        return result


class IbkrClientPortalFxProvider:
    """通过 Client Portal Gateway 提交并核验显式货币兑换订单。"""

    def __init__(
        self,
        *,
        settings: IbkrConnectorSettings,
        transport: IbkrJsonTransport | None = None,
    ) -> None:
        settings.validate()
        self._settings = settings
        self._transport = transport or UrlLibIbkrJsonTransport(settings)

    def submit(
        self,
        external_account_id: str,
        payload: BrokerFxConversionCreate,
    ) -> BrokerFxSubmissionRead:
        account_id = self._require_account(external_account_id)
        self._require_brokerage_session(account_id)
        ledger = self._load_currency_ledger(
            account_id,
            currencies={payload.source_currency, payload.destination_currency},
        )
        source_difference = abs(
            ledger[payload.source_currency].settled_cash
            - payload.expected_source_settled_cash
        )
        destination_difference = abs(
            ledger[payload.destination_currency].settled_cash
            - payload.expected_destination_settled_cash
        )
        if source_difference > Decimal("0.01") or destination_difference > Decimal("0.01"):
            raise IbkrConnectorError(
                "IBKR settled cash 与提交前内部账本不一致，换汇订单未发送。"
            )
        pair = self._resolve_currency_pair(
            source_currency=payload.source_currency,
            destination_currency=payload.destination_currency,
        )
        raw_response = self._transport.request_json(
            method="POST",
            path=f"/iserver/account/{quote(account_id, safe='')}/orders",
            body={
                "orders": [
                    {
                        "acctId": account_id,
                        "cOID": payload.client_order_id,
                        "conid": pair["conid"],
                        "fxQty": float(payload.sell_amount),
                        "isCcyConv": True,
                        "orderType": "MKT",
                        "side": "BUY",
                        "ticker": pair["symbol"],
                        "tif": "DAY",
                        "referrer": "WealthQuantFx",
                    }
                ]
            },
        )
        return _normalize_fx_submission_response(
            raw_response,
            ledger=ledger,
        )

    def confirm(
        self,
        external_account_id: str,
        payload: BrokerFxConfirmationCreate,
    ) -> BrokerFxSubmissionRead:
        account_id = self._require_account(external_account_id)
        self._require_brokerage_session(account_id)
        raw_response = self._transport.request_json(
            method="POST",
            path=f"/iserver/reply/{quote(payload.confirmation_id, safe='')}",
            body={"confirmed": payload.confirmed},
        )
        ledger = self._load_currency_ledger(account_id, currencies=None)
        return _normalize_fx_submission_response(
            raw_response,
            ledger=ledger,
        )

    def status(
        self,
        external_account_id: str,
        *,
        client_order_id: str,
        broker_order_id: str,
        source_currency: str,
        destination_currency: str,
    ) -> BrokerFxStatusRead:
        account_id = self._require_account(external_account_id)
        self._require_brokerage_session(account_id)
        orders_payload = self._transport.request_json(
            method="GET",
            path="/iserver/account/orders",
        )
        trades_payload = self._transport.request_json(
            method="GET",
            path="/iserver/account/trades",
            query={"days": str(self._settings.trade_history_days)},
        )
        ledger = self._load_currency_ledger(
            account_id,
            currencies={source_currency, destination_currency},
        )
        order = _find_fx_order(
            orders_payload,
            account_id=account_id,
            client_order_id=client_order_id,
            broker_order_id=broker_order_id,
        )
        executions = _normalize_fx_executions(
            trades_payload,
            account_id=account_id,
            client_order_id=client_order_id,
            pair=f"{destination_currency}.{source_currency}",
        )
        status, broker_status = _normalize_fx_order_state(
            order=order,
            executions=executions,
        )
        resolved_order_id = broker_order_id
        if not resolved_order_id and order is not None:
            resolved_order_id = str(
                order.get("orderId") or order.get("order_id") or ""
            ).strip()
        if not resolved_order_id and executions:
            resolved_order_id = f"ibkr-ref:{client_order_id[:120]}"
        if not resolved_order_id:
            raise IbkrConnectorError(
                "IBKR 无法按 client order ID 恢复换汇订单号或成交。"
            )
        return BrokerFxStatusRead(
            status=status,
            broker_order_id=resolved_order_id,
            broker_status=broker_status,
            ledger=ledger,
            executions=executions,
            raw_response={
                "provider": "ibkr-client-portal-fx-v1",
                "order": order,
                "execution_count": len(executions),
            },
            occurred_at=datetime.now(UTC),
        )

    def _require_account(self, external_account_id: str) -> str:
        account_id = external_account_id.strip()
        if account_id not in self._settings.allowed_accounts:
            raise IbkrConnectorError("该 IBKR 账户不在 connector 白名单中。")
        return account_id

    def _require_brokerage_session(self, account_id: str) -> None:
        auth_payload = self._transport.request_json(
            method="POST",
            path="/iserver/auth/status",
            body={},
        )
        auth = _required_mapping(auth_payload, "IBKR 认证状态")
        if auth.get("authenticated") is not True:
            raise IbkrConnectorError("IBKR brokerage session 未认证，不能执行换汇。")
        accounts_payload = self._transport.request_json(
            method="GET",
            path="/iserver/accounts",
        )
        accounts = _required_mapping(accounts_payload, "IBKR brokerage 账户响应")
        available = accounts.get("accounts")
        if not isinstance(available, list) or account_id not in available:
            raise IbkrConnectorError("当前 IBKR brokerage session 无权访问目标账户。")
        selected_account = accounts.get("selectedAccount")
        if selected_account != account_id and len(available) > 1:
            switch_payload = self._transport.request_json(
                method="POST",
                path="/iserver/account",
                body={"acctId": account_id},
            )
            switch_result = _required_mapping(switch_payload, "IBKR 账户切换响应")
            if switch_result.get("set") is not True:
                raise IbkrConnectorError("IBKR brokerage account 切换失败。")

    def _resolve_currency_pair(
        self,
        *,
        source_currency: str,
        destination_currency: str,
    ) -> dict[str, object]:
        payload = self._transport.request_json(
            method="GET",
            path="/iserver/currency/pairs",
            query={"currency": destination_currency},
        )
        mapping = _required_mapping(payload, "IBKR 货币对响应")
        candidates = mapping.get(destination_currency)
        if not isinstance(candidates, list):
            raise IbkrConnectorError("IBKR 货币对响应缺少目标币种。")
        expected_symbol = f"{destination_currency}.{source_currency}"
        matches = [
            _required_mapping(item, "IBKR 货币对记录")
            for item in candidates
            if isinstance(item, dict)
            and item.get("symbol") == expected_symbol
            and item.get("ccyPair") == source_currency
        ]
        if len(matches) != 1:
            raise IbkrConnectorError("IBKR 未返回唯一可核验的目标货币对。")
        conid = matches[0].get("conid")
        if isinstance(conid, bool) or not isinstance(conid, (int, str)):
            raise IbkrConnectorError("IBKR 货币对缺少有效 conid。")
        return {"symbol": expected_symbol, "conid": conid}

    def _load_currency_ledger(
        self,
        account_id: str,
        *,
        currencies: set[str] | None,
    ) -> dict[str, BrokerFxLedgerEntry]:
        payload = self._transport.request_json(
            method="GET",
            path=f"/portfolio/{quote(account_id, safe='')}/ledger",
        )
        mapping = _required_mapping(payload, "IBKR 多币种 ledger 响应")
        requested = currencies or {
            key
            for key in mapping
            if isinstance(key, str) and len(key) == 3 and key != "BASE"
        }
        result: dict[str, BrokerFxLedgerEntry] = {}
        for currency in sorted(requested):
            entry = _required_mapping(
                mapping.get(currency),
                f"IBKR {currency} ledger",
            )
            timestamp = _epoch_seconds(entry.get("timestamp"))
            result[currency] = BrokerFxLedgerEntry(
                settled_cash=_decimal(entry.get("settledcash"), "settledcash"),
                cash_balance=_decimal(entry.get("cashbalance"), "cashbalance"),
                currency=currency,
                timestamp=timestamp,
            )
        return result


def _find_account(payload: object, account_id: str) -> dict[str, object]:
    accounts = _required_list(payload, "IBKR 组合账户响应")
    for item in accounts:
        if not isinstance(item, dict):
            continue
        account = cast(dict[str, object], item)
        if account.get("id") == account_id or account.get("accountId") == account_id:
            return account
    raise IbkrConnectorError("当前 IBKR Portal session 无权访问目标账户。")


def _normalize_ledger(payload: object, *, currency: str) -> tuple[Decimal, Decimal]:
    ledger = _required_mapping(payload, "IBKR 账本响应")
    record = ledger.get("BASE") or ledger.get(currency)
    if not isinstance(record, dict):
        raise IbkrConnectorError("IBKR 账本缺少账户基础币种记录。")
    cash_balance = _decimal(record.get("cashbalance"), "cashbalance")
    settled_cash = _decimal(record.get("settledcash"), "settledcash")
    return cash_balance, settled_cash


def _normalize_positions(
    payload: list[object],
    *,
    contract_details: dict[str, dict[str, object]],
    account_currency: str,
) -> list[BrokerPositionSnapshot]:
    positions: list[BrokerPositionSnapshot] = []
    for item in payload:
        position = _required_mapping(item, "IBKR 持仓记录")
        quantity = _decimal(position.get("position"), "position")
        if quantity == 0:
            continue
        if quantity < 0:
            raise IbkrConnectorError("首版 IBKR connector 不支持空头持仓。")
        conid = str(position.get("conid", ""))
        detail = contract_details.get(conid)
        if detail is None:
            raise IbkrConnectorError("IBKR 持仓缺少证券定义。")
        asset_class = str(
            detail.get("assetClass") or position.get("assetClass") or position.get("secType")
        ).upper()
        if asset_class != "STK":
            raise IbkrConnectorError("首版 IBKR connector 仅支持股票和股票型 ETF。")
        position_currency = str(detail.get("currency") or position.get("currency") or "").upper()
        if position_currency != account_currency:
            raise IbkrConnectorError("首版 IBKR connector 不支持跨币种持仓。")
        country_code = str(detail.get("countryCode") or "").upper()
        market = SUPPORTED_COUNTRY_MARKETS.get(country_code)
        if market is None:
            raise IbkrConnectorError("IBKR 持仓所属市场不在 WealthQuant 首版范围内。")
        symbol = _required_text(detail, "ticker").upper()
        positions.append(
            BrokerPositionSnapshot(
                market=market,
                symbol=symbol,
                quantity=quantity,
                available_quantity=quantity,
            )
        )
    return sorted(positions, key=lambda item: (item.market, item.symbol))


def _normalize_orders(
    payload: object,
    account_id: str,
) -> tuple[list[BrokerOrderSnapshot], dict[str, str]]:
    mapping = _required_mapping(payload, "IBKR 订单响应")
    raw_orders = mapping.get("orders")
    if not isinstance(raw_orders, list):
        raise IbkrConnectorError("IBKR 订单响应缺少 orders。")
    orders: list[BrokerOrderSnapshot] = []
    order_refs: dict[str, str] = {}
    for item in raw_orders:
        order = _required_mapping(item, "IBKR 订单记录")
        if str(order.get("acct") or order.get("account") or "") != account_id:
            continue
        broker_order_id = str(order.get("orderId") or "")
        if not broker_order_id:
            raise IbkrConnectorError("IBKR 订单缺少 orderId。")
        status = _normalize_ibkr_status(order.get("status"))
        filled = _decimal(order.get("filledQuantity", 0), "filledQuantity")
        remaining = _decimal(order.get("remainingQuantity", 0), "remainingQuantity")
        orders.append(
            BrokerOrderSnapshot(
                broker_order_id=broker_order_id,
                status=status,
                filled_quantity=filled,
                remaining_quantity=remaining,
            )
        )
        order_ref = order.get("order_ref")
        if isinstance(order_ref, str) and order_ref:
            order_refs[order_ref] = broker_order_id
    return orders, order_refs


def _normalize_executions(
    payload: object,
    *,
    account_id: str,
    currency: str,
    order_refs: dict[str, str],
) -> list[BrokerExecutionSnapshot]:
    raw_executions = _required_list(payload, "IBKR 成交响应")
    executions: list[BrokerExecutionSnapshot] = []
    for item in raw_executions:
        execution = _required_mapping(item, "IBKR 成交记录")
        if str(execution.get("account") or execution.get("accountCode") or "") != account_id:
            continue
        execution_id = _required_text(execution, "execution_id")
        order_ref = str(execution.get("order_ref") or "")
        broker_order_id = order_refs.get(order_ref)
        if broker_order_id is None:
            safe_ref = order_ref[:120] if order_ref else execution_id[:120]
            broker_order_id = f"ibkr-ref:{safe_ref}"
        traded_at = _epoch_milliseconds(execution.get("trade_time_r"))
        executions.append(
            BrokerExecutionSnapshot(
                execution_id=execution_id,
                broker_order_id=broker_order_id,
                quantity=_decimal(execution.get("size"), "size"),
                price=_decimal(execution.get("price"), "price"),
                commission=abs(_decimal(execution.get("commission", 0), "commission")),
                tax=Decimal("0"),
                currency=currency,
                traded_at=traded_at,
            )
        )
    return sorted(executions, key=lambda item: (item.traded_at, item.execution_id))


def _normalize_fx_submission_response(
    payload: object,
    *,
    ledger: dict[str, BrokerFxLedgerEntry],
) -> BrokerFxSubmissionRead:
    items = _required_list(payload, "IBKR 换汇提交响应")
    if len(items) != 1:
        raise IbkrConnectorError("IBKR 换汇提交必须返回且只返回一条订单结果。")
    item = _required_mapping(items[0], "IBKR 换汇订单结果")
    occurred_at = datetime.now(UTC)
    broker_order_id = item.get("order_id") or item.get("orderId")
    if broker_order_id is not None:
        normalized_order_id = str(broker_order_id).strip()
        if not normalized_order_id:
            raise IbkrConnectorError("IBKR 换汇响应包含空订单号。")
        return BrokerFxSubmissionRead(
            status="accepted",
            broker_order_id=normalized_order_id,
            broker_status=str(item.get("order_status") or "Submitted"),
            ledger=ledger,
            raw_response=item,
            occurred_at=occurred_at,
        )
    confirmation_id = item.get("id")
    messages = item.get("message")
    if confirmation_id is None or not isinstance(messages, list) or not messages:
        raise IbkrConnectorError("IBKR 换汇响应既无订单号也无可确认警告。")
    message_parts = [str(value).strip() for value in messages if str(value).strip()]
    if not message_parts:
        raise IbkrConnectorError("IBKR 换汇确认消息为空。")
    return BrokerFxSubmissionRead(
        status="confirmation_required",
        confirmation_id=str(confirmation_id),
        confirmation_message="；".join(message_parts),
        ledger=ledger,
        raw_response=item,
        occurred_at=occurred_at,
    )


def _find_fx_order(
    payload: object,
    *,
    account_id: str,
    client_order_id: str,
    broker_order_id: str,
) -> dict[str, object] | None:
    mapping = _required_mapping(payload, "IBKR 订单响应")
    raw_orders = mapping.get("orders")
    if not isinstance(raw_orders, list):
        raise IbkrConnectorError("IBKR 订单响应缺少 orders。")
    matches: list[dict[str, object]] = []
    for raw_order in raw_orders:
        order = _required_mapping(raw_order, "IBKR 订单记录")
        if str(order.get("acct") or order.get("account") or "") != account_id:
            continue
        order_id = str(order.get("orderId") or order.get("order_id") or "")
        order_ref = str(order.get("order_ref") or order.get("cOID") or "")
        if order_id == broker_order_id or order_ref == client_order_id:
            matches.append(order)
    if len(matches) > 1:
        raise IbkrConnectorError("IBKR 返回多条匹配同一换汇订单的活动记录。")
    return matches[0] if matches else None


def _normalize_fx_executions(
    payload: object,
    *,
    account_id: str,
    client_order_id: str,
    pair: str,
) -> list[BrokerFxExecutionRead]:
    raw_executions = _required_list(payload, "IBKR 成交响应")
    executions: list[BrokerFxExecutionRead] = []
    seen_ids: set[str] = set()
    for raw_execution in raw_executions:
        execution = _required_mapping(raw_execution, "IBKR 成交记录")
        if str(execution.get("account") or execution.get("accountCode") or "") != account_id:
            continue
        if str(execution.get("order_ref") or "") != client_order_id:
            continue
        if str(execution.get("sec_type") or "").upper() != "CASH":
            raise IbkrConnectorError("匹配换汇订单的成交不是 CASH 合约。")
        symbol = str(
            execution.get("symbol")
            or execution.get("contract_description_1")
            or ""
        ).upper()
        if symbol != pair:
            raise IbkrConnectorError("匹配换汇订单的成交货币对与原计划不一致。")
        execution_id = _required_text(execution, "execution_id")
        if execution_id in seen_ids:
            raise IbkrConnectorError("IBKR 换汇成交响应包含重复 execution_id。")
        seen_ids.add(execution_id)
        raw_side = str(execution.get("side") or "").upper()
        if raw_side in {"B", "BUY"}:
            side: Literal["BUY", "SELL"] = "BUY"
        elif raw_side in {"S", "SELL"}:
            side = "SELL"
        else:
            raise IbkrConnectorError("IBKR 换汇成交方向无效。")
        executions.append(
            BrokerFxExecutionRead(
                execution_id=execution_id,
                side=side,
                quantity=abs(_decimal(execution.get("size"), "size")),
                price=_decimal(execution.get("price"), "price"),
                commission=abs(_decimal(execution.get("commission", 0), "commission")),
                traded_at=_epoch_milliseconds(execution.get("trade_time_r")),
            )
        )
    return sorted(executions, key=lambda item: (item.traded_at, item.execution_id))


def _normalize_fx_order_state(
    *,
    order: dict[str, object] | None,
    executions: list[BrokerFxExecutionRead],
) -> tuple[
    Literal["submitted", "filled", "settled", "canceled", "rejected"],
    str,
]:
    if order is None:
        if executions:
            return "filled", "Filled"
        return "submitted", "NotPresentInActiveOrders"
    raw_status = str(order.get("status") or order.get("order_status") or "")
    normalized = raw_status.replace(" ", "").lower()
    if normalized in {"filled"}:
        return "filled", raw_status
    if normalized in {"cancelled", "canceled", "apicancelled"}:
        return "canceled", raw_status
    if normalized in {"inactive", "rejected"}:
        return "rejected", raw_status
    if normalized in {
        "pendingsubmit",
        "pending_submit",
        "presubmitted",
        "pre_submitted",
        "submitted",
        "warnstate",
        "warn_state",
        "pendingcancel",
        "pending_cancel",
    }:
        return "submitted", raw_status
    raise IbkrConnectorError(f"IBKR 返回未支持的换汇订单状态：{raw_status}。")


def _normalize_ibkr_status(value: object) -> str:
    if not isinstance(value, str):
        raise IbkrConnectorError("IBKR 订单状态无效。")
    normalized = value.replace(" ", "").lower()
    status = IBKR_STATUS_MAP.get(normalized)
    if status is None:
        raise IbkrConnectorError(f"IBKR 返回未支持的订单状态：{value}。")
    return status


def _required_mapping(value: object, label: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise IbkrConnectorError(f"{label}不是 JSON object。")
    return cast(dict[str, object], value)


def _required_list(value: object, label: str) -> list[object]:
    if not isinstance(value, list):
        raise IbkrConnectorError(f"{label}不是 JSON array。")
    return cast(list[object], value)


def _required_text(mapping: dict[str, object], key: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise IbkrConnectorError(f"IBKR 响应缺少 {key}。")
    return value.strip()


def _decimal(value: object, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise IbkrConnectorError(f"IBKR {field} 不是有效数值。") from exc
    if not result.is_finite():
        raise IbkrConnectorError(f"IBKR {field} 不是有限数值。")
    return result


def _epoch_milliseconds(value: object) -> datetime:
    try:
        milliseconds = int(str(value))
    except ValueError as exc:
        raise IbkrConnectorError("IBKR trade_time_r 不是有效毫秒时间戳。") from exc
    return datetime.fromtimestamp(milliseconds / 1000, tz=UTC)


def _epoch_seconds(value: object) -> datetime:
    try:
        seconds = int(str(value))
    except ValueError as exc:
        raise IbkrConnectorError("IBKR ledger timestamp 不是有效秒级时间戳。") from exc
    return datetime.fromtimestamp(seconds, tz=UTC)


def _env_int(name: str, *, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError as exc:
        raise IbkrConnectorError(f"{name} 必须是整数。") from exc


def _env_bool(name: str, *, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise IbkrConnectorError(f"{name} 必须是布尔值。")
