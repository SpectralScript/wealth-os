"""旧 OS01 的 a6 PIT 工作流已退役；S10 验证它不会被当前源码静默重解释。"""

import pytest

from app.application.quant_gateway import QuantGatewayIncompatibleError
from app.infrastructure.wealth_quant import WealthQuantGateway


def test_retired_pit_workflow_cannot_create_new_technical_results(tmp_path):
    root = tmp_path / "runtime"
    with pytest.raises(QuantGatewayIncompatibleError, match="run_pit_signal_backtest 未准入"):
        WealthQuantGateway(runtime_root=root).run_pit_signal_backtest(None)
    assert not root.exists()
