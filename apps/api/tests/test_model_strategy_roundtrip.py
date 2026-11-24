"""比对已验真的策略模型绑定与原生 Runner 使用证据。"""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from app.domain.strategy_runs import StrategyRunInput, validate_strategy_result
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway

EVIDENCE = Path(__file__).resolve().parents[3] / "docs/project/evidence/os-p05-s05"


def test_固定模型运行要求原生预测消费证据(tmp_path):
    application = json.loads((EVIDENCE / "strategy-application.json").read_text())
    run_input = StrategyRunInput.model_validate(
        {key: application[key] for key in ("plan", "snapshot", "snapshot_hash")}
        | {"application_id": application["id"]}
    )
    native = EVIDENCE / "native/strategy"
    receipt = json.loads((native / "receipt.json").read_text())
    result = dict(
        WealthQuantGateway(runtime_root=tmp_path).read_strategy_result(
            receipt["reference"], store_root=native / "store"
        )
    )
    validate_strategy_result(result, run_input)
    assert result["usage"]["prediction_count"] == 1

    for count in (None, 0, True, 2):
        mismatched = deepcopy(result)
        mismatched["usage"]["prediction_count"] = count
        with pytest.raises(ValueError, match="与冻结策略运行不同"):
            validate_strategy_result(mismatched, run_input)
