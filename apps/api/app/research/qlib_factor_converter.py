from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

CONVERTER_VERSION = "wealthquant-qlib-factor-converter-v1"
MAX_SOURCE_ROWS = 1_000_000


class QlibFactorConversionError(ValueError):
    """Qlib 或表格化因子结果不能安全转换为正式研究制品。"""


@dataclass(frozen=True)
class ExternalFactorDefinition:
    code: str
    source_column: str
    name: str
    formula: str


@dataclass(frozen=True)
class ExternalCategoricalControlDefinition:
    code: str
    source_column: str
    scheme: str


def read_qlib_factor_frame(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".parquet", ".pq"}:
        try:
            return pd.read_parquet(path)
        except ImportError as exc:
            raise QlibFactorConversionError(
                "读取 Parquet 需要安装可选依赖：uv sync --extra qlib-import。"
            ) from exc
    raise QlibFactorConversionError("只支持 Qlib CSV 或 Parquet 文件。")


def convert_qlib_factor_frame(
    frame: pd.DataFrame,
    *,
    factors: list[ExternalFactorDefinition],
    instrument_ids_by_symbol: dict[str, str],
    market: str,
    date_column: str = "datetime",
    symbol_column: str = "instrument",
    forward_return_column: str | None = "label",
    regression_weight_column: str | None = None,
    industry_column: str | None = None,
    industry_scheme: str = "QLIB_EXTERNAL_INDUSTRY",
    categorical_controls: list[ExternalCategoricalControlDefinition] | None = None,
    cross_section_zscore: bool = True,
    winsorize_mad: float = 3.0,
) -> dict[str, Any]:
    if not factors:
        raise QlibFactorConversionError("至少需要声明一个因子列。")
    if frame.empty:
        raise QlibFactorConversionError("Qlib 因子表为空。")
    if len(frame) > MAX_SOURCE_ROWS:
        raise QlibFactorConversionError(
            f"单次转换最多接受 {MAX_SOURCE_ROWS} 行，请按模型版本拆分。"
        )
    if winsorize_mad <= 0 or not np.isfinite(winsorize_mad):
        raise QlibFactorConversionError("MAD 去极值倍数必须是有限正数。")
    normalized_market = market.strip().upper()
    if not normalized_market:
        raise QlibFactorConversionError("市场代码不能为空。")
    normalized = _flatten_frame(
        frame,
        date_column=date_column,
        symbol_column=symbol_column,
    )
    required_columns = {
        date_column,
        symbol_column,
        *(factor.source_column for factor in factors),
    }
    if forward_return_column is not None:
        required_columns.add(forward_return_column)
    if regression_weight_column is not None:
        required_columns.add(regression_weight_column)
    if industry_column is not None:
        required_columns.add(industry_column)
    normalized_controls = categorical_controls or []
    required_columns.update(control.source_column for control in normalized_controls)
    missing_columns = sorted(required_columns - set(normalized.columns))
    if missing_columns:
        raise QlibFactorConversionError(f"Qlib 因子表缺少列：{','.join(missing_columns)}。")
    normalized[date_column] = pd.to_datetime(
        normalized[date_column],
        errors="coerce",
    ).dt.date
    if normalized[date_column].isna().any():
        raise QlibFactorConversionError("Qlib 因子表包含无效日期。")
    normalized[symbol_column] = normalized[symbol_column].astype(str).str.strip()
    if (normalized[symbol_column] == "").any():
        raise QlibFactorConversionError("Qlib 因子表包含空证券代码。")
    duplicated = normalized.duplicated(
        subset=[date_column, symbol_column],
        keep=False,
    )
    if duplicated.any():
        raise QlibFactorConversionError("同一日期和证券只能有一行因子结果。")
    symbols = sorted(set(normalized[symbol_column]))
    missing_identities = [symbol for symbol in symbols if symbol not in instrument_ids_by_symbol]
    if missing_identities:
        raise QlibFactorConversionError(
            f"以下证券缺少 WealthQuant 永久身份：{','.join(missing_identities[:20])}。"
        )
    dates = sorted(set(normalized[date_column]))
    next_dates = {exposure_date: dates[index + 1] for index, exposure_date in enumerate(dates[:-1])}
    factor_codes: set[str] = set()
    for factor in factors:
        if factor.code in factor_codes:
            raise QlibFactorConversionError(f"因子代码重复：{factor.code}。")
        factor_codes.add(factor.code)
        if not factor.code or len(factor.code) > 64:
            raise QlibFactorConversionError("因子代码不能为空且不能超过 64 个字符。")
        if not factor.name.strip() or not factor.formula.strip():
            raise QlibFactorConversionError(f"因子 {factor.code} 必须声明名称和公式。")
        numeric = pd.to_numeric(normalized[factor.source_column], errors="coerce")
        if numeric.isna().any() or not np.isfinite(numeric.to_numpy(dtype=float)).all():
            raise QlibFactorConversionError(f"因子列 {factor.source_column} 包含空值或非有限数值。")
        normalized[factor.source_column] = numeric
    if forward_return_column is not None:
        normalized[forward_return_column] = pd.to_numeric(
            normalized[forward_return_column],
            errors="coerce",
        )
    if regression_weight_column is not None:
        normalized[regression_weight_column] = pd.to_numeric(
            normalized[regression_weight_column],
            errors="coerce",
        )
        if (
            normalized[regression_weight_column].isna().any()
            or (normalized[regression_weight_column].to_numpy(dtype=float) <= 0).any()
        ):
            raise QlibFactorConversionError("截面回归权重必须是有限正数。")
    normalized_industry_scheme = industry_scheme.strip().upper()
    if industry_column is not None:
        if not normalized_industry_scheme:
            raise QlibFactorConversionError("外部行业分类体系不能为空。")
        normalized[industry_column] = normalized[industry_column].astype(str).str.strip()
        if (normalized[industry_column] == "").any():
            raise QlibFactorConversionError("外部行业分类包含空值。")
    control_codes: set[str] = set()
    for control in normalized_controls:
        code = control.code.strip().lower()
        scheme = control.scheme.strip().upper()
        if re.fullmatch(r"[a-z][a-z0-9_]{1,63}", code) is None or code == "industry":
            raise QlibFactorConversionError(f"外部分类控制代码无效或与行业兼容字段冲突：{code}。")
        if code in control_codes:
            raise QlibFactorConversionError(f"外部分类控制代码重复：{code}。")
        if not control.source_column.strip() or not scheme:
            raise QlibFactorConversionError(f"外部分类控制 {code} 必须声明来源列和体系。")
        control_codes.add(code)
        normalized[control.source_column] = (
            normalized[control.source_column].astype(str).str.strip()
        )
        if (normalized[control.source_column] == "").any():
            raise QlibFactorConversionError(f"外部分类控制 {code} 包含空值。")

    records: list[dict[str, object]] = []
    for exposure_date, cross_section in normalized.groupby(date_column, sort=True):
        assert isinstance(exposure_date, date)
        prepared_factors: dict[str, np.ndarray] = {}
        for factor in factors:
            factor_values = cross_section[factor.source_column].to_numpy(dtype=float)
            prepared_factors[factor.code] = (
                _robust_zscore(factor_values, winsorize_mad=winsorize_mad)
                if cross_section_zscore
                else factor_values
            )
        for row_index, (_, row) in enumerate(cross_section.iterrows()):
            symbol = str(row[symbol_column])
            label = (
                None
                if forward_return_column is None or pd.isna(row[forward_return_column])
                else float(row[forward_return_column])
            )
            return_date = next_dates.get(exposure_date)
            source_row_hash = _canonical_hash(
                {key: _json_scalar(value) for key, value in row.to_dict().items()}
            )
            label_ready = (
                label is not None
                and np.isfinite(label)
                and abs(label) <= 2
                and return_date is not None
            )
            for factor in factors:
                record_values: dict[str, object] = {
                    "record_type": "factor_exposure",
                    "contract": "wealthquant.factor-exposure-record.v1",
                    "instrument_id": instrument_ids_by_symbol[symbol],
                    "market": normalized_market,
                    "symbol": symbol,
                    "factor_code": factor.code,
                    "factor_name": factor.name.strip(),
                    "factor_formula": factor.formula.strip(),
                    "exposure": float(prepared_factors[factor.code][row_index]),
                    "observation_count": len(cross_section),
                    "normalization": "zscore",
                    "forward_return_status": (
                        "ready" if label_ready else "missing_or_invalid_external_label"
                    ),
                    "regression_weight": (
                        float(row[regression_weight_column])
                        if regression_weight_column is not None
                        else 1.0
                    ),
                    "regression_weight_scheme": (
                        f"qlib-column:{regression_weight_column}:v1"
                        if regression_weight_column is not None
                        else "equal"
                    ),
                    "regression_weight_status": "ready",
                    "regression_weight_lineage": {
                        "source": "qlib-column",
                        "source_column": regression_weight_column,
                        "converter_version": CONVERTER_VERSION,
                        "source_row_hash": source_row_hash,
                    },
                }
                if industry_column is not None:
                    industry = str(row[industry_column])
                    record_values.update(
                        {
                            "industry_code": industry,
                            "industry_name": industry,
                            "industry_classification_scheme": (normalized_industry_scheme),
                            "industry_classification_level": 1,
                            "industry_classification_status": "external_review",
                            "industry_classification_source_hash": (source_row_hash),
                        }
                    )
                else:
                    record_values["industry_classification_status"] = "unavailable"
                record_values["categorical_controls"] = {
                    control.code.strip().lower(): {
                        "label": str(row[control.source_column]),
                        "name": str(row[control.source_column]),
                        "scheme": control.scheme.strip().upper(),
                        "status": "external_review",
                        "evidence_id": source_row_hash,
                        "evidence_hash": source_row_hash,
                        "lineage": {
                            "source": "qlib-column",
                            "source_column": control.source_column,
                            "converter_version": CONVERTER_VERSION,
                            "source_row_hash": source_row_hash,
                        },
                    }
                    for control in normalized_controls
                }
                if label_ready:
                    assert label is not None
                    assert return_date is not None
                    record_values.update(
                        {
                            "forward_return": label,
                            "forward_return_date": return_date.isoformat(),
                            "forward_return_horizon": "next-session-close-to-close",
                            "forward_return_lineage": {
                                "source": "qlib-label",
                                "source_column": forward_return_column,
                                "converter_version": CONVERTER_VERSION,
                                "source_row_hash": source_row_hash,
                            },
                        }
                    )
                records.append(
                    {
                        "trade_date": exposure_date.isoformat(),
                        "values": record_values,
                    }
                )
    return {
        "schema_version": 1,
        "contract": "wealthquant.factor-exposures.v1",
        "normalization": "zscore",
        "converter": {
            "name": "Microsoft Qlib DataFrame/Parquet",
            "version": CONVERTER_VERSION,
            "cross_section_zscore": cross_section_zscore,
            "winsorize_mad": winsorize_mad if cross_section_zscore else None,
            "source_row_count": len(normalized),
            "factor_codes": sorted(factor_codes),
            "regression_weight_column": regression_weight_column,
            "industry_column": industry_column,
            "industry_scheme": (
                normalized_industry_scheme if industry_column is not None else None
            ),
            "categorical_controls": [
                {
                    "code": control.code.strip().lower(),
                    "source_column": control.source_column,
                    "scheme": control.scheme.strip().upper(),
                }
                for control in normalized_controls
            ],
            "first_as_of": dates[0].isoformat(),
            "last_as_of": dates[-1].isoformat(),
        },
        "records": records,
    }


