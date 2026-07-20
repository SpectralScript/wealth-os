from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from app.backtesting.python_runner import (
    PythonDailyBar,
    PythonDataDependency,
    PythonResearchSnapshot,
)
from app.jobs.types import JobType
from app.models import JobRun
from app.research.qlib_workflow import (
    FEATURE_DEFINITIONS,
    build_native_model,
    build_qlib_dataset_frame,
    execute_native_qlib_workflow,
    run_qlib_workflow_from_snapshot,
)
from app.schemas.backtest import QlibWorkflowCreateRequest
from app.services.research_quality import evaluate_research_quality
from app.services.run_artifacts import build_result_artifact_payloads


def test_qlib_request_is_allowlisted_and_requires_purged_segments() -> None:
    payload = qlib_request_payload()

    request = QlibWorkflowCreateRequest.model_validate(payload)

    assert request.model_parameters == {
        "alpha": 1.0,
        "fit_intercept": False,
    }
    with pytest.raises(ValidationError, match="不支持参数"):
        QlibWorkflowCreateRequest.model_validate(
            {
                **payload,
                "model_parameters": {
                    "module_path": "malicious.module",
                },
            }
        )
    with pytest.raises(ValidationError, match="不能小于"):
        QlibWorkflowCreateRequest.model_validate(
            {
                **payload,
                "label_horizon_sessions": 5,
                "purge_sessions": 1,
            }
        )
    with pytest.raises(ValidationError, match="严格递增"):
        QlibWorkflowCreateRequest.model_validate(
            {
                **payload,
                "valid": payload["train"],
            }
        )


def test_frozen_bars_build_native_qlib_dataset_contract() -> None:
    request = QlibWorkflowCreateRequest.model_validate(qlib_request_payload())
    snapshot = qlib_snapshot()

    frame = build_qlib_dataset_frame(snapshot=snapshot, request=request)

    assert frame.index.names == ["datetime", "instrument"]
    assert list(frame["feature"].columns) == [item["code"] for item in FEATURE_DEFINITIONS]
    assert list(frame["label"].columns) == ["future_close_return"]
    assert np.isfinite(frame["feature"].to_numpy()).all()
    assert set(frame.index.get_level_values("instrument")) == {
        "600000.SS",
        "000001.SZ",
        "600036.SS",
    }
    per_date_mean = frame["feature"]["return_1"].groupby(level="datetime").mean().abs()
    assert float(per_date_mean.max()) < 1e-10


def test_qlib_workflow_normalizes_predictions_and_persists_auditable_artifacts() -> None:
    request = QlibWorkflowCreateRequest.model_validate(qlib_request_payload())
    snapshot = qlib_snapshot()

    result = run_qlib_workflow_from_snapshot(
        request=request,
        snapshot=snapshot,
        executor=fake_native_executor,
    )

    assert result["contract"] == "wealthquant.qlib-native-workflow.v1"
    assert result["engine"] == "microsoft_qlib_native_v0.9.7"
    assert result["promotion_eligible"] is False
    assert result["metrics"]["prediction_count"] > 0
    assert result["metrics"]["prediction_symbol_count"] == 3
    assert result["qlib_recorder"]["qlib_version"] == "0.9.7"
    assert result["model_state"]["format"] == ("wealthquant.qlib-linear-model-state.v1")
    assert all(
        record["values"]["forward_return_status"] == "pending_system_recalculation"
        for record in result["records"]
    )
    exposures = pd.DataFrame(
        [
            {
                "date": record["trade_date"],
                "exposure": record["values"]["exposure"],
            }
            for record in result["records"]
        ]
    )
    assert float(exposures.groupby("date")["exposure"].mean().abs().max()) < 1e-10

    artifacts = build_result_artifact_payloads(
        JobType.QLIB_WORKFLOW.value,
        result,
    )
    assert {
        "result",
        "records",
        "factor_exposures",
        "qlib_workflow",
        "qlib_predictions",
        "qlib_recorder",
        "qlib_model",
    } <= {artifact.kind for artifact in artifacts}

    job = JobRun(
        owner_user_id="owner",
        job_type=JobType.QLIB_WORKFLOW.value,
        queue="research",
        status="succeeded",
        payload=request.model_dump(mode="json"),
        input_hash="a" * 64,
        max_attempts=1,
    )
    quality = evaluate_research_quality(job, result)

    assert quality.status == "review"
    assert quality.policy_version == ("personal-medium-low-frequency-qlib-native-v1")
    assert quality.policy_snapshot["rules"]["promotion_eligible"] is False


def test_native_model_factories_receive_only_normalized_parameters() -> None:
    ridge_request = QlibWorkflowCreateRequest.model_validate(qlib_request_payload())
    captured: dict[str, Any] = {}

    def ridge_factory(**kwargs: Any) -> object:
        captured.update(kwargs)
        return object()

    model = build_native_model(
        request=ridge_request,
        linear_model_factory=ridge_factory,
        lightgbm_model_factory=lambda **_kwargs: object(),
    )

    assert model is not None
    assert captured == {
        "estimator": "ridge",
        "alpha": 1.0,
        "fit_intercept": False,
    }


