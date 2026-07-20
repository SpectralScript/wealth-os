from __future__ import annotations

import math
import tempfile
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any, Protocol, cast
from uuid import uuid4

import numpy as np
import pandas as pd

from app.backtesting.python_runner import PythonResearchSnapshot
from app.schemas.backtest import QlibWorkflowCreateRequest

QLIB_WORKFLOW_CONTRACT = "wealthquant.qlib-native-workflow.v1"
QLIB_ENGINE = "microsoft_qlib_native_v0.9.7"
QLIB_RUNTIME_VERSION = "0.9.7"
FEATURE_SET_VERSION = "wealthquant_price_volume_v1"
FACTOR_RECORD_CONTRACT = "wealthquant.factor-exposure-record.v1"
FEATURE_DEFINITIONS = [
    {
        "code": "return_1",
        "name": "1 日收益",
        "formula": "close / Ref(close, 1) - 1",
    },
    {
        "code": "return_5",
        "name": "5 日收益",
        "formula": "close / Ref(close, 5) - 1",
    },
    {
        "code": "return_20",
        "name": "20 日收益",
        "formula": "close / Ref(close, 20) - 1",
    },
    {
        "code": "ma_gap_5",
        "name": "5 日均线偏离",
        "formula": "close / Mean(close, 5) - 1",
    },
    {
        "code": "ma_gap_20",
        "name": "20 日均线偏离",
        "formula": "close / Mean(close, 20) - 1",
    },
    {
        "code": "volatility_20",
        "name": "20 日波动率",
        "formula": "Std(close / Ref(close, 1) - 1, 20)",
    },
    {
        "code": "intraday_range",
        "name": "日内振幅",
        "formula": "(high - low) / open",
    },
    {
        "code": "volume_surprise_20",
        "name": "20 日成交量意外",
        "formula": "volume / Mean(volume, 20) - 1",
    },
    {
        "code": "liquidity_20",
        "name": "20 日成交额流动性",
        "formula": "Log(1 + Mean(amount, 20))",
    },
]


class QlibWorkflowRuntimeUnavailable(RuntimeError):
    pass


class NativeQlibExecutor(Protocol):
    def __call__(
        self,
        *,
        frame: pd.DataFrame,
        request: QlibWorkflowCreateRequest,
    ) -> dict[str, Any]: ...


def run_qlib_workflow_from_snapshot(
    *,
    request: QlibWorkflowCreateRequest,
    snapshot: PythonResearchSnapshot,
    executor: NativeQlibExecutor | None = None,
) -> dict[str, Any]:
    frame = build_qlib_dataset_frame(snapshot=snapshot, request=request)
    segment_evidence = validate_observed_segments(frame=frame, request=request)
    native_result = (executor or execute_native_qlib_workflow)(
        frame=frame,
        request=request,
    )
    predictions = normalize_predictions(
        native_result.get("predictions"),
        instrument_ids_by_symbol=snapshot.instrument_ids_by_symbol,
        market=request.market,
        model=request.model,
    )
    metrics = build_workflow_metrics(
        frame=frame,
        predictions=predictions,
        segment_evidence=segment_evidence,
        native_metrics=native_result.get("metrics"),
    )
    findings = build_workflow_findings(
        snapshot=snapshot,
        segment_evidence=segment_evidence,
        metrics=metrics,
    )
    return {
        "id": str(uuid4()),
        "name": request.name,
        "status": "completed",
        "engine": QLIB_ENGINE,
        "contract": QLIB_WORKFLOW_CONTRACT,
        "market": request.market,
        "symbols": request.symbols,
        "start_date": request.start_date.isoformat(),
        "end_date": request.end_date.isoformat(),
        "data_items": request.data_items,
        "data_dependencies": [
            {
                "data_item_code": item.data_item_code,
                "status": item.status,
                "record_count": item.record_count,
                "latest_observed_at": item.latest_observed_at,
                "coverage": item.coverage,
                "message": item.message,
            }
            for item in snapshot.data_dependencies
        ],
        "model": request.model,
        "model_parameters": request.model_parameters,
        "feature_set": request.feature_set,
        "feature_definitions": FEATURE_DEFINITIONS,
        "label_definition": {
            "code": "future_close_return",
            "formula": (f"Ref(close, -{request.label_horizon_sessions}) / close - 1"),
            "horizon_sessions": request.label_horizon_sessions,
            "training_source": "frozen_research_daily_bars",
            "evaluation_source": "wealthquant_adjusted_next_session_label",
            "evaluation_overwrite": True,
        },
        "segments": segment_evidence,
        "metrics": metrics,
        "qlib_recorder": native_result.get("recorder", {}),
        "model_state": native_result.get("model_state", {}),
        "records": [
            {"trade_date": item["trade_date"], "values": item["values"]} for item in predictions
        ],
        "findings": findings,
        "promotion_eligible": False,
        "summary": (
            f"Qlib 原生 {request.model} 工作流完成，生成 "
            f"{metrics['prediction_count']} 条测试集因子载荷；"
            "结果仍须由 WealthQuant 质量门禁与人工复核。"
        ),
        "disclosure": (
            "Qlib 仅承担冻结样本上的 DatasetH、Model、Recorder 和 SignalRecord "
            "训练预测；不读取外部 provider_uri，不采用 Qlib 组合回测作为上线证据。"
            "系统会覆盖外部标签并以正式调整因子重算下一交易日收益，"
            "该探索运行本身不能直接晋级交易策略。"
        ),
    }


