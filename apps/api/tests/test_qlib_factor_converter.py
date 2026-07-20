from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from app.research.qlib_factor_converter import (
    ExternalCategoricalControlDefinition,
    ExternalFactorDefinition,
    QlibFactorConversionError,
    convert_qlib_factor_frame,
)


def build_frame() -> tuple[pd.DataFrame, dict[str, str]]:
    dates = [date(2026, 1, 1) + timedelta(days=index) for index in range(30)]
    symbols = [f"SH600{index:03d}" for index in range(12)]
    rows = []
    for day_index, exposure_date in enumerate(dates):
        for instrument_index, symbol in enumerate(symbols):
            score = float(instrument_index - 5.5)
            rows.append(
                {
                    "datetime": exposure_date,
                    "instrument": symbol,
                    "quality_score": score,
                    "label": 0.0002 + score * (0.0001 + day_index * 0.000001),
                    "liquidity_weight": float(instrument_index + 1),
                    "industry": f"industry-{instrument_index % 3}",
                    "country": "CN" if instrument_index % 2 == 0 else "HK",
                }
            )
    return pd.DataFrame(rows), {
        symbol: f"instrument-{index:02d}" for index, symbol in enumerate(symbols)
    }


def test_qlib_frame_converts_to_versioned_factor_artifact() -> None:
    frame, identities = build_frame()

    payload = convert_qlib_factor_frame(
        frame,
        factors=[
            ExternalFactorDefinition(
                code="quality_zscore",
                source_column="quality_score",
                name="质量 Z 分数",
                formula="zscore(quality_score)",
            )
        ],
        instrument_ids_by_symbol=identities,
        market="CN",
        regression_weight_column="liquidity_weight",
        industry_column="industry",
        industry_scheme="SW_LEVEL_1",
        categorical_controls=[
            ExternalCategoricalControlDefinition(
                code="country",
                source_column="country",
                scheme="ISO_3166_1_ALPHA2",
            )
        ],
    )

    assert payload["contract"] == "wealthquant.factor-exposures.v1"
    assert payload["converter"]["version"].endswith("-v1")
    records = payload["records"]
    assert len(records) == 360
    first_cross_section = [
        item["values"]["exposure"] for item in records if item["trade_date"] == "2026-01-01"
    ]
    assert np.mean(first_cross_section) == pytest.approx(0)
    assert np.std(first_cross_section) == pytest.approx(1)
    first_values = records[0]["values"]
    assert first_values["forward_return_status"] == "ready"
    assert first_values["forward_return_date"] == "2026-01-02"
    assert first_values["regression_weight"] == 1
    assert first_values["regression_weight_status"] == "ready"
    assert first_values["industry_code"] == "industry-0"
    assert first_values["industry_classification_scheme"] == "SW_LEVEL_1"
    assert first_values["industry_classification_status"] == "external_review"
    assert first_values["categorical_controls"]["country"]["label"] == "CN"
    assert first_values["categorical_controls"]["country"]["scheme"] == "ISO_3166_1_ALPHA2"
    assert payload["converter"]["categorical_controls"][0]["code"] == "country"
    last_values = records[-1]["values"]
    assert last_values["forward_return_status"] == "missing_or_invalid_external_label"


def test_qlib_converter_supports_multi_index_and_fails_closed_on_identity_gap() -> None:
    frame, identities = build_frame()
    multi_index = frame.set_index(["datetime", "instrument"])
    identities.pop("SH600011")

    with pytest.raises(QlibFactorConversionError, match="永久身份"):
        convert_qlib_factor_frame(
            multi_index,
            factors=[
                ExternalFactorDefinition(
                    code="quality_zscore",
                    source_column="quality_score",
                    name="质量 Z 分数",
                    formula="zscore(quality_score)",
                )
            ],
            instrument_ids_by_symbol=identities,
            market="CN",
        )


def test_qlib_converter_rejects_duplicate_rows_and_constant_factor() -> None:
    frame, identities = build_frame()
    duplicated = pd.concat([frame, frame.iloc[[0]]], ignore_index=True)
    with pytest.raises(QlibFactorConversionError, match="只能有一行"):
        convert_qlib_factor_frame(
            duplicated,
            factors=[
                ExternalFactorDefinition(
                    code="quality_zscore",
                    source_column="quality_score",
                    name="质量 Z 分数",
                    formula="zscore(quality_score)",
                )
            ],
            instrument_ids_by_symbol=identities,
            market="CN",
        )

    frame["quality_score"] = 1.0
    with pytest.raises(QlibFactorConversionError, match="离散度"):
        convert_qlib_factor_frame(
            frame,
            factors=[
                ExternalFactorDefinition(
                    code="quality_zscore",
                    source_column="quality_score",
                    name="质量 Z 分数",
                    formula="zscore(quality_score)",
                )
            ],
            instrument_ids_by_symbol=identities,
            market="CN",
        )
