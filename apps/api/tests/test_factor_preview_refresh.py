from contextlib import nullcontext
from datetime import date, datetime, timedelta
from types import SimpleNamespace

from app.application.source_control_contracts import CatalogPrincipal
from app.core.canonical import stable_hash
from app.core.time import CHINA_TZ
from app.infrastructure.wealth_quant import factor_preview_refresh as refresh
from app.infrastructure.wealth_quant import factor_publications as studies


def test评估按查看对象单独调度且执行前复核账号授权(monkeypatch):
    from app.workers.celery_app import celery_app

    class Cache:
        def __init__(self):
            self.values = {}
            self.due = {}

        def pipeline(self, **_):
            return nullcontext(self)

        def execute(self):
            return None

        def sadd(self, *_):
            return None

        def expire(self, *_):
            return None

        def set(self, key, value, *, nx=False, **_):
            if nx and key in self.values:
                return False
            self.values[key] = value
            return True

        def get(self, key):
            return self.values.get(key)

        def exists(self, key):
            return key in self.values

        def delete(self, *keys):
            for key in keys:
                self.values.pop(key, None)

        def zadd(self, _queue, keys, *, nx=False, xx=False, **_):
            for key, value in keys.items():
                if (not nx or key not in self.due) and (not xx or key in self.due):
                    self.due[key] = value

        def zrangebyscore(self, _queue, lower, upper, **_):
            return [key.encode() for key, value in self.due.items() if lower <= value <= upper]

        def zrem(self, _queue, key):
            self.due.pop(key, None)

    cache = Cache()
    calls, jobs = [], []
    held_locks = set()
    accounts = {
        "active": SimpleNamespace(is_active=True, roles=[SimpleNamespace(code="viewer")]),
        "disabled": SimpleNamespace(is_active=False, roles=[SimpleNamespace(code="viewer")]),
    }

    def evaluate(*args, **kwargs):
        calls.append((args, kwargs))
        if kwargs["object_type"] == "etf":
            raise RuntimeError("模拟计算暂不可用")
        return {
            "state": "available",
            "sample_profile": "sampled" if kwargs.get("quick_market") else "expanded",
        }

    def enqueue(_task, *, kwargs, **_options):
        jobs.append(kwargs)

    monkeypatch.setattr(celery_app, "send_task", enqueue)
    monkeypatch.setattr(refresh, "_cache", lambda: cache)
    monkeypatch.setattr(
        refresh, "refresh_lock", lambda key, **_: nullcontext(key not in held_locks),
    )
    monkeypatch.setattr(
        refresh,
        "SessionLocal",
        lambda: nullcontext(SimpleNamespace(get=lambda _model, key: accounts.get(key))),
    )
    monkeypatch.setattr(refresh, "get_quant_gateway", lambda: None)
    monkeypatch.setattr(refresh, "InputConfigurations", lambda *_: SimpleNamespace(
        preview_factor=evaluate,
    ))
    started = datetime(2026, 12, 4, 19, tzinfo=CHINA_TZ)
    monkeypatch.setattr(refresh, "now_china", lambda: started)
    active = CatalogPrincipal("user:active", frozenset({"researcher"}))
    assert refresh.remember_factor_preview(active, "factor", schedule=True)
    request_key = jobs[0]["request_key"]
    full_job = refresh._job_key(request_key, False)
    held_locks.update((request_key, full_job))
    cache.set(f"{request_key}:sample-attempted", "1")
    cache.set(f"{full_job}:failed", "1")

    for _ in range(3):
        assert refresh.remember_factor_preview(active, "factor", schedule=True, quick=True)
    assert len(jobs) == 2
    assert jobs[0]["quick"] is False
    assert jobs[1] == {"request_key": request_key, "quick": True}
    refresh.refresh_factor_previews(**jobs[1])
    assert len(calls) == 1
    assert len(jobs) == 2
    held_locks.clear()
    refresh.refresh_factor_previews(**jobs[0])
    assert not cache.exists(full_job)
    assert calls == [
        (
            (CatalogPrincipal("user:active", frozenset({"viewer"})), "factor"),
            {"object_type": None, "expanded": expanded,
             "quick_market": not expanded},
        )
        for expanded in (False, True)
    ]

    disabled = CatalogPrincipal("user:disabled", frozenset({"viewer"}))
    assert refresh.remember_factor_preview(disabled, "factor", schedule=True, quick=True)
    refresh.refresh_factor_previews(**jobs[-1])
    assert len(calls) == 2

    assert refresh.remember_factor_preview(active, "sample-first", schedule=True, quick=True)
    sample_job = jobs[-1]
    refresh.refresh_factor_previews(**sample_job)
    assert jobs[-1] == {"request_key": sample_job["request_key"], "quick": False}
    sample_marker = refresh._job_key(sample_job["request_key"], True)
    assert not cache.exists(sample_marker)
    cache.set(f"{sample_marker}:refresh", "1")
    job_count = len(jobs)
    assert refresh.remember_factor_preview(active, "sample-first", schedule=True, quick=True)
    assert len(jobs) == job_count
    cache.delete(f"{sample_marker}:refresh")
    assert refresh.remember_factor_preview(active, "sample-first", schedule=True, quick=True)
    assert len(jobs) == job_count + 1 and jobs[-1] == sample_job

    assert refresh.remember_factor_preview(active, "waiting", schedule=True, quick=True)
    monkeypatch.setattr(refresh, "now_china", lambda: started + timedelta(minutes=2))
    assert not refresh.remember_factor_preview(active, "waiting", schedule=True, quick=True)
    assert not refresh.remember_factor_preview(active, "waiting", schedule=True, quick=True)

    assert refresh.remember_factor_preview(
        active, "factor", object_type="etf", schedule=True, quick=True,
    )
    refresh.refresh_factor_previews(**jobs[-1])
    assert not refresh.remember_factor_preview(
        active, "factor", object_type="etf", schedule=True, quick=True,
    )