def build_qlib_dataset_frame(
    *,
    snapshot: PythonResearchSnapshot,
    request: QlibWorkflowCreateRequest,
) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for symbol in request.symbols:
        rows = sorted(
            snapshot.bars_by_symbol.get(symbol, []),
            key=lambda row: row.trade_date,
        )
        if not rows:
            continue
        frame = pd.DataFrame(
            {
                "datetime": [pd.Timestamp(row.trade_date) for row in rows],
                "instrument": symbol,
                "open": [float(row.open) for row in rows],
                "high": [float(row.high) for row in rows],
                "low": [float(row.low) for row in rows],
                "close": [float(row.close) for row in rows],
                "volume": [float(row.volume) for row in rows],
                "amount": [float(row.amount) for row in rows],
            }
        ).set_index(["datetime", "instrument"])
        close = frame["close"].where(frame["close"] > 0)
        open_price = frame["open"].where(frame["open"] > 0)
        volume_mean_20 = frame["volume"].rolling(20, min_periods=20).mean()
        amount_mean_20 = frame["amount"].rolling(20, min_periods=20).mean()
        feature_frame = pd.DataFrame(
            {
                "return_1": close.pct_change(periods=1, fill_method=None),
                "return_5": close.pct_change(periods=5, fill_method=None),
                "return_20": close.pct_change(periods=20, fill_method=None),
                "ma_gap_5": close / close.rolling(5, min_periods=5).mean() - 1,
                "ma_gap_20": close / close.rolling(20, min_periods=20).mean() - 1,
                "volatility_20": close.pct_change(fill_method=None)
                .rolling(20, min_periods=20)
                .std(ddof=0),
                "intraday_range": (frame["high"] - frame["low"]) / open_price,
                "volume_surprise_20": frame["volume"] / volume_mean_20 - 1,
                "liquidity_20": np.log1p(amount_mean_20),
            },
            index=frame.index,
        )
        feature_frame["label"] = close.shift(-request.label_horizon_sessions) / close - 1
        frames.append(feature_frame)
    if not frames:
        raise ValueError("冻结快照没有覆盖任何 Qlib 研究标的。")

    combined = pd.concat(frames).sort_index()
    feature_codes = [item["code"] for item in FEATURE_DEFINITIONS]
    combined = combined.replace([np.inf, -np.inf], np.nan)
    for feature_code in feature_codes:
        combined[feature_code] = (
            combined[feature_code]
            .groupby(
                level="datetime",
                group_keys=False,
            )
            .transform(robust_cross_section_zscore)
        )
    combined = combined.dropna(subset=feature_codes)
    if combined.empty:
        raise ValueError("Qlib 特征预热后没有可用样本，请扩大研究区间。")
    combined.columns = pd.MultiIndex.from_tuples(
        [
            *[("feature", feature_code) for feature_code in feature_codes],
            ("label", "future_close_return"),
        ]
    )
    return combined


def robust_cross_section_zscore(values: pd.Series) -> pd.Series:
    finite = values.replace([np.inf, -np.inf], np.nan)
    median = finite.median()
    absolute_deviation = (finite - median).abs()
    mad = absolute_deviation.median()
    if pd.notna(mad) and float(mad) > 0:
        scale = 1.4826 * float(mad)
        finite = finite.clip(
            lower=float(median) - 3.0 * scale,
            upper=float(median) + 3.0 * scale,
        )
    mean = finite.mean()
    standard_deviation = finite.std(ddof=0)
    if pd.isna(standard_deviation) or float(standard_deviation) <= 1e-12:
        return pd.Series(0.0, index=values.index)
    return (finite - mean) / standard_deviation


