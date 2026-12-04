"""S02 公共固定表评估的两种周期与绑定拒绝。"""

import json
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pyarrow as pa
import pytest
from pydantic import ValidationError
from wealth_quant import WorkspaceConfig, open_workspace
from wealth_quant.data import DataVersionId, RawDataRequest
from wealth_quant.features.diagnostics.factors import Factor, get
from wealth_quant.providers.tushare import (
    TushareProvider,
    tushare_market_layouts,
    tushare_source_fact_layouts,
)

from app.api.schemas.input_configuration import FactorEvaluationCreate
from app.application.quant_gateway import (
    QuantFactorEvaluationRequest,
    QuantFactorNoSamplesError,
    QuantGatewayArtifactError,
)
from app.domain.dataset_readiness import freeze_check_input, freeze_policy
from app.domain.factor_execution import freeze_factor_input, validate_factor_result
from app.domain.risk_execution import canonical
from app.infrastructure.wealth_quant import WealthQuantGateway, market_cache

SYMBOLS = ("000001.SZ", "600000.SH")
FIRST = date(2026, 9, 1)
LAST = FIRST + timedelta(days=9)
KNOWN = datetime(2026, 9, 21, tzinfo=UTC)
HASH = "sha256:" + "a" * 64
WORKSPACE_KEY = "b" * 64


class Token:
    def resolve(self):
        return "synthetic-no-network"


class SyntheticQuotes:
    def call(self, endpoint, parameters, **_kwargs):
        if endpoint == "trade_cal":
            start = datetime.strptime(parameters["start_date"], "%Y%m%d").date()
            end = datetime.strptime(parameters["end_date"], "%Y%m%d").date()
            return pa.Table.from_pylist(
                [
                    {
                        "exchange": "SSE",
                        "cal_date": f"{day:%Y%m%d}",
                        "is_open": 1,
                        "pretrade_date": None,
                    }
                    for day in (start + timedelta(days=i) for i in range((end - start).days + 1))
                ]
            )
        symbol = parameters["ts_code"]
        stock = SYMBOLS.index(symbol)
        rows = []
        for i in range(9):
            data = {
                "daily": {
                    "open": 10.0,
                    "high": 16.0,
                    "low": 9.0,
                    "close": 10.0 + i * (0.1 + 0.2 * stock),
                    "pre_close": 10.0,
                    "vol": 2.0,
                    "amount": 3.0,
                },
                "daily_basic": {"pb": 1.0 + stock},
                "adj_factor": {"adj_factor": 1.0},
            }
            rows.append(
                {
                    "ts_code": symbol,
                    "trade_date": f"{FIRST + timedelta(days=i):%Y%m%d}",
                    **data[endpoint],
                }
            )
        return pa.Table.from_pylist(rows)


@pytest.fixture(scope="module")
def fixed_store(tmp_path_factory):
    root = tmp_path_factory.mktemp("factor-evaluation")
    selected = root / "datasets" / WORKSPACE_KEY
    provider = TushareProvider(
        token=Token(),
        layouts=(
            *tushare_market_layouts(),
            *(
                layout
                for layout in tushare_source_fact_layouts()
                if layout.data_name == "daily_indicators"
            ),
        ),
        transport=SyntheticQuotes(),
        clock=lambda: KNOWN,
    )
    with open_workspace(
        WorkspaceConfig(root=selected, raw_maximum_age=None), providers={"tushare": provider}
    ) as workspace:
        bindings = []
        for name, entities in (
            ("daily_prices", SYMBOLS),
            ("daily_indicators", SYMBOLS),
            ("adjustment_factors", SYMBOLS),
            ("trading_calendar", ("SSE",)),
        ):
            start, end = (
                (FIRST - timedelta(days=45), KNOWN.date() + timedelta(days=1))
                if name == "trading_calendar"
                else (FIRST, LAST)
            )
            plan = workspace.raw.prepare(RawDataRequest(name, entities, start, end))
            version = workspace.data.publish_raw_plan(plan).version
            bindings.append(
                {
                    "data_name": name,
                    "plan_id": str(plan.plan_id),
                    "version_id": str(version.version_id),
                }
            )
    return root, selected, bindings


