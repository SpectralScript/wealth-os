from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.application.input_configuration import InputConfigurations
from app.application.source_control_contracts import CatalogPermissionDeniedError, CatalogPrincipal
from app.core.time import now_china
from app.domain.factor_daily import FactorDailySummary, summarize_factor
from app.infrastructure.wealth_quant import factor_daily as daily
from app.workers.celery_app import celery_app


def test_摘要保留零值和最近截面且不混用周期():
    row = {
        "horizon": 20, "rank_ic": 0, "ic": -0.15, "paired_count": 30,
        "coverage": {"coverage_rate": 0},
        "ic_series": [{"rank_ic": i / 100} for i in range(30)],
    }
    result = summarize_factor({"state": "available", "evaluation": row})
    assert result.state == "available"
    sampled = summarize_factor({
        "state": "available", "sample_profile": "sampled", "evaluation": row,
    })
    assert sampled.state == "sampled"
    assert result.rank_ic == result.coverage_rate == 0
    assert result.rank_series == [i / 100 for i in range(6, 30)]
    row["horizon"] = 5
    other = summarize_factor({"state": "available", "evaluation": row})
    assert other.state == "insufficient" and other.rank_ic is None
    assert summarize_factor({"state": "no_data"}).paired_count is None


def test_授权数据或源码切换时不沿用历史结果(monkeypatch):
    principal = CatalogPrincipal("user:test", frozenset({"viewer"}))
    gateway = MagicMock()
    gateway.describe_factor.return_value = SimpleNamespace(
        factor=SimpleNamespace(availability_reason=None, name="bp"), source_identity="identity",
    )
    service = InputConfigurations(MagicMock(), gateway)
    sources = [("ws", ("v1",), None, (), None)]
    monkeypatch.setattr(service, "_publication_sources", lambda *_: sources)
    scope = service.factor_scope(principal)
    assert scope != service.factor_scope(CatalogPrincipal("user:other", principal.roles))
    with pytest.raises(CatalogPermissionDeniedError):
        service.preview_factor(principal, "bp", expected_scope=scope, expected_identity="older")
    sources.clear()
    with pytest.raises(CatalogPermissionDeniedError):
        service.preview_factor(principal, "bp", expected_scope=scope, expected_identity="identity")
    gateway.preview_factor.assert_not_called()
    assert service.factor_scope(principal) is None


def test_每日覆盖未查看定义并跳过缺数据和已更新项(monkeypatch):
    assert "refresh-factor-catalog" in celery_app.conf.beat_schedule
    account = SimpleNamespace(id="abc", roles=[SimpleNamespace(code="viewer")], is_active=True)
    db = MagicMock()
    db.scalars.return_value = [account]
    db.get.return_value = account
    monkeypatch.setattr(daily, "SessionLocal", lambda: nullcontext(db))
    gateway = MagicMock()
    gateway.list_factors.return_value = SimpleNamespace(
        source_identity="source",
        entries=[SimpleNamespace(definition=SimpleNamespace(name=name, availability_reason=None))
                 for name in ("missing", "new", "new", "ready", "failed", "old")],
    )
    monkeypatch.setattr(daily, "get_quant_gateway", lambda: gateway)
    service = MagicMock()
    service.factor_scope.return_value = "scope"
    service.factor_input_readiness.return_value = {"missing": ["价格"]}
    monkeypatch.setattr(daily, "InputConfigurations", lambda *_: service)
    cache = MagicMock()
    cache.exists.return_value = 0
    monkeypatch.setattr(daily, "_cache", lambda: cache)
    monkeypatch.setattr(daily, "refresh_lock", lambda *_, **__: nullcontext(True))
    now = now_china()
    previous = {
        "ready": FactorDailySummary(state="available", checked_at=now),
        "old": FactorDailySummary(state="no_data", checked_at=now - timedelta(days=1)),
        "failed": FactorDailySummary(state="failed", checked_at=now - timedelta(minutes=40)),
    }
    monkeypatch.setattr(daily, "daily_summaries", lambda *_: previous)
    jobs = []
    daily.schedule_daily_factors(lambda *args: jobs.append(args))
    assert [job[-1] for job in jobs] == ["new", "old", "failed"]
    cache.exists.return_value = daily._MAX_IN_FLIGHT - 1
    limited = []
    daily.schedule_daily_factors(lambda *args: limited.append(args))
    assert limited == jobs[:1]
    previous["ready"].expansion = "running"
    cache.exists.side_effect = [daily._MAX_IN_FLIGHT, 1]
    replenished = []
    daily.schedule_daily_factors(lambda *args: replenished.append(args))
    assert replenished == jobs[:1]
    service.preview_factor.side_effect = RuntimeError("计算失败")
    daily.refresh_daily_factor(*jobs[0])
    assert FactorDailySummary.model_validate_json(cache.set.call_args.args[1]).state == "failed"
    account.is_active = False
    daily.refresh_daily_factor(*jobs[1])
    service.preview_factor.assert_called_once()