def validate_observed_segments(
    *,
    frame: pd.DataFrame,
    request: QlibWorkflowCreateRequest,
) -> dict[str, dict[str, Any]]:
    observed_dates = sorted(
        {cast(pd.Timestamp, value).date() for value in frame.index.get_level_values("datetime")}
    )
    if not observed_dates:
        raise ValueError("Qlib 数据集没有有效交易日。")
    segments: dict[str, dict[str, Any]] = {}
    for name in ("train", "valid", "test"):
        configured = getattr(request, name)
        segment_dates = [
            value
            for value in observed_dates
            if configured.start_date <= value <= configured.end_date
        ]
        row_count = count_rows_between(
            frame,
            start_date=configured.start_date,
            end_date=configured.end_date,
        )
        if not segment_dates or row_count == 0:
            raise ValueError(f"Qlib {name} 分段没有可用样本。")
        segments[name] = {
            "configured_start": configured.start_date.isoformat(),
            "configured_end": configured.end_date.isoformat(),
            "observed_start": segment_dates[0].isoformat(),
            "observed_end": segment_dates[-1].isoformat(),
            "trading_date_count": len(segment_dates),
            "row_count": row_count,
        }
    train_valid_gap = count_dates_strictly_between(
        observed_dates,
        request.train.end_date,
        request.valid.start_date,
    )
    valid_test_gap = count_dates_strictly_between(
        observed_dates,
        request.valid.end_date,
        request.test.start_date,
    )
    if min(train_valid_gap, valid_test_gap) < request.purge_sessions:
        raise ValueError(
            "Qlib 分段之间的实际交易日 purge 间隔不足："
            f"train/valid={train_valid_gap}，valid/test={valid_test_gap}，"
            f"要求至少 {request.purge_sessions}。"
        )
    segments["purge"] = {
        "required_sessions": request.purge_sessions,
        "label_horizon_sessions": request.label_horizon_sessions,
        "train_valid_observed_sessions": train_valid_gap,
        "valid_test_observed_sessions": valid_test_gap,
    }
    return segments


def count_rows_between(
    frame: pd.DataFrame,
    *,
    start_date: date,
    end_date: date,
) -> int:
    datetimes = frame.index.get_level_values("datetime")
    return int(
        ((datetimes >= pd.Timestamp(start_date)) & (datetimes <= pd.Timestamp(end_date))).sum()
    )


def count_dates_strictly_between(
    dates: list[date],
    start_date: date,
    end_date: date,
) -> int:
    return sum(start_date < value < end_date for value in dates)