def test新标准输入到位同一天自动替换评估缓存(monkeypatch, tmp_path):
    import wealth_quant
    import wealth_quant.workspace

    entries = {}
    calculations = []

    def cached(operation, inputs, _schema, calculate, **_):
        identity = stable_hash((operation, inputs))
        if identity not in entries:
            entries[identity] = calculate()
        return entries[identity]

    def evaluate(_workspace, _factor, versions, **_):
        calculations.append(versions)
        return {"state": "available", "rows": [], "label": len(versions)}

    monkeypatch.setattr(studies, "cached_projection", cached)
    monkeypatch.setattr(
        studies, "read_cached_projection", lambda op, key, _: entries.get(stable_hash((op, key)))
    )
    monkeypatch.setattr(studies, "now_china", lambda: datetime(2026, 12, 4, 19, tzinfo=CHINA_TZ))
    monkeypatch.setattr(wealth_quant, "open_workspace", lambda *_args, **_kwargs: nullcontext(None))
    monkeypatch.setattr(wealth_quant.workspace, "preview_factor_study", evaluate)
    args = {
        "workspace_key": "",
        "bounds": (date(2026, 1, 1), date(2026, 12, 5)),
        "authorized_symbols": ("000001.SZ",),
        "execution_identity": "fixture",
    }
    first, next_version = (f"sha256:{digit * 64}" for digit in ("1", "2"))
    assert studies.preview(tmp_path, "factor", allowed_versions=(first,), **args)["label"] == 1
    assert studies.preview(tmp_path, "factor", allowed_versions=(first,), **args)["label"] == 1
    assert (
        studies.preview(tmp_path, "factor", allowed_versions=(first, next_version), **args)["label"]
        == 2
    )
    assert len(calculations) == 2
    expanded = studies.preview(
        tmp_path, "factor", allowed_versions=(first, next_version), expanded=True, **args
    )
    assert (
        studies.preview(tmp_path, "factor", allowed_versions=(first, next_version), **args)
        == expanded
    )
    assert len(calculations) == 3


