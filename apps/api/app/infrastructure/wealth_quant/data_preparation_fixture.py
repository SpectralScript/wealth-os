"""S03 合成线报文入口；公共 TuShare 适配器处理字段，不能用于真实行情。"""

import json
import os
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from pathlib import Path


def create_data_preparation_fixture(root: Path, input_json: str) -> dict[str, str]:
    import pyarrow as pa  # type: ignore[import-untyped]
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import RawDataRequest
    from wealth_quant.providers.tushare import TushareProvider, tushare_market_layouts

    from app.infrastructure.wealth_quant.data_preparation import workspace_root

    values = json.loads(input_json)
    selected = workspace_root(root, values["workspace_key"])
    selected.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(selected.parent, 0o700)
    start = date.fromisoformat(values["start"])

    class FixtureToken:
        def resolve(self) -> str:
            return "synthetic-fixture-no-network"

    class FixtureTransport:
        def call(
            self,
            endpoint: str,
            parameters: Mapping[str, object],
            *,
            token: str,
            timeout_seconds: float,
        ) -> pa.Table:
            if endpoint != "daily":
                raise AssertionError("合成来源只允许日行情线报文。")
            return pa.Table.from_pylist(
                [
                    {
                        "ts_code": parameters["ts_code"],
                        "trade_date": (start + timedelta(days=i)).strftime("%Y%m%d"),
                        "open": 10.0,
                        "high": 12.0,
                        "low": 9.0,
                        "close": 11.0 + i / 10,
                        "pre_close": 10.0,
                        "vol": 2.0,
                        "amount": 3.0,
                    }
                    for i in range(min(3, (date.fromisoformat(values["end"]) - start).days))
                ]
            )

    provider = TushareProvider(
        token=FixtureToken(),
        layouts=tushare_market_layouts(),
        transport=FixtureTransport(),
        clock=lambda: datetime(2026, 10, 20, 8, tzinfo=UTC),
    )
    with open_workspace(
        WorkspaceConfig(
            root=selected,
            raw_maximum_age=None,
            environment={"fixture": "os-p02-s03-synthetic-wire-v1"},
        ),
        providers={"tushare": provider},
    ) as opened:
        plan = opened.raw.prepare(
            RawDataRequest(
                "daily_prices", tuple(values["symbols"]), start, date.fromisoformat(values["end"])
            )
        )
        opened.raw.read_plan(plan.plan_id)
    return {
        "workspace_key": values["workspace_key"],
        "plan_id": str(plan.plan_id),
        "fixture": "synthetic_tushare_wire",
        "root": str(selected),
    }