def test_native_qlib_097_executes_dataset_recorder_and_signal_record() -> None:
    qlib = pytest.importorskip("qlib")
    request = QlibWorkflowCreateRequest.model_validate(qlib_request_payload())
    frame = build_qlib_dataset_frame(
        snapshot=qlib_snapshot(),
        request=request,
    )

    result = execute_native_qlib_workflow(
        frame=frame,
        request=request,
    )

    assert qlib.__version__ == "0.9.7"
    assert result["predictions"]
    assert result["recorder"]["status"] == "finished"
    assert result["recorder"]["qlib_version"] == "0.9.7"
    assert {
        "DatasetH",
        "LinearModel",
        "QlibRecorder",
        "SignalRecord",
    } <= set(result["recorder"]["workflow_components"])
    assert result["model_state"]["format"] == ("wealthquant.qlib-linear-model-state.v1")


def fake_native_executor(
    *,
    frame: pd.DataFrame,
    request: QlibWorkflowCreateRequest,
) -> dict[str, Any]:
    test_frame = frame.loc[
        pd.IndexSlice[
            pd.Timestamp(request.test.start_date) : pd.Timestamp(request.test.end_date),
            :,
        ],
        :,
    ]
    predictions = [
        {
            "datetime": pd.Timestamp(index[0]).date().isoformat(),
            "instrument": str(index[1]),
            "score": float(row[("feature", "return_20")]),
        }
        for index, row in test_frame.iterrows()
    ]
    return {
        "predictions": predictions,
        "metrics": {"source": "fixture"},
        "recorder": {
            "experiment_id": "experiment-1",
            "recorder_id": "recorder-1",
            "status": "finished",
            "artifacts": ["params.pkl", "pred.pkl", "label.pkl"],
            "qlib_version": "0.9.7",
        },
        "model_state": {
            "format": "wealthquant.qlib-linear-model-state.v1",
            "feature_names": [item["code"] for item in FEATURE_DEFINITIONS],
            "coefficients": [0.0] * len(FEATURE_DEFINITIONS),
            "intercept": 0.0,
        },
    }


def qlib_request_payload() -> dict[str, Any]:
    return {
        "name": "Qlib Ridge 因子研究",
        "market": "CN",
        "symbols": ["600000.SS", "000001.SZ", "600036.SS"],
        "start_date": "2025-01-01",
        "end_date": "2025-08-28",
        "train": {
            "start_date": "2025-01-21",
            "end_date": "2025-04-20",
        },
        "valid": {
            "start_date": "2025-04-26",
            "end_date": "2025-06-05",
        },
        "test": {
            "start_date": "2025-06-11",
            "end_date": "2025-08-20",
        },
        "model": "linear_ridge",
        "model_parameters": {},
        "feature_set": "wealthquant_price_volume_v1",
        "label_horizon_sessions": 1,
        "purge_sessions": 3,
        "seed": 42,
        "data_items": ["cn_a_daily_bars"],
    }


def qlib_snapshot() -> PythonResearchSnapshot:
    symbols = ["600000.SS", "000001.SZ", "600036.SS"]
    instrument_ids = {
        symbol: f"instrument-{index}" for index, symbol in enumerate(symbols, start=1)
    }
    bars_by_symbol: dict[str, list[PythonDailyBar]] = {}
    for symbol_index, symbol in enumerate(symbols, start=1):
        rows: list[PythonDailyBar] = []
        for day_index in range(240):
            trade_date = date(2025, 1, 1) + timedelta(days=day_index)
            trend = Decimal(day_index) * Decimal(f"{0.004 * symbol_index:.6f}")
            cycle = Decimal((day_index % (4 + symbol_index)) - 2) * Decimal("0.01")
            close = Decimal(8 + symbol_index) + trend + cycle
            rows.append(
                PythonDailyBar(
                    instrument_id=instrument_ids[symbol],
                    trade_date=trade_date,
                    open=close - Decimal("0.01"),
                    high=close + Decimal("0.05"),
                    low=close - Decimal("0.05"),
                    close=close,
                    volume=100_000 + day_index * 100 + symbol_index * 1_000,
                    amount=close * Decimal(100_000 + day_index * 100 + symbol_index * 1_000),
                )
            )
        bars_by_symbol[symbol] = rows
    return PythonResearchSnapshot(
        bars_by_symbol=bars_by_symbol,
        data_item_records={},
        data_dependencies=[
            PythonDataDependency(
                data_item_code="cn_a_daily_bars",
                status="ready",
                record_count=720,
                latest_observed_at="2025-08-28",
                coverage={
                    "by_symbol": {symbol: 240 for symbol in symbols},
                    "missing_symbols": [],
                },
                message="A 股日 K 数据覆盖当前 Qlib 研究标的。",
            )
        ],
        instrument_ids_by_symbol=instrument_ids,
    )
