"""DM-00B 日 K frozen baseline 到正式契约语义的离线对账。"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from types import MappingProxyType
from uuid import UUID

import pyarrow as pa

from app.domain.data.canonical import ContentHash, stable_hash

_TARGET_FIELDS = (
    "instrument_id",
    "trade_date",
    "known_at",
    "ingested_at",
    "open",
    "high",
    "low",
    "close",
    "volume",
    "amount",
)
_PRICE_QUANTUM = Decimal("0.000001")
_AMOUNT_QUANTUM = Decimal("0.0001")


class GoldenBaselineReconciliationError(ValueError):
    """frozen baseline 或正式输出不满足可对账前置条件。"""


@dataclass(frozen=True, slots=True)
class GoldenNormalizationRule:
    """旧 fixture 到正式契约的显式语义投影规则，而非差异豁免。"""

    code: str
    description: str

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "code": self.code,
                "description": self.description,
            }
        )


@dataclass(frozen=True, slots=True)
class GoldenReconciliationDifference:
    """正式语义投影后仍存在的逐字段差异。"""

    primary_key: tuple[str, str]
    field: str
    expected: object
    actual: object

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "primary_key": self.primary_key,
                "field": self.field,
                "expected": self.expected,
                "actual": self.actual,
            }
        )


@dataclass(frozen=True, slots=True)
class GoldenBaselineReconciliationReport:
    """可复现的 baseline 语义对账报告；正式流程不提供差异审批入口。"""

    baseline_id: str
    normalization_rules: tuple[GoldenNormalizationRule, ...]
    expected_hash: ContentHash
    actual_hash: ContentHash
    expected_row_count: int
    actual_row_count: int
    differences: tuple[GoldenReconciliationDifference, ...]

    @property
    def difference_count(self) -> int:
        return len(self.differences)

    @property
    def approved_difference_count(self) -> int:
        """G4 cutover 禁止通过豁免掩盖差异，因此恒为零。"""

        return 0

    @property
    def matched(self) -> bool:
        return not self.differences

    def to_canonical_value(self) -> Mapping[str, object]:
        return MappingProxyType(
            {
                "baseline_id": self.baseline_id,
                "normalization_rules": self.normalization_rules,
                "expected_hash": self.expected_hash,
                "actual_hash": self.actual_hash,
                "expected_row_count": self.expected_row_count,
                "actual_row_count": self.actual_row_count,
                "approved_difference_count": self.approved_difference_count,
                "differences": self.differences,
            }
        )


class CnADailyBarsGoldenReconciler:
    """把旧 source-centric fixture 投影为正式资产语义后做 exact 对账。"""

    NORMALIZATION_RULES = (
        GoldenNormalizationRule(
            code="permanent_instrument_identity",
            description="通过 frozen cn_a_instruments Snapshot 将 provider symbol 映射为 UUID。",
        ),
        GoldenNormalizationRule(
            code="tushare_volume_hands_to_shares",
            description="TuShare daily.vol 从手换算为股，乘以 100。",
        ),
        GoldenNormalizationRule(
            code="tushare_amount_thousand_cny_to_cny",
            description="TuShare daily.amount 从千元换算为 CNY，乘以 1000。",
        ),
        GoldenNormalizationRule(
            code="utc_three_time_semantics",
            description="known_at 归一化为 UTC，并显式补入本次正式摄取的 ingested_at。",
        ),
        GoldenNormalizationRule(
            code="contract_decimal_scale",
            description="价格量化到 6 位小数、成交额量化到 4 位小数。",
        ),
    )

    def reconcile(
        self,
        *,
        baseline_id: str,
        legacy_rows: Sequence[Mapping[str, object]],
        actual: pa.Table,
        instrument_ids: Mapping[tuple[str, str], str],
        ingested_at: datetime,
    ) -> GoldenBaselineReconciliationReport:
        if not baseline_id or baseline_id != baseline_id.strip():
            raise GoldenBaselineReconciliationError("baseline_id 必须是非空稳定标识。")
        if ingested_at.tzinfo is None or ingested_at.utcoffset() is None:
            raise GoldenBaselineReconciliationError("ingested_at 必须带明确时区。")
        missing_fields = set(_TARGET_FIELDS) - set(actual.column_names)
        if missing_fields:
            raise GoldenBaselineReconciliationError(
                f"正式输出缺少字段：{sorted(missing_fields)}"
            )
        expected_rows = tuple(
            self._normalize_legacy_row(
                row,
                instrument_ids=instrument_ids,
                ingested_at=ingested_at,
            )
            for row in legacy_rows
        )
        actual_rows = tuple(
            self._normalize_actual_row(row)
            for row in actual.select(list(_TARGET_FIELDS)).to_pylist()
        )
        expected_sorted = tuple(sorted(expected_rows, key=self._row_key))
        actual_sorted = tuple(sorted(actual_rows, key=self._row_key))
        differences = self._compare(expected_sorted, actual_sorted)
        return GoldenBaselineReconciliationReport(
            baseline_id=baseline_id,
            normalization_rules=self.NORMALIZATION_RULES,
            expected_hash=stable_hash(expected_sorted),
            actual_hash=stable_hash(actual_sorted),
            expected_row_count=len(expected_sorted),
            actual_row_count=len(actual_sorted),
            differences=differences,
        )

    @staticmethod
    def _normalize_legacy_row(
        row: Mapping[str, object],
        *,
        instrument_ids: Mapping[tuple[str, str], str],
        ingested_at: datetime,
    ) -> Mapping[str, object]:
        provider_code = str(row.get("provider_code", ""))
        symbol = str(row.get("symbol", ""))
        if provider_code != "tushare":
            raise GoldenBaselineReconciliationError(
                "DM-00B 日 K 对账只接受 frozen tushare fixture。"
            )
        instrument_id = instrument_ids.get((provider_code, symbol))
        if instrument_id is None:
            raise GoldenBaselineReconciliationError(
                f"frozen identity Snapshot 缺少 {provider_code}:{symbol}。"
            )
        try:
            UUID(instrument_id)
            trade_date = date.fromisoformat(str(row["trade_date"]))
            known_at = datetime.fromisoformat(str(row["known_at"])).astimezone(UTC)
            volume = int(Decimal(str(row["volume"])) * 100)
            amount = (
                Decimal(str(row["amount"])) * 1000
            ).quantize(_AMOUNT_QUANTUM)
            prices = {
                name: Decimal(str(row[name])).quantize(_PRICE_QUANTUM)
                for name in ("open", "high", "low", "close")
            }
        except (InvalidOperation, KeyError, TypeError, ValueError) as error:
            raise GoldenBaselineReconciliationError(
                "DM-00B 日 K canonical fixture 字段无效。"
            ) from error
        return MappingProxyType(
            {
                "instrument_id": instrument_id,
                "trade_date": trade_date,
                "known_at": known_at,
                "ingested_at": ingested_at.astimezone(UTC),
                **prices,
                "volume": volume,
                "amount": amount,
            }
        )

    @staticmethod
    def _normalize_actual_row(row: Mapping[str, object]) -> Mapping[str, object]:
        try:
            instrument_id = str(row["instrument_id"])
            UUID(instrument_id)
            trade_date = row["trade_date"]
            known_at = row["known_at"]
            ingested_at = row["ingested_at"]
            if not isinstance(trade_date, date) or isinstance(trade_date, datetime):
                raise TypeError
            if not isinstance(known_at, datetime) or not isinstance(
                ingested_at,
                datetime,
            ):
                raise TypeError
            prices = {
                name: Decimal(str(row[name])).quantize(_PRICE_QUANTUM)
                for name in ("open", "high", "low", "close")
            }
            volume = int(str(row["volume"]))
            amount = Decimal(str(row["amount"])).quantize(_AMOUNT_QUANTUM)
        except (InvalidOperation, KeyError, TypeError, ValueError) as error:
            raise GoldenBaselineReconciliationError(
                "正式日 K 输出字段无法归一化。"
            ) from error
        return MappingProxyType(
            {
                "instrument_id": instrument_id,
                "trade_date": trade_date,
                "known_at": known_at.astimezone(UTC),
                "ingested_at": ingested_at.astimezone(UTC),
                **prices,
                "volume": volume,
                "amount": amount,
            }
        )

    @staticmethod
    def _row_key(row: Mapping[str, object]) -> tuple[str, str]:
        return str(row["instrument_id"]), str(row["trade_date"])

    @classmethod
    def _compare(
        cls,
        expected: tuple[Mapping[str, object], ...],
        actual: tuple[Mapping[str, object], ...],
    ) -> tuple[GoldenReconciliationDifference, ...]:
        expected_counts = Counter(cls._row_key(row) for row in expected)
        actual_counts = Counter(cls._row_key(row) for row in actual)
        expected_by_key = {cls._row_key(row): row for row in expected}
        actual_by_key = {cls._row_key(row): row for row in actual}
        differences: list[GoldenReconciliationDifference] = []
        for key in sorted(set(expected_by_key) | set(actual_by_key)):
            if expected_counts[key] != actual_counts[key]:
                differences.append(
                    GoldenReconciliationDifference(
                        primary_key=key,
                        field="__row_count__",
                        expected=expected_counts[key],
                        actual=actual_counts[key],
                    )
                )
            expected_row = expected_by_key.get(key)
            actual_row = actual_by_key.get(key)
            if expected_row is None or actual_row is None:
                differences.append(
                    GoldenReconciliationDifference(
                        primary_key=key,
                        field="__row__",
                        expected="missing" if expected_row is None else "present",
                        actual="missing" if actual_row is None else "present",
                    )
                )
                continue
            for field_name in _TARGET_FIELDS:
                if expected_row[field_name] != actual_row[field_name]:
                    differences.append(
                        GoldenReconciliationDifference(
                            primary_key=key,
                            field=field_name,
                            expected=expected_row[field_name],
                            actual=actual_row[field_name],
                        )
                    )
        return tuple(differences)