def _flatten_frame(
    frame: pd.DataFrame,
    *,
    date_column: str,
    symbol_column: str,
) -> pd.DataFrame:
    normalized = frame.copy()
    if isinstance(normalized.index, pd.MultiIndex):
        normalized = normalized.reset_index()
    elif normalized.index.name in {date_column, symbol_column}:
        normalized = normalized.reset_index()
    if isinstance(normalized.columns, pd.MultiIndex):
        normalized.columns = [
            "__".join(str(part) for part in column if str(part)) for column in normalized.columns
        ]
    return normalized


def _robust_zscore(
    values: np.ndarray,
    *,
    winsorize_mad: float,
) -> np.ndarray:
    if len(values) < 3:
        raise QlibFactorConversionError("每个因子横截面至少需要 3 只证券。")
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    clipped = values
    if mad > 1e-12:
        robust_sigma = 1.4826 * mad
        clipped = np.clip(
            values,
            median - winsorize_mad * robust_sigma,
            median + winsorize_mad * robust_sigma,
        )
    standard_deviation = float(np.std(clipped))
    if standard_deviation <= 1e-12:
        raise QlibFactorConversionError("因子横截面没有可标准化的离散度。")
    return (clipped - float(np.mean(clipped))) / standard_deviation


def _json_scalar(value: object) -> object:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, np.generic):
        return value.item()
    if pd.isna(value):
        return None
    return value


def _canonical_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
