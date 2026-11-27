from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from threading import Lock
from zoneinfo import ZoneInfo

from redis.exceptions import RedisError

from app.infrastructure.wealth_quant import (
    market_cache,
    market_chart,
    market_monitor,
    market_series_cache,
)
from app.schemas.market_monitor import MarketMonitorBar, MarketMonitorSeries
from app.schemas.market_trend import MarketTrendParameters

SHANGHAI = ZoneInfo("Asia/Shanghai")
NOW = datetime(2026, 11, 27, 17, 30, tzinfo=SHANGHAI)
SEED = MarketMonitorSeries(
    symbol="000300.SH", kind="index", source="TuShare", status="empty", rows=[]
)


class MemoryRedis:
    def __init__(self):
        self.values = {}
        self.locks = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, *, ex):
        assert ex > 0
        self.values[key] = value.encode() if isinstance(value, str) else value

    def mget(self, keys):
        return [self.get(key) for key in keys]

    def exists(self, key):
        return key in self.values

    @contextmanager
    def lock(self, key, **_kwargs):
        with self.locks.setdefault(key, Lock()):
            yield True


def install_cache(monkeypatch):
    store = MemoryRedis()
    for module in (market_cache, market_monitor, market_series_cache):
        monkeypatch.setattr(module, "_cache", lambda: store)
        monkeypatch.setattr(module, "refresh_lock", store.lock)
    return store


def bars(start, end):
    return [
        MarketMonitorBar(
            trade_date=day,
            open=100,
            high=101,
            low=99,
            close=100,
            previous_close=99,
            volume=100,
            amount=10000,
        )
        for offset in range((end - start).days + 1)
        if (day := start + timedelta(days=offset)).weekday() < 5
    ]


def test_日期窗口重叠时只补缺月且保持原查询边界(monkeypatch):
    install_cache(monkeypatch)
    calls = []

    def fetch(start, end):
        calls.append((start, end))
        return bars(start, end)

    read = market_series_cache.read_daily_series
    start = date(2026, 9, 20)
    result = read(SEED, "source-a:000300.SH", start, NOW.date(), NOW, fetch)
    assert calls == [(date(2026, 9, 1), NOW.date())]
    assert all(row.trade_date >= start for row in result.rows)

    later = NOW + timedelta(days=3)
    result = read(SEED, "source-a:000300.SH", date(2026, 8, 17), later.date(), later, fetch)
    assert calls[1:] == [(date(2026, 8, 1), date(2026, 8, 31)), (date(2026, 11, 23), later.date())]
    assert result.status == "ok"
    assert result.rows[-1].trade_date == later.date()
    clipped = read(SEED, "source-a:000300.SH", date(2026, 10, 8), date(2026, 10, 30), later, fetch)
    assert len(calls) == 3
    assert clipped.rows == bars(date(2026, 10, 8), date(2026, 10, 30))

    read(SEED, "source-b:000300.SH", start, NOW.date(), NOW, fetch)
    assert len(calls) == 4


def test_并发请求同一标的只采集一次且异常时保留已成功归档的行情(monkeypatch):
    install_cache(monkeypatch)
    calls = Counter()
    start = date(2026, 11, 2)

    def fetch(first, last):
        calls["ok"] += 1
        return bars(first, last)

    read = market_series_cache.read_daily_series

    def query():
        return read(SEED, "source-a:000300.SH", start, NOW.date(), NOW, fetch)

    with ThreadPoolExecutor(max_workers=4) as pool:
        outputs = list(pool.map(lambda _: query(), range(8)))

    assert calls["ok"] == 1
    assert all(value == outputs[0] for value in outputs)
    later = NOW + timedelta(days=3)

    def incomplete(first, last):
        calls["failed"] += 1
        return []

    for _ in range(2):
        result = read(SEED, "source-a:000300.SH", start, later.date(), later, incomplete)
        assert result.status == "delayed"
        assert result.rows == outputs[0].rows
    assert calls["failed"] == 1