def execute_native_qlib_workflow(
    *,
    frame: pd.DataFrame,
    request: QlibWorkflowCreateRequest,
) -> dict[str, Any]:
    try:
        import qlib
        from qlib.contrib.model.gbdt import LGBModel
        from qlib.contrib.model.linear import LinearModel
        from qlib.data.dataset import DatasetH
        from qlib.data.dataset.handler import DataHandlerLP
        from qlib.data.dataset.loader import StaticDataLoader
        from qlib.workflow import R
        from qlib.workflow.record_temp import SignalRecord
    except ImportError as exc:
        raise QlibWorkflowRuntimeUnavailable(
            "当前研究沙箱未安装 pyqlib 0.9.7；"
            "请使用 qlib-sandbox 镜像或执行 uv sync --extra qlib-native。"
        ) from exc

    if str(getattr(qlib, "__version__", "")) != QLIB_RUNTIME_VERSION:
        raise QlibWorkflowRuntimeUnavailable(
            f"Qlib 运行时版本必须为 {QLIB_RUNTIME_VERSION}，"
            f"当前为 {getattr(qlib, '__version__', 'unknown')}。"
        )
    with tempfile.TemporaryDirectory(prefix="wealthquant-qlib-") as temp_dir:
        runtime_root = Path(temp_dir)
        provider_root = runtime_root / "provider"
        tracking_root = runtime_root / "mlruns"
        provider_root.mkdir()
        tracking_root.mkdir()
        qlib.init(
            provider_uri=str(provider_root),
            exp_manager={
                "class": "MLflowExpManager",
                "module_path": "qlib.workflow.expm",
                "kwargs": {
                    "uri": tracking_root.as_uri(),
                    "default_exp_name": "wealthquant-qlib-native",
                },
            },
        )
        handler = DataHandlerLP(
            instruments=None,
            start_time=request.start_date.isoformat(),
            end_time=request.end_date.isoformat(),
            data_loader=StaticDataLoader(frame),
            infer_processors=[],
            learn_processors=[],
            shared_processors=[],
        )
        dataset = DatasetH(
            handler=handler,
            segments={
                "train": (
                    request.train.start_date.isoformat(),
                    request.train.end_date.isoformat(),
                ),
                "valid": (
                    request.valid.start_date.isoformat(),
                    request.valid.end_date.isoformat(),
                ),
                "test": (
                    request.test.start_date.isoformat(),
                    request.test.end_date.isoformat(),
                ),
            },
        )
        model = build_native_model(
            request=request,
            linear_model_factory=LinearModel,
            lightgbm_model_factory=LGBModel,
        )
        experiment_name = f"wealthquant-{uuid4().hex}"
        with R.start(experiment_name=experiment_name):
            R.log_params(
                contract=QLIB_WORKFLOW_CONTRACT,
                model=request.model,
                feature_set=request.feature_set,
                seed=request.seed,
                label_horizon_sessions=request.label_horizon_sessions,
                purge_sessions=request.purge_sessions,
            )
            model.fit(dataset)
            R.save_objects(**{"params.pkl": model})
            recorder = R.get_recorder()
            SignalRecord(model, dataset, recorder).generate()
            prediction_object = recorder.load_object("pred.pkl")
            predictions = prediction_frame_to_rows(prediction_object)
            artifacts = sorted(str(item) for item in recorder.list_artifacts())
            recorder_evidence = {
                "experiment_id": str(recorder.experiment_id),
                "recorder_id": str(recorder.id),
                "experiment_name": experiment_name,
                "status": "finished",
                "artifacts": artifacts,
                "workflow_components": [
                    "DatasetH",
                    type(model).__name__,
                    "QlibRecorder",
                    "SignalRecord",
                ],
                "tracking_backend": "ephemeral_file_mlflow",
                "tracking_export": "normalized_wealthquant_artifacts",
                "qlib_version": str(qlib.__version__),
            }
            model_state = extract_model_state(
                model=model,
                model_code=request.model,
                feature_names=[str(value) for value in frame["feature"].columns],
            )
        return {
            "predictions": predictions,
            "metrics": {},
            "recorder": recorder_evidence,
            "model_state": model_state,
        }


def build_native_model(
    *,
    request: QlibWorkflowCreateRequest,
    linear_model_factory: Callable[..., Any],
    lightgbm_model_factory: Callable[..., Any],
) -> Any:
    if request.model == "linear_ridge":
        return linear_model_factory(
            estimator="ridge",
            alpha=request.model_parameters["alpha"],
            fit_intercept=request.model_parameters["fit_intercept"],
        )
    parameters = dict(request.model_parameters)
    num_boost_round = int(parameters.pop("num_boost_round"))
    early_stopping_rounds = int(parameters.pop("early_stopping_rounds"))
    return lightgbm_model_factory(
        seed=request.seed,
        feature_fraction_seed=request.seed,
        bagging_seed=request.seed,
        data_random_seed=request.seed,
        num_threads=1,
        deterministic=True,
        force_col_wise=True,
        num_boost_round=num_boost_round,
        early_stopping_rounds=early_stopping_rounds,
        **parameters,
    )


def prediction_frame_to_rows(value: object) -> list[dict[str, object]]:
    if isinstance(value, pd.Series):
        prediction_frame = value.to_frame("score")
    elif isinstance(value, pd.DataFrame):
        prediction_frame = value
    else:
        raise ValueError("Qlib SignalRecord pred.pkl 不是 Series 或 DataFrame。")
    if prediction_frame.shape[1] != 1:
        raise ValueError("Qlib SignalRecord 必须只返回一个预测分数列。")
    flattened = prediction_frame.rename(
        columns={prediction_frame.columns[0]: "score"}
    ).reset_index()
    required = {"datetime", "instrument", "score"}
    if not required.issubset(flattened.columns):
        raise ValueError("Qlib SignalRecord 缺少 datetime、instrument 或 score。")
    return [
        {
            "datetime": pd.Timestamp(row["datetime"]).date().isoformat(),
            "instrument": str(row["instrument"]),
            "score": float(row["score"]),
        }
        for _, row in flattened.iterrows()
        if math.isfinite(float(row["score"]))
    ]


