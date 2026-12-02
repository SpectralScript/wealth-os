from __future__ import annotations

import json
from collections import Counter
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
import sqlalchemy as sa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.dependencies.data_platform import get_data_platform_principal
from app.api.v1 import market_monitor as market_monitor_api
from app.application.source_control_contracts import CatalogPrincipal
from app.core.config import get_settings
from app.infrastructure import futu_market_depth, futu_minutes, managed_futu
from app.infrastructure.managed_tushare import ManagedTushareSource
from app.infrastructure.source_credentials import EncryptedSourceCredentialStore
from app.infrastructure.wealth_quant import (
    market_chart_adjustment,
    market_live_daily,
    market_monitor,
    market_page_quotes,
)
from app.main import create_app
from app.models.futu_minute_session import FutuMinuteSession
from app.models.source_control import SourceControlConnection
from app.schemas.market_monitor import MarketMonitorBar, MarketMonitorSeries

_BASE = "/api/v1/market-monitor/futu"
_SYMBOL = "SH.600000"
_INDEX_SYMBOL = "SH.000688"


@pytest.fixture
def futu(monkeypatch):
    engine = sa.create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for model in (SourceControlConnection, FutuMinuteSession):
        model.__table__.create(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(futu_minutes, "SessionLocal", sessions)
    monkeypatch.setattr(managed_futu, "SessionLocal", sessions)
    vault = EncryptedSourceCredentialStore("test-only-futu-minute-store-encryption-key")
    monkeypatch.setattr(managed_futu, "build_source_credential_resolver", lambda _: vault)
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()
    source_id = str(uuid4())
    with sessions.begin() as session:
        session.add(
            SourceControlConnection(
                id=source_id,
                connector_code="futu_openapi",
                connector_revision=1,
                source_key="futu_openapi",
                name="富途测试",
                environment=get_settings().environment,
                enabled=True,
                config={},
                quota_policy={},
                compliance_policy={},
                lock_version=1,
                credential_ref=vault.protect({"app_key": "fixture", "private_key": pem}).value,
                created_by="user:test",
                updated_by="user:test",
            )
        )

    flags = {
        "now": datetime(2026, 6, 2, 2, 0, 2, tzinfo=UTC),
        "limited": False,
        "history_limited": False,
        "history_previews": False,
        "calendar_limited": False,
        "book_denied": False,
        "ticks_denied": False,
        "current_denied": False,
        "lock": True,
        "archive_in_current": False,
        "full_current_morning": False,
        "volume_history": False,
        "closing_volume_history": False,
        "volume_extended": False,
        "current_volume": 100,
        "current_close": 12,
    }
    cache = {}
    monkeypatch.setattr(futu_minutes, "_now", lambda: flags["now"])
    monkeypatch.setattr(
        futu_minutes,
        "_read_cache",
        lambda key, schema: schema.validate_json(cache[key]) if key in cache else None,
    )
    monkeypatch.setattr(
        futu_minutes, "_write_cache", lambda key, value, ttl: cache.update({key: value})
    )
    monkeypatch.setattr(
        market_page_quotes, "read_cache_batch",
        lambda keys, schema: {
            key: schema.validate_json(cache[key]) for key in keys if key in cache
        },
    )
    monkeypatch.setattr(
        market_page_quotes, "_read_cache",
        lambda key, schema: schema.validate_json(cache[key]) if key in cache else None,
    )
    monkeypatch.setattr(
        market_page_quotes, "_write_cache", lambda key, value, ttl: cache.update({key: value}),
    )
    monkeypatch.setattr(
        market_page_quotes, "now_china",
        lambda: flags["now"].astimezone(futu_minutes.futu_market_zone(_SYMBOL)),
    )

    @contextmanager
    def lock(*args, **kwargs):
        assert kwargs["allow_uncached"] is False
        yield flags["lock"]

    monkeypatch.setattr(futu_minutes, "refresh_lock", lock)
    monkeypatch.setattr(market_page_quotes, "refresh_lock", lock)
    for member in ("_now", "_read_cache", "_write_cache", "refresh_lock"):
        monkeypatch.setattr(market_live_daily, member, getattr(futu_minutes, member))
    for member in ("_read_cache", "_write_cache", "refresh_lock"):
        monkeypatch.setattr(futu_market_depth, member, getattr(futu_minutes, member))
    calls = []
    counts = Counter()

    def send(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-Api-Key") == "fixture"
        name = request.url.path.rsplit("/", 1)[-1]
        calls.append(request)
        counts[name] += 1
        if name == "stock-basicinfo":
            (candidate,) = json.loads(request.content)["code_list"]
            if candidate not in {_SYMBOL, _INDEX_SYMBOL}:
                return httpx.Response(200, json={"ret_code": -7})
            data = {
                "basic_list": [
                    {
                        "code": candidate,
                        "stock_type": "IDX" if candidate == _INDEX_SYMBOL else "STOCK",
                        "stock_id": 2 if candidate == _INDEX_SYMBOL else 123456789,
                        "listing_date": 0,
                    }
                ]
            }
        elif name == "snapshot":
            assert request.method == "POST"
            codes = json.loads(request.content)["code_list"]
            now = flags["now"]
            data = {"snapshot_list": [
                {"code": code, "update_time": int(now.timestamp() * 1000),
                 "data_date": now.date().isoformat(), "last_price": 12, "open_price": 11,
                 "high_price": 13, "low_price": 10, "prev_close_price": 10,
                 "volume": 350, "turnover": 4200}
                for code in codes if code != "SH.600999"
            ]}
        elif name == "trading-days":
            if flags["calendar_limited"]:
                return httpx.Response(200, json={"ret_code": -9})
            extra = [f"2026-05-{day}" for day in range(25, 30)] if flags["volume_history"] else []
            if flags["closing_volume_history"]:
                anchor = date(2026, 6, 2)
                extra = [
                    day.isoformat() for offset in range(28, 1, -1)
                    if (day := anchor - timedelta(days=offset)).weekday() < 5
                ]
            if flags["volume_extended"]:
                anchor = date(2026, 6, 2)
                extra = [
                    day.isoformat() for days in range(2, 40)
                    if (day := anchor - timedelta(days=days)).weekday() < 5
                ]
            data = {
                "trading_days": [
                    {
                        "time": iso,
                        "trade_date_type": "WHOLE",
                        "trade_second": 14400,
                    }
                    for iso in (*extra, "2026-06-01", "2026-06-02", "2026-06-04")
                ]
            }
        elif name == "order-book":
            assert request.method == "POST"
            assert json.loads(request.content) == {"code": _SYMBOL, "num": 5}
            if flags["book_denied"]:
                return httpx.Response(403)
            at = int(flags["now"].timestamp() * 1000)
            data = [{"code": _SYMBOL, "books": [{
                "exchange": "", "bid_flag": 1, "ask_flag": 1, "exchange_data_time_ms": at,
                "order_volume_precision": 1,
                "bid_list": [{"price": 11.99, "volume": 12345, "order_count": 3}],
                "ask_list": [{"price": 12.00, "volume": 20000, "order_count": 0}],
            }]}]
        elif name == "rt-ticker":
            assert request.method == "GET"
            assert dict(request.url.params) == {"num": "40", "period": "NORMAL"}
            symbol = request.url.path.split("/")[-2]
            assert symbol in {_SYMBOL, _INDEX_SYMBOL}
            if flags["ticks_denied"]:
                return httpx.Response(403)
            at = int(flags["now"].timestamp() * 1000)
            tick = {
                "sequence": 9_007_199_254_741_199, "price": 12, "volume": 300,
                "turnover": 3600, "time": at, "ticker_direction": "BUY",
                "period_type": "NORMAL", "tick_type": "AUTO_MATCH",
            }
            data = {"code": symbol, "volume_precision": 0, "ticker_list": [
                tick,
                {**tick, "sequence": 7, "time": at - 86400000},
                {**tick, "sequence": 8, "period_type": "AFTER"},
            ]}
        elif name == "cur-kline":
            if flags["current_denied"]:
                return httpx.Response(200, json={"ret_code": -9})
            if flags["limited"]:
                return httpx.Response(429)
            timestamps = [flags["now"].replace(second=0)]
            price_scale = int(request.url.params["autype"]) + 1
            period = int(request.url.params["ktype"])
            period_aggregate = period in {3, 4, 5, 11}
            if flags["full_current_morning"]:
                timestamps = [
                    datetime(2026, 6, 2, 1, 30, tzinfo=UTC) + timedelta(minutes=index)
                    for index in range(120)
                ]
            if flags["archive_in_current"] and request.url.params["num"] == "370":
                timestamps.extend(
                    datetime(2026, 6, 1, hour, minute, tzinfo=UTC) + timedelta(minutes=index)
                    for hour, minute in ((1, 30), (5, 0))
                    for index in range(120)
                )
            data = {
                "kline_list": [
                    {
                        "code": _SYMBOL,
                        "time_key": int(timestamp.timestamp() * 1000),
                        "open_price": (12 if period_aggregate else 11) * price_scale,
                        "low_price": 10 * price_scale,
                        "high_price": max(13, flags["current_close"]) * price_scale,
                        "close_price": flags["current_close"] * price_scale,
                        "last_close_price": 10 * price_scale,
                        "volume": (100 if period_aggregate else 0) + (
                            flags["current_volume"] if period_aggregate or period == 1
                            else 100 if flags["now"].minute == 0 else 200
                        ),
                        "turnover": 1200 * (1 + int(period_aggregate) + int(
                            period != 1 and flags["now"].minute == 1
                        )),
                    }
                    for timestamp in timestamps
                ]
            }
        else:
            if flags["history_limited"]:
                return httpx.Response(200, json={"ret_code": -12})
            day = request.url.params["start"]
            at = datetime.fromisoformat(day + (
                "T01:31:00+00:00" if flags["volume_history"] or flags["volume_extended"]
                else "T01:32:00+00:00"
            ))
            if request.url.params["ktype"] == "2":
                assert request.url.params["end"] == day
            else:
                assert request.url.params["ktype"] == "1"
            price_scale = int(request.url.params["autype"]) + 1
            row = {
                "time_key": int(at.timestamp() * 1000),
                "open": 10 * price_scale,
                "low": 9 * price_scale,
                "high": 11 * price_scale,
                "close": 10.5 * price_scale,
                "last_close": 10 * price_scale,
                "volume": 100 * price_scale,
                "turnover": 1050 * price_scale,
            }
            data = {"kline_list": [row]}
            if flags["closing_volume_history"] and request.url.params["ktype"] == "1":
                parsed = date.fromisoformat(day)
                data["kline_list"] = [
                    {**row, "time_key": int((datetime(
                        parsed.year, parsed.month, parsed.day, hour, minute, tzinfo=UTC,
                    ) + timedelta(minutes=offset)).timestamp() * 1000)}
                    for hour, minute in ((1, 31), (5, 1))
                    for offset in range(120)
                ]
            if flags["history_previews"]:
                future = datetime.fromisoformat(day + "T05:01:00+00:00")
                data["kline_list"].append({**row, "time_key": int(future.timestamp() * 1000)})
            if flags["volume_extended"]:
                data["kline_list"].append({**row, "time_key": row["time_key"] + 60_000})
            if flags["volume_history"]:
                if day == "2026-05-26":
                    row["volume"] = 0
                data["kline_list"].append({
                    **row, "time_key": row["time_key"] + 60_000, "volume": 100,
                })
                if day in ("2026-05-27", "2026-06-01"):
                    data["kline_list"].append({**row, "time_key": row["time_key"] + 120_000})
        return httpx.Response(200, json={"ret_code": 0, "data": data})

    monkeypatch.setattr(
        managed_futu, "_http_client", lambda _: httpx.Client(transport=httpx.MockTransport(send))
    )
    app = create_app()
    app.dependency_overrides[get_data_platform_principal] = lambda: CatalogPrincipal(
        "user:test",
        frozenset({"viewer"}),
    )
    with TestClient(app) as client:
        yield client, flags, counts, calls, sessions, source_id


def test_打开已核验证券才读取实时分钟_同分钟去重并补齐历史(futu):
    client, flags, counts, calls, sessions, source_id = futu
    availability = f"{_BASE}/minute-availability/600000.SH"
    assert client.get(availability, params={"kind": "index"}).json()["status"] == "unsupported"
    assert client.get(availability, params={"kind": "stock"}).json() == {
        "status": "available",
        "symbol": _SYMBOL,
        "time_zone": "Asia/Shanghai",
        "kind": "stock",
        "market_open": True,
        "next_session_change_at": "2026-06-02T11:30:00+08:00",
    }
    assert client.get(f"{_BASE}/minute-availability/881001.WI").json()["status"] == "unsupported"
    assert counts == Counter({"stock-basicinfo": 1, "trading-days": 1})

    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    first = client.get(path, params={"live": True})
    assert first.status_code == 200, first.json()
    assert first.json()["market_open"] is True
    assert [row["endpoint"] for row in first.json()["rows"]] == ["history_kline", "cur_kline"]
    assert first.json()["rows"][-1]["minute_of_day"] == 600
    assert first.json()["rows"][-1]["cumulative_amount"] is None
    assert first.json()["next_before"] == "2026-06-02"
    assert calls[-1].url.params["num"] == "370"
    assert client.get(path, params={"live": True}).json()["rows"] == first.json()["rows"]
    assert counts["cur-kline"] == counts["history-kline"] == 1

    previous = client.get(path, params={"live": True, "before": first.json()["next_before"]})
    assert previous.status_code == 200, previous.json()
    assert previous.json()["trade_date"] == "2026-06-01"
    assert previous.json()["refresh_at"] is None
    assert previous.json()["rows"][0]["endpoint"] == "history_kline"
    assert calls[-1].url.params["end"] == "2026-06-02"
    assert (
        client.get(path, params={"before": "2026-06-02"}).json()["rows"] == previous.json()["rows"]
    )
    assert counts["history-kline"] == 2 and counts["cur-kline"] == 1

    flags["now"] = datetime(2026, 6, 2, 2, 1, 2, tzinfo=UTC)
    update = client.get(path, params={"live": True})
    assert update.status_code == 200 and len(update.json()["rows"]) == 3
    assert counts["history-kline"] == 2
    assert calls[-1].url.params["num"] == "3"
    with sessions() as session:
        assert session.scalar(sa.select(sa.func.count()).select_from(FutuMinuteSession)) == 2
    with sessions.begin() as session:
        session.get_one(SourceControlConnection, source_id).enabled = False
    disabled = client.get(availability, params={"kind": "stock"}).json()
    assert disabled["status"] == "source_unavailable" and disabled["symbol"] is None
    assert client.get(path, params={"live": True}).status_code == 503


@pytest.mark.parametrize("has_today_history", [False, True])
def test_实时分钟权限不足时显示可得的历史并在权限恢复后切回实时(futu, has_today_history):
    client, flags, counts, _, _, _ = futu
    if not has_today_history:
        flags["now"] = datetime(2026, 6, 2, 1, 30, 2, tzinfo=UTC)
    flags["current_denied"] = True
    path = f"{_BASE}/minute-bars/600000.SH"
    params = {"kind": "stock", "live": "true", "adjustment": "forward_adjusted"}
    shown_day = "2026-06-02" if has_today_history else "2026-06-01"
    for _ in range(2):
        response = client.get(path, params=params)
        assert response.status_code == 200
        page = response.json()
        assert page["market_open"] and page["live_permission_denied"] and page["delayed"]
        assert page["trade_date"] == page["next_before"] == shown_day
        assert page["adjustment_anchor"] == "2026-06-02"
        assert page["rows"] and all(row["trade_date"] == shown_day for row in page["rows"])
        assert all(row["endpoint"] == "history_kline" for row in page["rows"])
        flags["now"] += timedelta(minutes=1)
    assert counts["cur-kline"] == 1

    flags["now"] += timedelta(minutes=5)
    flags["current_denied"] = False
    page = client.get(path, params=params).json()
    assert page["market_open"] and not page["live_permission_denied"] and not page["delayed"]
    assert page["trade_date"] == "2026-06-02"
    assert counts["cur-kline"] == 2


def test_盘口只在正常交易时段每标的每分钟读一次并分别报告权限(futu):
    client, flags, counts, _, sessions, source_id = futu
    path = f"{_BASE}/market-depth/{_SYMBOL}?kind=stock"
    flags["now"] = datetime(2026, 6, 2, 1, 29, 59, tzinfo=UTC)
    closed = client.get(path).json()
    assert closed["market_open"] is False and closed["refresh_at"] is None
    assert closed["order_book"]["status"] == "not_loaded"
    assert counts["order-book"] == counts["rt-ticker"] == 0

    flags["now"] = datetime(2026, 6, 2, 1, 30, 1, tzinfo=UTC)
    opened = client.get(path)
    assert opened.status_code == 200, opened.json()
    depth = opened.json()
    assert depth["market_open"] is True
    assert datetime.fromisoformat(depth["refresh_at"]).minute == 31
    book = depth["order_book"]["rows"][0]
    assert book["bids"] == [{"price": 11.99, "quantity": 1234.5, "order_count": 3}]
    assert book["asks"][0]["order_count"] is None
    assert depth["order_book"]["source_id"] == source_id
    assert [tick["sequence"] for tick in depth["recent_trades"]["rows"]] == [
        "9007199254741199",
    ]
    assert depth["recent_trades"]["rows"][0]["side"] == "buy"
    assert client.get(path).json() == depth
    assert counts["order-book"] == counts["rt-ticker"] == 1

    flags["now"] += timedelta(minutes=1)
    flags["book_denied"] = True
    partial = client.get(path).json()
    assert partial["order_book"]["status"] == "permission"
    assert partial["order_book"]["received_at"] == depth["order_book"]["received_at"]
    assert partial["recent_trades"]["status"] == "ready"
    assert partial["recent_trades"]["received_at"] != depth["recent_trades"]["received_at"]
    assert counts["order-book"] == counts["rt-ticker"] == 2

    flags["now"] = datetime(2026, 6, 2, 3, 30, 1, tzinfo=UTC)
    paused = client.get(path).json()
    assert paused["market_open"] is False and paused["order_book"]["rows"] == [book]
    assert paused["order_book"]["status"] == "ready"
    assert counts["order-book"] == counts["rt-ticker"] == 2
    flags["now"] = datetime(2026, 6, 2, 5, 0, 1, tzinfo=UTC)
    flags["book_denied"] = False
    assert client.get(path).json()["order_book"]["status"] == "ready"
    assert counts["order-book"] == counts["rt-ticker"] == 3

    with sessions.begin() as session:
        session.get_one(SourceControlConnection, source_id).enabled = False
    assert client.get(path).status_code == 503
    assert counts["order-book"] == counts["rt-ticker"] == 3


def test_指数只读逐笔并说明没有买卖盘(futu):
    client, _, counts, _, _, _ = futu
    response = client.get(f"{_BASE}/market-depth/{_INDEX_SYMBOL}?kind=index")
    assert response.status_code == 200
    depth = response.json()
    assert depth["order_book"]["status"] == "unsupported"
    assert depth["order_book"]["rows"] == []
    assert depth["recent_trades"]["status"] == "ready" and depth["recent_trades"]["rows"]
    assert counts["order-book"] == 0 and counts["rt-ticker"] == 1


def test_午休不展示无成功快照的旧权限错误并于开市重新读取(futu):
    client, flags, counts, _, _, _ = futu
    path = f"{_BASE}/market-depth/{_SYMBOL}?kind=stock"
    flags["now"] = datetime(2026, 6, 2, 3, 29, 40, tzinfo=UTC)
    flags["book_denied"] = flags["ticks_denied"] = True
    failed = client.get(path).json()
    assert failed["market_open"] is True
    assert failed["order_book"]["status"] == failed["recent_trades"]["status"] == "permission"

    flags["now"] += timedelta(minutes=1)
    paused = client.get(path).json()
    assert paused["market_open"] is False
    assert paused["order_book"]["status"] == paused["recent_trades"]["status"] == "not_loaded"
    assert counts["order-book"] == counts["rt-ticker"] == 1

    flags["now"] = datetime(2026, 6, 2, 5, 0, 1, tzinfo=UTC)
    flags["book_denied"] = flags["ticks_denied"] = False
    resumed = client.get(path).json()
    assert resumed["market_open"] is True
    assert resumed["order_book"]["status"] == resumed["recent_trades"]["status"] == "ready"
    assert counts["order-book"] == counts["rt-ticker"] == 2


def test_交易状态在交易时段边界切换且不请求行情(futu):
    client, flags, counts, _, _, _ = futu
    path = f"{_BASE}/minute-availability/600000.SH?kind=stock"
    flags["calendar_limited"] = True
    unavailable = client.get(path).json()
    assert unavailable["status"] == "available" and "market_open" not in unavailable
    flags["calendar_limited"] = False
    for now, is_open, next_change in (
        (datetime(2026, 6, 2, 3, 29, tzinfo=UTC), True, "2026-06-02T11:30:00+08:00"),
        (datetime(2026, 6, 2, 3, 30, tzinfo=UTC), False, "2026-06-02T13:00:00+08:00"),
        (datetime(2026, 6, 2, 5, 0, tzinfo=UTC), True, "2026-06-02T15:00:00+08:00"),
        (datetime(2026, 6, 2, 7, 0, tzinfo=UTC), False, "2026-06-04T09:30:00+08:00"),
        (datetime(2026, 6, 3, 2, 0, tzinfo=UTC), False, "2026-06-04T09:30:00+08:00"),
    ):
        flags["now"] = now
        state = client.get(path).json()
        assert state["market_open"] is is_open
        assert state["next_session_change_at"] == next_change
    assert counts == Counter({"stock-basicinfo": 1, "trading-days": 2})


def test_午休历史响应中尚未到达的下午分钟不展示也不写入缓存(futu):
    client, flags, counts, _, sessions, source_id = futu
    flags["now"] = datetime(2026, 6, 2, 4, 0, tzinfo=UTC)
    flags["history_previews"] = True
    response = client.get(
        f"{_BASE}/minute-bars/600000.SH", params={"kind": "stock", "live": "true"},
    )
    assert response.status_code == 200
    page = response.json()
    assert not page["market_open"] and len(page["rows"]) == 1
    assert counts["cur-kline"] == 0 and counts["history-kline"] == 1
    with sessions() as session:
        (shard,) = session.scalars(sa.select(FutuMinuteSession).where(
            FutuMinuteSession.source_id == source_id,
        )).all()
        assert len(futu_minutes._ROW_LIST.validate_json(futu_minutes.decompress(shard.rows))) == 1


def test_午休收盘及节假日只用历史_最终分片长期复用(futu):
    client, flags, counts, _, _, _ = futu
    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    flags["now"] = datetime(2026, 6, 2, 4, 16, tzinfo=UTC)
    noon = client.get(path, params={"live": True})
    assert noon.status_code == 200, noon.json()
    assert noon.json()["market_open"] is False
    assert noon.json()["refresh_at"].endswith(("05:00:00Z", "13:00:00+08:00"))
    assert counts["cur-kline"] == 0 and counts["history-kline"] == 1
    flags["now"] = datetime(2026, 6, 2, 4, 45, tzinfo=UTC)
    assert client.get(path, params={"live": True}).json()["rows"] == noon.json()["rows"]
    assert counts["history-kline"] == 1

    flags["now"] = datetime(2026, 6, 2, 7, 20, tzinfo=UTC)
    assert client.get(path, params={"live": True}).status_code == 200
    flags["now"] = datetime(2026, 6, 3, 2, 0, tzinfo=UTC)
    holiday = client.get(path, params={"live": True})
    assert holiday.json()["trade_date"] == "2026-06-02"
    assert holiday.json()["market_open"] is False
    assert counts["cur-kline"] == 0 and counts["history-kline"] == 2


def test_同一图表依时间切换当前与历史并校验午休前的末根分钟线(futu):
    client, flags, _, calls, _, _ = futu
    path = f"{_BASE}/minute-bars/{_SYMBOL}"

    def observe(at, active, *expected_endpoints):
        flags["now"] = datetime.fromisoformat(at)
        previous_calls = len(calls)
        response = client.get(path, params={"live": True})
        assert response.status_code == 200, response.json()
        assert response.json()["market_open"] is active
        requests = [call.url.path.rsplit("/", 1)[-1] for call in calls[previous_calls:]]
        assert [request for request in requests if request.endswith("-kline")] == list(
            expected_endpoints,
        )
        return response.json()

    before = observe("2026-06-02T01:29:50+00:00", False, "history-kline")
    assert before["trade_date"] == "2026-06-01"
    assert before["refresh_at"].endswith(("01:30:00Z", "09:30:00+08:00"))
    observe("2026-06-02T01:30:01+00:00", True, "cur-kline")

    flags["full_current_morning"] = True
    morning = observe("2026-06-02T03:29:02+00:00", True, "history-kline", "cur-kline")
    assert len(morning["rows"]) == 120
    flags["full_current_morning"] = False
    noon = observe("2026-06-02T03:30:01+00:00", False, "history-kline")
    assert noon["refresh_at"].endswith(("05:00:00Z", "13:00:00+08:00"))

    observe("2026-06-02T05:00:01+00:00", True, "cur-kline")
    closed = observe("2026-06-02T07:00:01+00:00", False, "history-kline")
    assert closed["refresh_at"].endswith(("07:15:00Z", "15:15:00+08:00"))


def test_当前接口已带回完整的上一交易日则右拉复用其分片(futu):
    client, flags, counts, _, _, _ = futu
    flags["archive_in_current"] = True
    flags["now"] = datetime(2026, 6, 2, 1, 30, tzinfo=UTC)
    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    head = client.get(path, params={"live": True})
    assert head.status_code == 200
    averages = {"volume": {"5": 100, "10": 100, "20": 100},
                "amount": {"5": 1200, "10": 1200, "20": 1200}}
    assert head.json()["rows"][0]["turnover_averages"] == averages
    older = client.get(path, params={"before": "2026-06-02"})
    assert older.status_code == 200, older.json()
    assert len(older.json()["rows"]) == 240
    assert counts["cur-kline"] == 1 and counts["history-kline"] == 0
    with_ma = client.get(path, params={"before": "2026-06-02", "trend_ma": "2,5,10"}).json()
    rows = with_ma["rows"]
    assert rows[0]["moving_averages"]["2"] is None and rows[1]["moving_averages"]["2"] == 12
    assert rows[120]["moving_averages"]["2"] is None and rows[121]["moving_averages"]["2"] == 12
    assert rows[3]["turnover_averages"]["volume"]["5"] is None
    assert rows[4]["turnover_averages"]["amount"] == {"5": 1200, "10": None, "20": None}
    assert rows[120]["turnover_averages"] == averages
    assert counts["cur-kline"] == 1 and counts["history-kline"] == 0


def test_分钟复权口径独立缓存且前复权头页和历史页共用基准(futu):
    client, _, counts, calls, _, _ = futu
    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    raw = client.get(path, params={"live": True}).json()
    params = {"live": True, "adjustment": "forward_adjusted"}
    adjusted = client.get(path, params=params).json()
    assert adjusted["adjustment"] == "forward_adjusted"
    assert raw["adjustment"] == "raw" and raw["adjustment_anchor"] is None
    assert raw["rows"][-1]["close"] == adjusted["rows"][-1]["close"] == 12
    assert raw["rows"][0]["volume"] == adjusted["rows"][0]["volume"] == 100
    assert client.get(path, params=params).json()["rows"] == adjusted["rows"]
    assert counts["cur-kline"] == 1
    older = client.get(path, params={**params, "before": adjusted["next_before"]}).json()
    assert older["adjustment_anchor"] == adjusted["adjustment_anchor"] == "2026-06-02"
    assert [call.url.params["autype"] for call in calls[-2:]] == ["1", "0"]
    assert older["rows"][0]["close"] == 21
    assert older["rows"][0]["volume"] == 100 and older["rows"][0]["amount"] == 1050
    assert client.get(path, params={**params, "before": adjusted["next_before"]}).json() == older
    assert counts["history-kline"] == 3


def test_限频和共享锁失败时复用已保存分钟线(futu):
    client, flags, counts, _, _, _ = futu
    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    first = client.get(path, params={"live": True}).json()
    flags["now"] = datetime(2026, 6, 2, 2, 1, 2, tzinfo=UTC)
    flags["lock"] = False
    busy = client.get(path, params={"live": True}).json()
    assert busy["rows"] == first["rows"] and busy["delayed"] is True
    assert counts["cur-kline"] == 1
    flags["lock"] = True
    flags["limited"] = True
    limited = client.get(path, params={"live": True}).json()
    assert limited["rows"] == first["rows"] and limited["delayed"] is True
    flags["now"] = datetime(2026, 6, 2, 2, 2, 2, tzinfo=UTC)
    client.get(path, params={"live": True})
    assert counts["cur-kline"] == 2


def test_历史额度不足时仍能更新当前分钟线(futu):
    client, flags, counts, _, _, _ = futu
    path = f"{_BASE}/minute-bars/{_SYMBOL}"
    flags["history_limited"] = True
    assert client.get(path, params={"before": "2026-06-02"}).status_code == 429
    assert client.get(path, params={"live": True}).status_code == 200
    assert counts["history-kline"] == counts["cur-kline"] == 1


def test_只刷新当前页标的并共享快照直到TuShare收盘数据确认(futu, monkeypatch):
    client, flags, counts, calls, _, _ = futu
    path = "/api/v1/market-monitor/page-quotes"
    source = ManagedTushareSource("fixture", "fixture", 1)
    published = False

    def official(source, day, targets, *, allow_indexes):
        if not published or day != date(2026, 6, 2):
            return {}
        return {
            key: market_page_quotes.MarketPageQuoteRead(
                source="TuShare", trade_date=day, close=13, previous_close=10, return_ratio=0.3,
            )
            for key in targets
        }

    monkeypatch.setattr(market_monitor_api, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market_monitor_api, "beijing_only_boards", lambda _: set())
    monkeypatch.setattr(market_page_quotes, "enabled_tushare_source", lambda: source)
    monkeypatch.setattr(market_page_quotes, "_official_quotes", official)

    def fetch(*targets):
        response = client.post(path, json={"targets": [
            {"symbol": symbol, "kind": kind} for symbol, kind in targets
        ]})
        assert response.status_code == 200, response.text
        return response.json()

    first_page = (("600000.SH", "stock"), ("000688.SH", "index"), ("600999.SH", "stock"))
    second_page = (("600000.SH", "stock"), ("510300.SH", "fund"))
    first = fetch(*first_page)
    assert first["market_open"] is True
    assert first["items"]["stock:600000.SH"]["return_ratio"] == 0.2
    assert first["items"]["index:000688.SH"]["source"] == "Futu"
    assert "stock:600999.SH" not in first["items"]
    assert fetch(*first_page) == first
    assert counts["snapshot"] == 1
    assert fetch(*second_page)["items"]["fund:510300.SH"]["close"] == 12
    snapshots = [json.loads(item.content)["code_list"] for item in calls
                 if item.url.path.endswith("/snapshot")]
    assert snapshots == [["SH.600000", "SH.000688", "SH.600999"], ["SH.510300"]]

    flags["now"] += timedelta(minutes=1)
    assert fetch(*second_page)["items"]["stock:600000.SH"]["source"] == "Futu"
    assert counts["snapshot"] == 3
    assert json.loads(calls[-1].content)["code_list"] == ["SH.600000", "SH.510300"]
    flags["now"] = datetime(2026, 6, 2, 4, tzinfo=UTC)
    paused = fetch(*second_page)
    assert paused["market_open"] is False
    assert datetime.fromisoformat(paused["refresh_at"]) == datetime(2026, 6, 2, 5, tzinfo=UTC)
    assert paused["items"]["stock:600000.SH"]["source"] == "Futu"

    flags["now"] = datetime(2026, 6, 2, 7, 2, tzinfo=UTC)
    closing = fetch(*second_page)
    assert closing["market_open"] is False
    assert closing["items"]["stock:600000.SH"]["source"] == "Futu"
    flags["now"] += timedelta(minutes=1)
    assert fetch(*second_page)["items"] == closing["items"]
    before = counts["snapshot"]
    published = True
    assert fetch(*second_page)["items"]["stock:600000.SH"]["source"] == "TuShare"
    assert counts["snapshot"] == before
    published = False
    flags["now"] = datetime(2026, 6, 3, 2, tzinfo=UTC)
    assert fetch(*second_page)["items"]["stock:600000.SH"]["trade_date"] == "2026-06-02"
    assert counts["snapshot"] == before
    assert set(counts) == {"trading-days", "snapshot"}


def test_日线估算收盘量复用前二十日完整分钟并在午休和收盘时切换(futu, monkeypatch):
    client, flags, counts, calls, _, _ = futu
    flags["closing_volume_history"] = True
    path = "/api/v1/market-monitor/series/stock/600000.SH/history"
    params = {"live_day": True, "summary_only": True, "include_volume_forecast": True}
    monkeypatch.setattr(
        market_monitor, "_market_series",
        lambda symbol, kind, *_: MarketMonitorSeries(
            symbol=symbol, kind=kind, source="TuShare", status="empty", rows=[],
        ),
    )
    monkeypatch.setattr(
        market_monitor, "_enabled_source", lambda: ManagedTushareSource("fixture", "fixture", 1)
    )
    monkeypatch.setattr(
        market_monitor, "now_china",
        lambda: flags["now"].astimezone(futu_minutes.futu_market_zone(_SYMBOL)),
    )

    chart = client.get(path, params={"live_day": True}).json()
    assert chart["rows"][-1]["volume"] == 100
    assert "volume_forecast" not in chart and counts["history-kline"] == 0
    raw = client.get(path, params=params).json()
    forecast = raw["volume_forecast"]
    assert raw["rows"][-1]["volume"] == 100
    assert forecast["estimated_close_volume"] == 800
    assert forecast["expected_progress"] == 0.125
    assert datetime.fromisoformat(forecast["closes_at"]) == datetime(2026, 6, 2, 7, tzinfo=UTC)
    assert len(forecast["sampled_dates"]) == 20
    assert forecast["sampled_dates"][0] == "2026-05-05"
    assert forecast["sampled_dates"][-1] == "2026-06-01"
    assert counts["history-kline"] == 20
    assert counts["cur-kline"] == 1
    assert all(call.url.params["ktype"] == "1" for call in calls
               if call.url.path.endswith("history-kline"))

    flags["now"] += timedelta(minutes=1)
    updated = client.get(path, params=params).json()
    assert updated["rows"][-1]["volume"] == 200
    assert updated["volume_forecast"]["estimated_close_volume"] == pytest.approx(200 * 240 / 31)
    assert counts["history-kline"] == 20
    assert counts["cur-kline"] == 2

    flags["now"] = datetime(2026, 6, 2, 4, tzinfo=UTC)
    paused = client.get(path, params=params).json()
    assert paused["volume_forecast"]["estimated_close_volume"] == 200
    assert paused["volume_forecast"]["expected_progress"] == 0.5
    assert counts["cur-kline"] == 2

    flags["now"] = datetime(2026, 6, 2, 7, tzinfo=UTC)
    assert "volume_forecast" not in client.get(path, params=params).json()
    assert counts["cur-kline"] == 2


def test_当前图表按原生周期限量读取_盘后以TuShare为准(futu, monkeypatch):
    client, flags, counts, calls, _, _ = futu
    path = "/api/v1/market-monitor/series/stock/600000.SH/history"
    previous = MarketMonitorBar(
        trade_date=date(2026, 6, 1),
        open=12,
        high=13,
        low=11,
        close=12,
        previous_close=11.5,
        volume=100,
        amount=1200,
    )
    tushare = [previous]
    periods = ("week", "month", "quarter", "half_year", "year")
    projections = {}
    chart_reads = 0

    def read(symbol, kind, first, last, source):
        nonlocal chart_reads
        chart_reads += 1
        return MarketMonitorSeries(
            symbol=symbol,
            kind=kind,
            source="TuShare",
            status="ok",
            rows=[row for row in tushare if first <= row.trade_date <= last],
        )

    def cached(operation, inputs, schema, calculate, **kwargs):
        if operation != "market-chart-live-head:v6":
            return calculate()
        key = repr(inputs)
        if key not in projections:
            projections[key] = schema.dump_json(calculate())
        return schema.validate_json(projections[key])

    monkeypatch.setattr(market_monitor, "_market_series", read)
    monkeypatch.setattr(
        market_monitor, "_enabled_source", lambda: ManagedTushareSource("fixture", "fixture", 1)
    )
    monkeypatch.setattr(market_monitor, "cached_projection", cached)
    monkeypatch.setattr(
        market_monitor,
        "now_china",
        lambda: flags["now"].astimezone(futu_minutes.futu_market_zone(_SYMBOL)),
    )
    monkeypatch.setattr(
        market_chart_adjustment, "_factor_range", lambda *args: {previous.trade_date: 1.0}
    )

    assert client.get(path).status_code == 200
    assert not counts
    raw = client.get(path, params={"live_day": True}).json()
    assert raw["live_daily"]["method"] == "futu_current_daily"
    assert raw["live_daily"]["market_open"] is True
    assert datetime.fromisoformat(raw["live_refresh_at"]) == flags["now"].replace(
        second=0,
    ) + timedelta(minutes=1)
    assert raw["rows"][-1]["trade_date"] == "2026-06-02"
    assert raw["rows"][-1]["open"] == 11 and raw["rows"][-1]["close"] == 12
    assert raw["rows"][-1]["previous_close"] == 10
    assert raw["rows"][-1]["price_phase"]["state"] == "insufficient"
    adjusted = client.get(path, params={"live_day": True, "adjustment": "forward_adjusted"}).json()
    assert adjusted["live_daily"]["estimated_adjustment"] is True
    assert adjusted["adjustment_anchor"] == "2026-06-01"
    assert adjusted["rows"][-1]["close"] == pytest.approx(14.4)
    assert adjusted["live_daily"]["raw_bar"]["close"] == 12
    summary_params = {"live_day": True, "summary_only": True}
    summary = client.get(path, params=summary_params).json()
    assert summary["rows"] == [summary["latest_daily"]] and summary["next_before"] is None
    assert summary["latest_daily"] == raw["latest_daily"]
    assert summary["live_daily"] == raw["live_daily"]
    for period in periods:
        params = {"live_day": True, "period": period}
        current = client.get(path, params=params).json()
        candle = current["rows"][-1]
        assert "price_phase" not in candle
        assert current["live_daily"]["raw_bar"] == raw["live_daily"]["raw_bar"]
        assert current["latest_daily"] == raw["live_daily"]["raw_bar"]
        if period != "half_year":
            assert current["live_period"]["period"] == period
        assert current["live_refresh_at"] == raw["live_refresh_at"]
        assert (candle["open"], candle["high"], candle["low"], candle["close"]) == (12, 13, 10, 12)
        assert candle["volume"] == 200 and candle["amount"] == 2400
        before_reads = chart_reads
        assert client.get(path, params=params).json() == current
        assert chart_reads == before_reads
    adjusted_week = client.get(
        path, params={"live_day": True, "period": "week", "adjustment": "forward_adjusted"}
    ).json()
    assert adjusted_week["rows"][-1]["open"] == 12
    assert adjusted_week["rows"][-1]["close"] == pytest.approx(14.4)
    assert adjusted_week["rows"][-1]["volume"] == 200
    assert counts["cur-kline"] == 5
    request_types = [
        (item.url.params["ktype"], item.url.params["autype"], item.url.params["num"])
        for item in calls if item.url.path.endswith("cur-kline")
    ]
    assert request_types == [
        ("2", "0", "1"), ("3", "0", "1"), ("4", "0", "1"),
        ("11", "0", "1"), ("5", "0", "1"),
    ]

    flags["now"] = datetime(2026, 6, 2, 2, 1, 2, tzinfo=UTC)
    flags["current_close"] = 14
    flags["current_volume"] = 200
    updated = client.get(path, params={"live_day": True}).json()
    last = updated["rows"][-1]
    assert len(updated["rows"]) == len(raw["rows"]) and last["trade_date"] == "2026-06-02"
    assert (last["open"], last["high"], last["low"], last["close"]) == (11, 14, 10, 14)
    assert last["volume"] == 200 and last["amount"] == 2400
    assert datetime.fromisoformat(updated["live_daily"]["observed_at"]) == flags["now"]
    for period in periods:
        current = client.get(path, params={"live_day": True, "period": period}).json()
        candle = current["rows"][-1]
        assert (candle["open"], candle["high"], candle["low"], candle["close"]) == (12, 14, 10, 14)
        assert candle["volume"] == 300 and candle["amount"] == 3600
    assert counts["cur-kline"] == 10

    flags["now"] = datetime(2026, 6, 2, 3, 30, tzinfo=UTC)
    midday = client.get(path, params={"live_day": True, "period": "week"}).json()
    assert midday.get("live_period") is None
    assert midday["live_daily"]["method"] == "futu_daily"
    assert midday["live_daily"]["market_open"] is False
    assert midday["rows"][-1]["close"] == midday["latest_daily"]["close"] == 10.5
    midday_summary = client.get(path, params=summary_params).json()
    assert midday_summary["latest_daily"] == midday["latest_daily"]
    assert counts["history-kline"] == 1
    assert calls[-1].url.params["ktype"] == "2"
    assert datetime.fromisoformat(midday["live_refresh_at"]) == datetime(2026, 6, 2, 5, tzinfo=UTC)
    assert counts["cur-kline"] == 10
    prior_history_calls = counts["history-kline"]

    flags["now"] = datetime(2026, 6, 2, 7, 0, 30, tzinfo=UTC)
    daily = client.get(path, params={"live_day": True}).json()
    assert daily["live_daily"]["method"] == "futu_daily"
    assert daily["live_daily"]["market_open"] is False
    assert daily["rows"][-1]["close"] == 10.5
    assert calls[-1].url.params["ktype"] == "2"
    assert client.get(path, params={"live_day": True}).json()["rows"] == daily["rows"]
    assert counts["history-kline"] == prior_history_calls + 1

    tushare.append(previous.model_copy(update={"trade_date": date(2026, 6, 2), "close": 11.2}))
    confirmed = client.get(path, params={"live_day": True}).json()
    assert confirmed.get("live_daily") is None
    assert confirmed["rows"][-1]["close"] == 11.2
    confirmed_summary = client.get(path, params=summary_params).json()
    assert confirmed_summary.get("live_daily") is None
    assert confirmed_summary["latest_daily"] == confirmed["latest_daily"]
    confirmed_week = client.get(path, params={"live_day": True, "period": "week"}).json()
    assert confirmed_week["latest_daily"] == confirmed["latest_daily"]
    assert confirmed_week["latest_daily"]["open"] == previous.open
    assert confirmed_week["latest_daily"]["close"] == 11.2
    assert datetime.fromisoformat(confirmed["live_refresh_at"]) == datetime(
        2026, 6, 4, 1, 30, tzinfo=UTC,
    )
    waiting_for_factor = client.get(
        path, params={"live_day": True, "adjustment": "forward_adjusted"}
    ).json()
    assert waiting_for_factor["adjustment_pending_on"] == "2026-06-02"
    assert waiting_for_factor["rows"][-1]["trade_date"] == "2026-06-01"
    monkeypatch.setattr(
        market_chart_adjustment,
        "_factor_range",
        lambda *args: {
            previous.trade_date: 1.0,
            date(2026, 6, 2): 1.2,
        },
    )
    confirmed_adjusted = client.get(
        path, params={"live_day": True, "adjustment": "forward_adjusted"}
    ).json()
    assert confirmed_adjusted.get("adjustment_pending_on") is None
    assert confirmed_adjusted["rows"][-1]["close"] == pytest.approx(11.2)
    assert counts["history-kline"] == prior_history_calls + 1 and counts["cur-kline"] == 10


def test_历史页和未请求实时的周期沿用原数据源(futu, monkeypatch):
    client, _, counts, _, _, _ = futu
    monkeypatch.setattr(market_monitor, "_enabled_source", lambda: None)
    path = "/api/v1/market-monitor/series/stock/600000.SH/history"
    assert client.get(path, params={"period": "week"}).status_code == 200
    assert client.get(
        path, params={"live_day": True, "period": "week", "before": "2026-06-01"}
    ).status_code == 200
    assert not counts


def test_成交基准按前五交易日计算并复用历史分片(futu):
    client, flags, counts, calls, _, _ = futu
    flags["volume_history"] = True
    history = f"{_BASE}/minute-bars/{_SYMBOL}"
    assert client.get(history, params={"before": "2026-06-02"}).status_code == 200
    assert counts["history-kline"] == 1

    baseline = f"{_BASE}/minute-volume-baseline/{_SYMBOL}"
    response = client.get(baseline, params={"day": "2026-06-02"})
    assert response.status_code == 200, response.json()
    profile = response.json()
    assert profile["lookback"] == profile["minimum_samples"] == 5
    assert profile["sampled_dates"] == [
        "2026-05-26",
        "2026-05-27",
        "2026-05-28",
        "2026-05-29",
        "2026-06-01",
    ]
    assert [
        (
            point["minute"], point["sample_count"],
            point["average_cumulative_volume"], point["previous_cumulative_volume"],
        )
        for point in profile["points"]
    ] == [
        (571, 5, 80, 100),
        (572, 5, 180, 200),
        (573, 2, None, 300),
    ]
    assert counts["history-kline"] == 6 and counts["cur-kline"] == 0
    requested_days = [
        item.url.params["start"] for item in calls if item.url.path.endswith("history-kline")
    ]
    assert sorted(requested_days) == ["2026-05-25", *profile["sampled_dates"]]
    assert client.get(baseline, params={"day": "2026-06-02"}).json() == profile
    assert counts["history-kline"] == 6


def test_盘中变化率使用缓存当日量且分五批补齐完整分位窗口(futu, monkeypatch):
    client, flags, counts, _, _, _ = futu
    flags["volume_extended"] = True
    flags["now"] = datetime(2026, 6, 2, 1, 31, 2, tzinfo=UTC)
    flags["current_volume"] = 150
    bars = f"{_BASE}/minute-bars/{_SYMBOL}"
    assert client.get(bars, params={"live": True}).status_code == 200
    cache_write = futu_minutes._write_cache

    def skip_intermediate_profile(key, value, ttl):
        if "volume-baseline-v6" not in key or ttl > 5:
            cache_write(key, value, ttl)

    monkeypatch.setattr(futu_minutes, "_write_cache", skip_intermediate_profile)
    baseline = f"{_BASE}/minute-volume-baseline/{_SYMBOL}"
    for completed_batches in range(1, 6):
        profile = client.get(baseline, params={"day": "2026-06-02"}).json()
        assert counts["history-kline"] == completed_batches * 5
        assert profile["loading_history"] == (completed_batches < 5)
        minute = profile["points"][0]
        assert minute["change_vs_previous"] == minute["change_vs_ma5"] == 0.5
        assert minute["ma5_change_percentile"] == (1 if completed_batches == 5 else None)
    assert profile["previous_trade_date"] == "2026-06-01"
    assert profile["percentile_lookback"] == minute["percentile_sample_count"] == 20
    point = profile["intraday_volume_price"]["571"]
    assert point["phase"] == "opening" and point["complete"] is False
    assert point["samples_1"] == 5
    assert point["volume_percentile_samples_5"] == 0
    assert point["relative_volume_1"] is None and point["signals"] == []

    flags["now"] = datetime(2026, 6, 2, 1, 32, 2, tzinfo=UTC)
    flags["current_volume"] = 200
    assert client.get(bars, params={"live": True}).status_code == 200
    latest = client.get(baseline, params={"day": "2026-06-02"}).json()
    updated = latest["points"]
    assert updated[0] == profile["points"][0]
    assert profile["points"][1]["change_vs_ma5"] is None
    assert updated[1]["change_vs_previous"] == updated[1]["change_vs_ma5"] == 0.75
    assert updated[1]["ma5_change_percentile"] == 1
    assert latest["intraday_volume_price"]["571"]["complete"] is True
    assert latest["intraday_volume_price"]["572"]["complete"] is False
    assert latest["intraday_volume_price"]["571"]["relative_volume_1"] == 1.5
    assert latest["intraday_volume_price"]["572"]["relative_volume_5"] is None
    assert counts["cur-kline"] == 2 and counts["history-kline"] == 25


def test_历史额度不足时标记成交基准缺口且不调用实时分钟接口(futu):
    client, flags, counts, _, _, _ = futu
    flags["volume_history"] = True
    flags["history_limited"] = True
    response = client.get(f"{_BASE}/minute-volume-baseline/{_SYMBOL}", params={"day": "2026-06-02"})
    assert response.status_code == 200
    assert response.json()["delayed"] is True and response.json()["points"] == []
    assert counts["history-kline"] == 1 and counts["cur-kline"] == 0


def test_分钟量价规则采用独立的同刻窗口且无需调用行情源(futu):
    client, _, counts, _, _, _ = futu
    response = client.get(f"{_BASE}/minute-volume-price-rules")
    assert response.status_code == 200
    rules = response.json()
    assert "5 个交易日同刻同窗口的算术平均（MA5）" in rules["basis"]
    assert "20 个先前交易日" in rules["basis"] and "12 个有效样本" in rules["basis"]
    assert "2 基点" in rules["classification"] and "连续两次收盘" in rules["confirmation"]
    assert {rule["code"] for rule in rules["signals"]} == {
        "range_breakout", "range_breakdown", "failed_breakout", "failed_breakdown",
        "vwap_reclaim", "vwap_loss", "breakout_retest", "breakdown_retest",
    }
    assert "峰值量占比" in rules["microstructure"] and "1.20" in rules["retest"]
    assert "三个互不重叠" in rules["local_basis"] and "分歧" in rules["dual_basis"]
    assert not counts