def test_图表仅在收盘序列或参数改变时重算(monkeypatch):
    from wealth_quant.features import chart_indicators

    install_cache(monkeypatch)
    original = chart_indicators.trend_chart_indicators
    calls = []

    def calculate(closes, settings):
        calls.append(settings)
        return original(closes, settings)

    monkeypatch.setattr(chart_indicators, "trend_chart_indicators", calculate)
    parameters = MarketTrendParameters((5, 20, 60), (5, 20, 60), (5, 20), 0.005, 0.0002)
    closes = list(range(80, 145))
    first = market_chart.project_market_trends(closes, parameters)
    assert market_chart.project_market_trends(closes, parameters) == first
    assert len(calls) == 1
    market_chart.project_market_trends([*closes[:-1], 150], parameters)
    changed = MarketTrendParameters((5, 20, 50), (5, 20, 60), (5, 20), 0.005, 0.0002)
    market_chart.project_market_trends(closes, changed)
    assert len(calls) == 3


def test_缓存中断仍可计算图表并读取原行情(monkeypatch):
    def unavailable():
        raise RedisError("测试缓存离线")

    # 连接对象的 Redis 操作（包括锁的 SET）失败，客户端创建本身仍可用。
    class OfflineRedis:
        def __getattr__(self, name):
            def fail(*_args, **_kwargs):
                return unavailable()

            return fail

    monkeypatch.setattr(market_cache, "_cache", OfflineRedis)
    monkeypatch.setattr(market_series_cache, "_cache", OfflineRedis)
    assert market_chart.project_price_analytics([100, 101]).momentum_5 is None
    result = market_series_cache.read_daily_series(
        SEED, "source-a:000300.SH", NOW.date(), NOW.date(), NOW, bars
    )
    assert result.status == "ok"
    assert len(result.rows) == 1


def test_不同观察窗口复用同一年度日历与上市退市名单(monkeypatch):
    from wealth_quant.providers.tushare import market_monitor as provider

    install_cache(monkeypatch)
    monkeypatch.setattr(market_monitor, "now_china", lambda: NOW)
    monkeypatch.setattr(market_monitor._Source, "provider", lambda _source: object())
    calls = []

    def calendar(_provider, first, last):
        calls.append((first, last))
        return (date(first.year, 11, 26), date(first.year, 11, 27))

    def listings(_provider):
        calls.append("listings")
        return (provider.EquityListing("600000.SH", date(1999, 11, 10), None),)

    monkeypatch.setattr(provider, "market_open_dates", calendar)
    monkeypatch.setattr(provider, "market_equity_listings", listings)
    source = market_monitor._Source("test-source:1", "unused", 5)

    assert market_monitor.read_market_calendar(source, date(2026, 11, 26), NOW.date()) == (
        date(2026, 11, 26),
        NOW.date(),
    )
    assert market_monitor.read_market_calendar(source, date(2026, 11, 27), NOW.date()) == (
        NOW.date(),
    )
    assert market_monitor.read_market_listings(source) == market_monitor.read_market_listings(
        source
    )
    assert calls == [(date(2026, 1, 1), date(2026, 12, 31)), "listings"]


def test_等权链式计算复用相同锚点并正确更新新锚点(monkeypatch):
    from wealth_quant.providers.tushare import market_monitor as provider

    install_cache(monkeypatch)
    calculate = provider.chain_equal_weight
    calls = []

    def chain(samples, **anchor):
        calls.append(anchor)
        return calculate(samples, **anchor)

    monkeypatch.setattr(provider, "chain_equal_weight", chain)
    samples = [provider.EqualWeightSample(NOW.date(), 0.1, 100, 20)]
    base = market_monitor.project_equal_weight_samples(samples)
    assert market_monitor.project_equal_weight_samples(samples) == base
    adjusted = market_monitor.project_equal_weight_samples(
        samples, anchor_date=NOW.date(), anchor_level=500.0
    )
    assert base[0].previous_close == 1000.0
    assert adjusted[0].previous_close == 500.0
    assert len(calls) == 2