def test全市场动态评估在新批次可读后等待研究队列(monkeypatch, tmp_path):
    import wealth_quant
    import wealth_quant.workspace

    reports = {}
    monkeypatch.setattr(studies, "now_china", lambda: datetime(2026, 12, 5, 1, tzinfo=CHINA_TZ))
    monkeypatch.setattr(
        studies,
        "read_cached_projection",
        lambda op, inputs, _: reports.get(stable_hash((op, inputs))),
    )

    def calculate(op, inputs, _, run, **_options):
        result = run()
        reports[stable_hash((op, inputs))] = result
        return result

    monkeypatch.setattr(studies, "cached_projection", calculate)
    monkeypatch.setattr(wealth_quant, "open_workspace", lambda *_args, **_kwargs: nullcontext(None))
    calls = []

    def evaluate(*args, **kwargs):
        calls.append(kwargs)
        return {
            "state": "available",
            "sample_profile": "sampled" if kwargs.get("quick") else "expanded",
            "rows": [],
            "scope": {"horizon": 20},
            "evaluation": {"horizon": 20, "paired_count": 48},
            "horizon_evaluations": {
                20: {"horizon": 20, "paired_count": 48},
                60: {"horizon": 60, "paired_count": 11},
            },
        }

    monkeypatch.setattr(wealth_quant.workspace, "preview_factor_study", evaluate)
    closed = date(2026, 12, 4)
    args = {
        "workspace_key": "",
        "bounds": (closed - timedelta(days=540), closed + timedelta(days=1)),
        "authorized_symbols": (),
        "object_type": "etf",
        "closed_through": closed,
    }
    first, second = (f"sha256:{digit * 64}" for digit in ("1", "2"))
    assert (
        studies.preview(tmp_path, "factor", allowed_versions=(first,), defer_market=True, **args)[
            "state"
        ]
        == "pending"
    )
    assert not reports
    sampled = studies.preview(
        tmp_path, "factor", allowed_versions=(first,), quick_market=True, **args,
    )
    assert sampled["sample_profile"] == "sampled"
    assert studies.preview(
        tmp_path, "factor", allowed_versions=(first,), defer_market=True, **args
    )["sample_profile"] == "sampled"
    studies.preview(tmp_path, "factor", allowed_versions=(first,), **args)
    assert studies.preview(
        tmp_path, "factor", allowed_versions=(first,), defer_market=True, **args
    )["sample_profile"] == "expanded"
    assert (
        studies.preview(tmp_path, "factor", allowed_versions=(first,), defer_market=True, **args)[
            "state"
        ]
        == "available"
    )
    assert (
        studies.preview(tmp_path, "factor", allowed_versions=(second,), defer_market=True, **args)[
            "state"
        ]
        == "pending"
    )

    long = studies.preview(
        tmp_path, "factor", allowed_versions=(first,), defer_market=True, horizon=60, **args
    )
    assert long["evaluation"] == {"horizon": 60, "paired_count": 11}
    assert long["scope"]["horizon"] == 60
    assert "horizon_evaluations" not in long
    assert len(calls) == 2 and calls[0]["quick"] is True
    assert calls[0]["bounds"] == (closed - timedelta(days=149), closed + timedelta(days=1))
    assert calls[1]["bounds"] == args["bounds"]
    assert all(call["prepare_all_horizons"] and "horizon" not in call for call in calls)


def test_全市场超出合并上限只使用独立样本缓存(monkeypatch, tmp_path):
    import pytest
    import wealth_quant
    import wealth_quant.workspace

    monkeypatch.setattr(wealth_quant, "open_workspace", lambda *_args, **_kwargs: nullcontext(None))
    keys = []

    def cache(operation, _inputs, _schema, run, **_options):
        keys.append(operation)
        return run()

    def evaluate(*args, **kwargs):
        if not kwargs.get("quick"):
            raise ValueError("标准数据合并结果超过 maximum_bytes。")
        return {"state": "available", "rows": [], "sample_profile": "sampled"}

    monkeypatch.setattr(studies, "cached_projection", cache)
    monkeypatch.setattr(wealth_quant.workspace, "preview_factor_study", evaluate)
    params = {
        "workspace_key": "", "bounds": None, "authorized_symbols": (),
        "closed_through": date(2026, 12, 11), "allowed_versions": ("sha256:" + "1" * 64,),
    }
    assert studies.preview(tmp_path, "factor", **params)["sample_profile"] == "sampled"
    assert len(keys) == 2 and keys[0] != keys[1]

    def fail(*args, **kwargs):
        raise ValueError("标准输入校验失败")

    monkeypatch.setattr(wealth_quant.workspace, "preview_factor_study", fail)
    with pytest.raises(ValueError, match="标准输入校验失败"):
        studies.preview(tmp_path, "factor", **params)
    assert len(keys) == 3