def test_跨午夜延续盘后同一批次():
    start = now_china().replace(hour=17, minute=0, second=0, microsecond=0)
    assert daily._cycle(start - timedelta(seconds=1)) != daily._cycle(start)
    assert daily._cycle(start) == daily._cycle(start + timedelta(hours=23))
    assert daily._cycle(start) != daily._cycle(start + timedelta(days=1))


def test_日期配对与股票池严格区分():
    rows = [
        {"cross_section": f"2026-10-{i:02}", "rank_ic": 0, "observation_count": i}
        for i in range(1, 29)
    ]
    result = summarize_factor({
        "state": "available", "sample_profile": "sampled",
        "scope": {"object_type": "stock", "symbols": ["A", "B", "A"], "market_wide": False},
        "evaluation": {
            "horizon": 20, "rank_ic": 0, "paired_count": 406, "ic_series": rows,
            "charts": {"latest_pair_date": "2026-10-29"},
        },
    })
    assert result.pool_count == 2 and result.pool_preview == ["A", "B"]
    assert str(result.first_ic_date) == "2026-10-01"
    assert str(result.latest_pair_date) == "2026-10-29"
    assert [d.day for d in result.rank_dates] == result.rank_counts == list(range(5, 29))


@pytest.mark.parametrize(
    "finish", ["expanded", "limited", "failed", "pending", "insufficient", "denied"],
)
def test_先缓存样本再独立扩充并重新检查授权(monkeypatch, finish):
    user = SimpleNamespace(id="abc", roles=[SimpleNamespace(code="viewer")], is_active=True)
    db = MagicMock()
    db.get.return_value = user
    monkeypatch.setattr(daily, "SessionLocal", lambda: nullcontext(db))
    monkeypatch.setattr(daily, "refresh_lock", lambda *_, **__: nullcontext(True))
    monkeypatch.setattr(daily, "get_quant_gateway", MagicMock())
    service = MagicMock()
    monkeypatch.setattr(daily, "InputConfigurations", lambda *_: service)
    cache = MagicMock()
    monkeypatch.setattr(daily, "_cache", lambda: cache)
    args = ("user:abc", "scope", "identity", "bp")
    small = {
        "state": "available", "sample_profile": "sampled",
        "evaluation": {"horizon": 20, "paired_count": 30, "rank_ic": 0.05},
    }
    service.preview_factor.return_value = small
    assert daily.refresh_daily_factor(*args)
    key, raw = cache.set.call_args.args
    first = FactorDailySummary.model_validate_json(raw)
    assert first.expansion == "running" and first.state == "sampled"
    assert service.preview_factor.call_args.kwargs["quick_market"]
    cache.mget.return_value = [raw.encode()]
    monkeypatch.setattr("app.infrastructure.wealth_quant.market_cache._cache", lambda: cache)
    if finish == "failed":
        service.preview_factor.side_effect = RuntimeError("全量计算失败")
    elif finish == "denied":
        service.preview_factor.side_effect = CatalogPermissionDeniedError("范围已变化")
    elif finish == "pending":
        service.preview_factor.return_value = {"state": "pending"}
    elif finish == "insufficient":
        service.preview_factor.return_value = {"state": "available", "evaluation": {"horizon": 20}}
    elif finish == "expanded":
        service.preview_factor.return_value = {
            "state": "available", "sample_profile": "expanded",
            "evaluation": {"horizon": 20, "paired_count": 1000, "rank_ic": -0.02},
        }
    assert not daily.refresh_daily_factor(*args, expand=True)
    assert not service.preview_factor.call_args.kwargs["quick_market"]
    assert service.preview_factor.call_args.kwargs["expected_scope"] == "scope"
    cache.delete.assert_called_once_with(key + ":queued")
    if finish == "denied":
        assert cache.set.call_count == 1
        return
    final = FactorDailySummary.model_validate_json(cache.set.call_args.args[1])
    if finish == "expanded":
        assert final.state == "available" and final.expansion is None and final.paired_count == 1000
    else:
        assert final.state == "sampled" and final.paired_count == 30
        assert final.expansion == ("limited" if finish == "limited" else "retry")


