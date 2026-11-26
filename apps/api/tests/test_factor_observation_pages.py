"""固定因子扩展范围、续页身份及覆盖汇总恢复。"""

from datetime import date
from types import SimpleNamespace

import pytest
from wealth_quant.datasets import DatasetCursor

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.dataset_readiness import freeze_policy
from app.domain.input_configuration import InputConfigurationRequest
from app.infrastructure.wealth_quant.factor_page_state import (
    decode_cursor,
    encode_cursor,
    publish_coverage,
    read_coverage,
)


def test旧配置仍限制单月而年度和单日截面分别限界():
    year = {"symbols": ("000001.SZ",), "start": date(2024, 1, 1), "end": date(2025, 1, 1)}
    with pytest.raises(ValueError, match="31"):
        InputConfigurationRequest("scope", "ref", **year)
    InputConfigurationRequest("scope", "ref", observation_profile="history", **year)
    cross = {
        "symbols": tuple(f"{100000 + index:06d}.SZ" for index in range(20)),
        "start": date(2025, 1, 2),
        "end": date(2025, 1, 3),
    }
    InputConfigurationRequest("scope", "ref", observation_profile="cross_section", **cross)
    cross["end"] = date(2025, 1, 4)
    with pytest.raises(ValueError, match="至多 1 天"):
        InputConfigurationRequest("scope", "ref", observation_profile="cross_section", **cross)


def test续页位置绑定到固定Dataset和因子():
    cursor = DatasetCursor("sha256:" + "a" * 64, date(2025, 1, 3), "000001.SZ")
    scope = {"dataset": "source-a", "factor": "kdj_k_9_3_3"}
    encoded = encode_cursor(cursor, scope)
    assert encoded and decode_cursor(encoded, scope) == cursor
    with pytest.raises(QuantGatewayInputError, match="续页位置已失效"):
        decode_cursor(encoded, {**scope, "dataset": "same-name-b"})
    with pytest.raises(QuantGatewayInputError, match="续页位置已失效"):
        decode_cursor(encoded, {**scope, "factor": "kdj_j_9_3_3"})


def test损坏汇总只能从原固定Dataset重新生成(tmp_path):
    policy = freeze_policy(
        "standard",
        {
            "minimum_coverage": 0.8,
            "minimum_eligible_samples_per_year": 1,
            "require_complete_history": False,
        },
    )
    readiness = SimpleNamespace(ready=True, blockers=(), warnings=(), checks=())
    dataset = SimpleNamespace(dataset_id="sha256:" + "a" * 64, readiness=lambda _policy: readiness)
    publish_coverage(tmp_path, dataset, policy)
    expected = read_coverage(tmp_path, dataset.dataset_id, policy["policy_hash"])
    (path,) = tmp_path.glob("factor-coverage-*.json")
    path.write_text("{}")
    with pytest.raises(QuantGatewayArtifactError, match="固定覆盖汇总"):
        read_coverage(tmp_path, dataset.dataset_id, policy["policy_hash"])
    publish_coverage(tmp_path, dataset, policy)
    assert read_coverage(tmp_path, dataset.dataset_id, policy["policy_hash"]) == expected