def extract_model_state(
    *,
    model: Any,
    model_code: str,
    feature_names: list[str],
) -> dict[str, Any]:
    if model_code == "linear_ridge":
        coefficients = np.asarray(model.coef_, dtype=float).reshape(-1)
        return {
            "format": "wealthquant.qlib-linear-model-state.v1",
            "model": model_code,
            "feature_names": feature_names,
            "coefficients": coefficients.tolist(),
            "intercept": float(np.asarray(model.intercept_).reshape(-1)[0]),
        }
    booster = getattr(model, "model", None)
    if booster is None or not hasattr(booster, "dump_model"):
        raise ValueError("Qlib LightGBM 模型未返回可审计的树结构。")
    return {
        "format": "lightgbm.booster.dump-model.v1",
        "model": model_code,
        "feature_names": feature_names,
        "booster": booster.dump_model(),
    }


def normalize_predictions(
    value: object,
    *,
    instrument_ids_by_symbol: dict[str, str | None],
    market: str,
    model: str,
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise ValueError("Qlib 工作流没有生成测试集预测。")
    frame = pd.DataFrame(value)
    required = {"datetime", "instrument", "score"}
    if not required.issubset(frame.columns):
        raise ValueError("Qlib 预测缺少 datetime、instrument 或 score。")
    frame["datetime"] = pd.to_datetime(frame["datetime"], errors="coerce")
    frame["instrument"] = frame["instrument"].astype(str)
    frame["score"] = pd.to_numeric(frame["score"], errors="coerce")
    if frame[list(required)].isna().any().any():
        raise ValueError("Qlib 预测包含无效日期、证券或分数。")
    if frame.duplicated(["datetime", "instrument"]).any():
        raise ValueError("Qlib 预测存在重复日期和证券。")
    unknown_symbols = sorted(set(frame["instrument"]) - set(instrument_ids_by_symbol))
    if unknown_symbols:
        raise ValueError(f"Qlib 预测包含冻结宇宙之外的证券：{','.join(unknown_symbols[:20])}。")
    missing_identities = sorted(
        {symbol for symbol in frame["instrument"] if instrument_ids_by_symbol.get(symbol) is None}
    )
    if missing_identities:
        raise ValueError(f"Qlib 预测证券缺少永久身份：{','.join(missing_identities[:20])}。")
    frame["exposure"] = frame.groupby(
        "datetime",
        group_keys=False,
    )["score"].transform(robust_cross_section_zscore)
    factor_code = f"qlib_{model}_score"
    factor_name = "Qlib Ridge 预测分数" if model == "linear_ridge" else "Qlib LightGBM 预测分数"
    records: list[dict[str, Any]] = []
    for exposure_date, cross_section in frame.groupby("datetime", sort=True):
        observation_count = len(cross_section)
        for _, row in cross_section.iterrows():
            symbol = str(row["instrument"])
            records.append(
                {
                    "trade_date": pd.Timestamp(exposure_date).date().isoformat(),
                    "values": {
                        "record_type": "factor_exposure",
                        "contract": FACTOR_RECORD_CONTRACT,
                        "instrument_id": instrument_ids_by_symbol[symbol],
                        "market": market.strip().upper(),
                        "symbol": symbol,
                        "factor_code": factor_code,
                        "factor_name": factor_name,
                        "factor_formula": (f"{QLIB_ENGINE}:{FEATURE_SET_VERSION}:{model}:predict"),
                        "exposure": float(row["exposure"]),
                        "raw_score": float(row["score"]),
                        "observation_count": observation_count,
                        "normalization": "zscore",
                        "forward_return_status": "pending_system_recalculation",
                        "regression_weight_status": "pending_system_recalculation",
                        "industry_classification_status": ("pending_system_recalculation"),
                        "categorical_controls": {},
                    },
                }
            )
    return records


def build_workflow_metrics(
    *,
    frame: pd.DataFrame,
    predictions: list[dict[str, Any]],
    segment_evidence: dict[str, dict[str, Any]],
    native_metrics: object,
) -> dict[str, Any]:
    labels = frame["label"].rename(columns={frame["label"].columns[0]: "label"}).reset_index()
    prediction_frame = pd.DataFrame(
        [
            {
                "datetime": pd.Timestamp(item["trade_date"]),
                "instrument": str(item["values"]["symbol"]),
                "score": float(item["values"]["raw_score"]),
            }
            for item in predictions
        ]
    )
    evaluated = prediction_frame.merge(
        labels,
        on=["datetime", "instrument"],
        how="left",
    )
    evaluated["label"] = pd.to_numeric(evaluated["label"], errors="coerce")
    ic_values: list[float] = []
    rank_ic_values: list[float] = []
    for _, cross_section in evaluated.dropna(subset=["label"]).groupby(
        "datetime",
        sort=True,
    ):
        if len(cross_section) < 2:
            continue
        ic = cross_section["score"].corr(cross_section["label"])
        rank_ic = cross_section["score"].corr(
            cross_section["label"],
            method="spearman",
        )
        if pd.notna(ic):
            ic_values.append(float(ic))
        if pd.notna(rank_ic):
            rank_ic_values.append(float(rank_ic))
    ic_mean = mean_or_none(ic_values)
    ic_std = std_or_none(ic_values)
    rank_ic_mean = mean_or_none(rank_ic_values)
    metrics: dict[str, Any] = {
        "feature_count": len(FEATURE_DEFINITIONS),
        "prediction_count": len(predictions),
        "prediction_date_count": len({str(item["trade_date"]) for item in predictions}),
        "prediction_symbol_count": len({str(item["values"]["symbol"]) for item in predictions}),
        "label_ready_count": int(evaluated["label"].notna().sum()),
        "test_ic_date_count": len(ic_values),
        "test_ic_mean": ic_mean,
        "test_rank_ic_mean": rank_ic_mean,
        "test_ic_ir": (
            None if ic_mean is None or ic_std is None or ic_std <= 1e-12 else ic_mean / ic_std
        ),
        "train_row_count": segment_evidence["train"]["row_count"],
        "valid_row_count": segment_evidence["valid"]["row_count"],
        "test_row_count": segment_evidence["test"]["row_count"],
        "promotion_eligible": False,
    }
    if isinstance(native_metrics, dict):
        metrics["native_recorder_metrics"] = {
            str(key): value for key, value in native_metrics.items()
        }
    return metrics


def build_workflow_findings(
    *,
    snapshot: PythonResearchSnapshot,
    segment_evidence: dict[str, dict[str, Any]],
    metrics: dict[str, Any],
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for dependency in snapshot.data_dependencies:
        findings.append(
            {
                "rule_code": f"data_dependency:{dependency.data_item_code}",
                "category": "data_quality",
                "severity": ("info" if dependency.status == "ready" else "blocking"),
                "status": ("passed" if dependency.status == "ready" else "blocked"),
                "actual": dependency.record_count,
                "threshold": 1,
                "message": dependency.message,
            }
        )
    minimum_rows = {"train": 500, "valid": 100, "test": 100}
    for segment, threshold in minimum_rows.items():
        actual = int(segment_evidence[segment]["row_count"])
        findings.append(
            {
                "rule_code": f"qlib_{segment}_minimum_rows",
                "category": "statistical_reliability",
                "severity": "warning" if actual < threshold else "info",
                "status": "warning" if actual < threshold else "passed",
                "actual": actual,
                "threshold": threshold,
                "message": (
                    f"Qlib {segment} 分段有 {actual} 行；"
                    f"建议至少 {threshold} 行以降低小样本不稳定性。"
                ),
            }
        )
    findings.extend(
        [
            {
                "rule_code": "qlib_prediction_coverage",
                "category": "model_output",
                "severity": ("blocking" if int(metrics["prediction_count"]) == 0 else "info"),
                "status": ("blocked" if int(metrics["prediction_count"]) == 0 else "passed"),
                "actual": metrics["prediction_count"],
                "threshold": 1,
                "message": "Qlib 测试集必须生成可归一化的预测分数。",
            },
            {
                "rule_code": "qlib_native_requires_follow_up_validation",
                "category": "promotion",
                "severity": "warning",
                "status": "review",
                "actual": False,
                "threshold": True,
                "message": (
                    "原生 Qlib 运行用于模型研究和因子发布候选，"
                    "不能替代 WealthQuant 滚动样本外策略验收。"
                ),
            },
        ]
    )
    return findings


def mean_or_none(values: list[float]) -> float | None:
    return float(np.mean(values)) if values else None


def std_or_none(values: list[float]) -> float | None:
    return float(np.std(values, ddof=0)) if values else None