def test_近期均值的原始读数按因子日对齐且不填充缺失收益():
    summary = summarize_factor({"state": "available", "evaluation": {
        "horizon": 20, "paired_count": 100, "rank_ic": 0.1,
        "ic_series": [
            {"cross_section": "2026-10-12", "rank_ic": 0, "ic": -0.1},
            {"cross_section": "2026-10-13", "rank_ic": 0.1, "ic": 0},
            {"cross_section": "2026-10-14", "rank_ic": 0.2},
        ],
        "group_returns": [
            {"sample_date": "2026-10-14", "long_short_return": 0},
            {"sample_date": "2026-10-12", "long_short_return": -0.03},
        ],
    }})
    assert summary.ic_values == [-0.1, 0, None]
    assert summary.spread_values == [-0.03, None, 0]


@pytest.mark.parametrize("kind", ["stock", "etf", "industry_board", "market_board"])
def test_截面评估按对象核验通用指标并保留零值(kind):
    evaluation = {
        "horizon": 20, "mode": "cross_section", "paired_count": 400, "ic_section_count": 50,
        "ic": 0, "rank_ic": 0, "pearson_icir": 0, "rank_icir": 0,
        "ic_positive_ratio": 0, "rank_ic_positive_ratio": 0,
        "monotonicity": 0, "long_short_return": 0, "coverage": {"coverage_rate": 1},
        "rank_ic_interval": [-0.1, 0.1], "comparison_sample": "per_horizon",
        "horizon_comparison": [{"horizon": 5, "rank_ic_q_value": 0.2},
                               {"horizon": 20, "rank_ic_p_value": 0, "rank_ic_q_value": 0.01}],
    }
    report = {"state": "available", "scope": {"object_type": kind}, "evaluation": evaluation}
    summary = summarize_factor(report)
    assert summary.rank_ic_p_value == 0 and summary.rank_ic_q_value == 0.01
    assert summary.rank_ic_interval == [-0.1, 0.1]
    tradable = kind in {"stock", "etf"}
    assert summary.missing_metrics == (["top_bucket_target_turnover"] if tradable else [])
    evaluation.update(economics={"top_bucket_target_turnover": 0}, comparison_sample="common")
    result = summarize_factor(report)
    assert result.missing_metrics == [] and result.rank_ic_q_value is None
    assert result.top_bucket_target_turnover == (0 if tradable else None)
    evaluation["rank_icir"] = None
    assert summarize_factor(report).missing_metrics == ["rank_icir"]


def test_单对象时序只检查相关性与覆盖():
    summary = summarize_factor({"state": "available", "scope": {"object_type": "stock"},
                                "evaluation": {
                                    "mode": "time_series", "horizon": 20,
                                    "paired_count": 50, "ic": 0, "rank_ic": -0.3,
                                    "coverage": {"coverage_rate": 0.9},
                                }})
    assert summary.missing_metrics == []
    assert summary.monotonicity is None and summary.rank_icir is None