@pytest.mark.parametrize("horizon", [1, 5])
def test固定周期与公共评估逐项一致(fixed_store, horizon, monkeypatch):
    root, selected, bindings = fixed_store
    gateway = WealthQuantGateway(runtime_root=root)
    definitions = gateway.describe_input_definitions()
    label = f"forward_adjusted_return_{horizon}d"
    factor = "book_to_price"
    versions = {item["data_name"]: DataVersionId(item["version_id"]) for item in bindings}
    with open_workspace(WorkspaceConfig(root=selected, data_versions=versions)) as workspace:
        dataset = workspace.datasets.create(
            f"evaluate_{horizon}",
            symbols=SYMBOLS,
            start=FIRST,
            end=LAST,
            universe="explicit",
            features=(factor,),
            labels=(label,),
            as_of=KNOWN,
        )
        fixed = dataset.select(start=FIRST + timedelta(days=1), end=FIRST + timedelta(days=3))
        incomplete = dataset.select(start=LAST - timedelta(days=1))
        direct = get(factor).evaluate(
            fixed.table(label=label),
            horizons=(horizon,),
            return_columns={horizon: label},
            groups=2,
            direction=-1,
        )
    snapshot = {
        "contract": "wealth-os.input-configuration/v3",
        "source_identity": definitions.source_identity,
        "history_mode": "current_restated",
        "input_bindings": bindings,
        "definitions": [asdict(item) for item in definitions.items if item.name in (factor, label)],
        "selection": {
            "symbols": list(SYMBOLS),
            "features": [factor],
            "labels": [label],
            "start": fixed.start.isoformat(),
            "end": fixed.end.isoformat(),
            "universe": "explicit",
        },
        "readiness_policy": freeze_policy(
            "standard", dict(definitions.readiness_policies["standard"])
        ),
    }

    def freeze(source, configuration):
        check = freeze_check_input(
            "configuration", HASH, configuration, str(source.dataset_id), WORKSPACE_KEY
        )
        return freeze_factor_input(
            check,
            snapshot_id=str(source.manifest.snapshot_id),
            factor=factor,
            horizon=horizon,
            direction=-1,
        )

    cache = {}
    evaluations = []
    evaluate = Factor.evaluate

    def compute(self, *args, **kwargs):
        evaluations.append(self)
        return evaluate(self, *args, **kwargs)

    monkeypatch.setattr(
        market_cache,
        "_cache",
        lambda: SimpleNamespace(
            get=cache.get, set=lambda key, value, **_kwargs: cache.__setitem__(key, value)
        ),
    )
    monkeypatch.setattr(market_cache, "refresh_lock", lambda *_args, **_kwargs: nullcontext(True))
    monkeypatch.setattr(Factor, "evaluate", compute)
    text = freeze(fixed, snapshot)
    actual = dict(gateway.evaluate_factor(QuantFactorEvaluationRequest(text)))
    assert dict(gateway.evaluate_factor(QuantFactorEvaluationRequest(text))) == actual
    assert len(evaluations) == 1
    validate_factor_result(actual, json.loads(text))
    assert actual["library_input_hash"] == str(direct.input_hash)
    assert actual["summary"] == direct.summary().to_pylist()[0]
    assert actual["summary"]["paired_count"] == 4
    assert actual["ic_series"] == [point.to_canonical_value() for point in direct.ic_series]
    assert actual["group_series"] == [
        {
            "cross_section": point.cross_section,
            "horizon": point.horizon,
            "returns_by_group": {
                str(group): value for group, value in point.returns_by_group.items()
            },
            "long_short_return": point.long_short_return,
        }
        for point in direct.group_series
    ]
    invalid = deepcopy(actual)
    del invalid["group_series"][0]["returns_by_group"]["2"]
    with pytest.raises(ValueError, match="分组收益截面缺少"):
        validate_factor_result(invalid, json.loads(text))
    invalid = deepcopy(actual)
    invalid["group_series"][0]["horizon"] = 5 if horizon == 1 else 1
    with pytest.raises(ValueError, match="收益周期"):
        validate_factor_result(invalid, json.loads(text))
    invalid = deepcopy(actual)
    invalid["group_series"][1]["cross_section"] = invalid["group_series"][0]["cross_section"]
    with pytest.raises(ValueError, match="日期重复"):
        validate_factor_result(invalid, json.loads(text))
    invalid = deepcopy(actual)
    invalid["summary"]["long_short_return"] = None
    with pytest.raises(ValueError, match="截面数不同"):
        validate_factor_result(invalid, json.loads(text))
    missing_groups = deepcopy(actual)
    missing_groups["group_series"] = []
    missing_groups["summary"].update(
        group_section_count=0,
        long_short_return=None,
        monotonicity_section_count=0,
        monotonicity=None,
    )
    validate_factor_result(missing_groups, json.loads(text))
    invalid = deepcopy(actual)
    invalid["ic_series"][0]["horizon"] = 5 if horizon == 1 else 1
    with pytest.raises(ValueError, match="周期"):
        validate_factor_result(invalid, json.loads(text))
    invalid = deepcopy(actual)
    invalid["ic_series"][0]["cross_section"] = fixed.end.isoformat()
    with pytest.raises(ValueError, match="冻结区间"):
        validate_factor_result(invalid, json.loads(text))
    invalid = deepcopy(actual)
    invalid["excluded_sections"][invalid["ic_series"][0]["cross_section"]] = "重复排除"
    with pytest.raises(ValueError, match="冲突"):
        validate_factor_result(invalid, json.loads(text))
    forged = deepcopy(snapshot)
    forged["input_bindings"][0]["version_id"] = HASH
    with pytest.raises(QuantGatewayArtifactError, match="来源版本"):
        gateway.evaluate_factor(QuantFactorEvaluationRequest(freeze(fixed, forged)))
    changed = deepcopy(snapshot)
    changed["selection"]["start"] = incomplete.start.isoformat()
    changed["selection"]["end"] = incomplete.end.isoformat()
    with pytest.raises(QuantFactorNoSamplesError):
        gateway.evaluate_factor(QuantFactorEvaluationRequest(freeze(incomplete, changed)))
    reference = gateway.save_factor_result(
        actual, store_root=root / "results", created_at=KNOWN, metadata={}
    )
    assert reference["kind"] == "diagnostics"
    assert gateway.read_factor_result(reference, store_root=root / "results") == actual
    with pytest.raises(QuantGatewayArtifactError):
        gateway.read_risk_result(reference, store_root=root / "results")
    modified = json.loads(canonical(actual))
    modified["input"]["source_identity"] = HASH
    with pytest.raises(ValueError, match="冻结输入"):
        validate_factor_result(modified, json.loads(text))


@pytest.mark.parametrize(
    "fields", [{"horizon": 2}, {"horizon": True}, {"direction": 0}, {"dataset_id": "forged"}]
)
def test请求拒绝非法周期和外部身份注入(fields):
    with pytest.raises(ValidationError):
        FactorEvaluationCreate.model_validate({"factor": "book_to_price", "horizon": 1, **fields})
