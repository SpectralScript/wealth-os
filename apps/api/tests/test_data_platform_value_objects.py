from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.domain.data import (
    AssetKey,
    ContentHash,
    ContractVersion,
    DataScope,
    DefinitionCode,
    MaterializationRef,
    PartitionKey,
    Purpose,
    ReleaseChannel,
    SnapshotRef,
    SourceKey,
    SourceRef,
    StreamKey,
    TimeRange,
    canonical_json,
    stable_hash,
)
from app.domain.data.scope import (
    MAX_PARTITION_DIMENSIONS,
    MAX_PARTITION_VALUE_LENGTH,
    MAX_SCOPE_ENTITY_IDS,
    MAX_SCOPE_PARTITIONS,
)

UTC = UTC
CHINA = ZoneInfo("Asia/Shanghai")


@pytest.mark.parametrize(
    ("key_type", "value"),
    [
        (AssetKey, "cn_a_daily_bars"),
        (SourceKey, "tushare_primary"),
        (StreamKey, "equity_daily_bar"),
        (DefinitionCode, "tushare_daily"),
    ],
)
def test_stable_keys_accept_lowercase_snake_case(
    key_type: type[AssetKey | SourceKey | StreamKey | DefinitionCode],
    value: str,
) -> None:
    key = key_type(value)

    assert str(key) == value
    assert canonical_json(key) == f'"{value}"'


@pytest.mark.parametrize(
    "value",
    [
        "",
        "CN_A_DAILY_BARS",
        "cn-a-daily-bars",
        "cn.a.daily",
        "_cn_a_daily",
        "cn__a_daily",
        "cn_a_daily_",
        " cn_a_daily",
        "cn_a_daily ",
        "中文资产",
    ],
)
def test_stable_keys_reject_ambiguous_or_nonportable_formats(value: str) -> None:
    with pytest.raises(ValueError):
        AssetKey(value)


def test_stable_keys_enforce_type_specific_size_limits() -> None:
    assert len(AssetKey("a" * 128).value) == 128
    assert len(SourceKey("s" * 96).value) == 96

    with pytest.raises(ValueError, match="128"):
        AssetKey("a" * 129)
    with pytest.raises(ValueError, match="96"):
        SourceKey("s" * 97)


@pytest.mark.parametrize("value", [0, -1, 2_147_483_648])
def test_contract_version_rejects_out_of_range_values(value: int) -> None:
    with pytest.raises(ValueError):
        ContractVersion(value)


@pytest.mark.parametrize("value", [True, 1.0, "1"])
def test_contract_version_rejects_non_integer_values(value: object) -> None:
    with pytest.raises(TypeError):
        ContractVersion(value)  # type: ignore[arg-type]


def test_time_range_is_bounded_half_open_and_normalized_to_utc() -> None:
    time_range = TimeRange(
        start=datetime(2026, 7, 24, 9, 30, tzinfo=CHINA),
        end=datetime(2026, 7, 24, 15, tzinfo=CHINA),
    )

    assert time_range.start == datetime(2026, 7, 24, 1, 30, tzinfo=UTC)
    assert time_range.end == datetime(2026, 7, 24, 7, tzinfo=UTC)
    assert canonical_json(time_range) == (
        '{"end":"2026-07-24T07:00:00.000000Z","start":"2026-07-24T01:30:00.000000Z"}'
    )


@pytest.mark.parametrize(
    ("start", "end", "error"),
    [
        (
            datetime(2026, 7, 24),
            datetime(2026, 7, 25, tzinfo=UTC),
            "明确时区",
        ),
        (
            datetime(2026, 7, 24, tzinfo=UTC),
            datetime(2026, 7, 25),
            "明确时区",
        ),
        (
            datetime(2026, 7, 24, tzinfo=UTC),
            datetime(2026, 7, 24, tzinfo=UTC),
            "start < end",
        ),
        (
            datetime(2026, 7, 25, tzinfo=UTC),
            datetime(2026, 7, 24, tzinfo=UTC),
            "start < end",
        ),
    ],
)
def test_time_range_rejects_unclear_timezone_empty_and_reversed_ranges(
    start: datetime,
    end: datetime,
    error: str,
) -> None:
    with pytest.raises(ValueError, match=error):
        TimeRange(start=start, end=end)


def test_data_scope_rejects_unbounded_time_range() -> None:
    with pytest.raises(TypeError, match="有界"):
        DataScope(time_range=None)  # type: ignore[arg-type]


def test_partition_key_has_stable_order_and_path_representation() -> None:
    first = PartitionKey(
        {
            "trade_date": "2026-07-24",
            "market": "CN A",
        }
    )
    second = PartitionKey(
        [
            ("market", "CN A"),
            ("trade_date", "2026-07-24"),
        ]
    )

    assert first == second
    assert str(first) == "market=CN%20A/trade_date=2026-07-24"
    assert canonical_json(first) == '{"market":"CN A","trade_date":"2026-07-24"}'


def test_partition_key_rejects_empty_duplicate_oversized_and_invalid_dimensions() -> None:
    with pytest.raises(ValueError, match="1 到"):
        PartitionKey({})
    with pytest.raises(ValueError, match="重复"):
        PartitionKey([("market", "CN"), ("market", "HK")])
    with pytest.raises(ValueError, match="维度名"):
        PartitionKey({"TradeDate": "2026-07-24"})
    with pytest.raises(ValueError, match="过长"):
        PartitionKey({"market": "x" * (MAX_PARTITION_VALUE_LENGTH + 1)})
    with pytest.raises(ValueError, match=str(MAX_PARTITION_DIMENSIONS)):
        PartitionKey(
            {f"dimension_{index}": str(index) for index in range(MAX_PARTITION_DIMENSIONS + 1)}
        )


def test_data_scope_normalizes_set_like_dimensions_for_stable_hashing() -> None:
    time_range = TimeRange(
        datetime(2026, 7, 24, tzinfo=UTC),
        datetime(2026, 7, 25, tzinfo=UTC),
    )
    market = PartitionKey({"market": "CN_A"})
    date_key = PartitionKey({"trade_date": "2026-07-24"})
    first = DataScope(
        time_range=time_range,
        partitions=(market, date_key, market),
        entity_ids=("instrument:2", "instrument:1", "instrument:2"),
    )
    second = DataScope(
        time_range=time_range,
        partitions=(date_key, market),
        entity_ids=("instrument:1", "instrument:2"),
    )

    assert first == second
    assert stable_hash(first) == stable_hash(second)


def test_data_scope_enforces_collection_and_entity_size_limits() -> None:
    time_range = TimeRange(
        datetime(2026, 7, 24, tzinfo=UTC),
        datetime(2026, 7, 25, tzinfo=UTC),
    )
    with pytest.raises(ValueError, match=str(MAX_SCOPE_ENTITY_IDS)):
        DataScope(
            time_range=time_range,
            entity_ids=tuple(f"instrument:{index}" for index in range(MAX_SCOPE_ENTITY_IDS + 1)),
        )
    with pytest.raises(ValueError, match=str(MAX_SCOPE_PARTITIONS)):
        DataScope(
            time_range=time_range,
            partitions=tuple(
                PartitionKey({"bucket": str(index)}) for index in range(MAX_SCOPE_PARTITIONS + 1)
            ),
        )
    with pytest.raises(ValueError, match="entity_id"):
        DataScope(time_range=time_range, entity_ids=("含空格 entity",))


def test_purpose_and_release_channel_use_closed_mainstream_vocabularies() -> None:
    assert Purpose("research") is Purpose.RESEARCH
    assert Purpose("trading") is Purpose.TRADING
    assert ReleaseChannel("research") is ReleaseChannel.RESEARCH
    assert ReleaseChannel("production") is ReleaseChannel.PRODUCTION

    with pytest.raises(ValueError):
        Purpose("production")
    with pytest.raises(ValueError):
        ReleaseChannel("staging")
    with pytest.raises(ValueError):
        ReleaseChannel("latest")


def test_canonical_json_is_order_independent_and_has_a_frozen_digest() -> None:
    first = {"b": 2, "a": 1}
    second = {"a": 1, "b": 2}

    assert canonical_json(first) == '{"a":1,"b":2}'
    assert stable_hash(first) == stable_hash(second)
    assert str(stable_hash(first)) == (
        "sha256:43258cff783fe7036d8a43033f830adfc60ec037382473548ac742b888292777"
    )


def test_canonical_json_normalizes_equivalent_instants_and_decimals() -> None:
    china_time = datetime(2026, 7, 24, 12, tzinfo=CHINA)
    utc_time = datetime(2026, 7, 24, 4, tzinfo=UTC)
    first = {"at": china_time, "amount": Decimal("1.2300")}
    second = {"amount": Decimal("1.23"), "at": utc_time}

    assert canonical_json(first) == ('{"amount":"1.23","at":"2026-07-24T04:00:00.000000Z"}')
    assert stable_hash(first) == stable_hash(second)


@pytest.mark.parametrize(
    ("value", "error_type"),
    [
        ({1: "not-a-string-key"}, TypeError),
        ({1, 2}, TypeError),
        (float("nan"), ValueError),
        (float("inf"), ValueError),
        (Decimal("NaN"), ValueError),
        (datetime(2026, 7, 24), ValueError),
        (b"raw-bytes", TypeError),
        (object(), TypeError),
    ],
)
def test_canonical_json_rejects_ambiguous_or_unsupported_values(
    value: object,
    error_type: type[Exception],
) -> None:
    with pytest.raises(error_type):
        canonical_json(value)


def test_content_hash_validates_algorithm_prefix_case_and_length() -> None:
    valid = ContentHash("sha256:" + "a" * 64)
    assert str(valid) == "sha256:" + "a" * 64

    for invalid in (
        "a" * 64,
        "SHA256:" + "a" * 64,
        "sha256:" + "A" * 64,
        "sha256:" + "a" * 63,
        "md5:" + "a" * 32,
    ):
        with pytest.raises(ValueError):
            ContentHash(invalid)


def test_immutable_references_have_explicit_versions_and_stable_serialization() -> None:
    asset_key = AssetKey("cn_a_daily_bars")
    content_hash = ContentHash("sha256:" + "1" * 64)
    snapshot = SnapshotRef(
        asset_key=asset_key,
        contract_version=ContractVersion(2),
        snapshot_id="01J3R9M6Y7K5P4N2Q8T1V0WXYZ",
        manifest_hash=content_hash,
    )
    source = SourceRef(
        source_key=SourceKey("tushare_primary"),
        stream_key=StreamKey("equity_daily_bar"),
        source_revision=3,
        stream_revision=7,
    )
    materialization = MaterializationRef(
        asset_key=asset_key,
        definition_code=DefinitionCode("tushare_daily"),
        version=2,
        definition_hash=content_hash,
    )

    payload = {
        "snapshot": snapshot,
        "source": source,
        "materialization": materialization,
    }
    assert canonical_json(payload) == canonical_json(
        {
            "materialization": {
                "asset_key": "cn_a_daily_bars",
                "definition_code": "tushare_daily",
                "definition_hash": "sha256:" + "1" * 64,
                "version": 2,
            },
            "snapshot": {
                "asset_key": "cn_a_daily_bars",
                "contract_version": 2,
                "manifest_hash": "sha256:" + "1" * 64,
                "snapshot_id": "01J3R9M6Y7K5P4N2Q8T1V0WXYZ",
            },
            "source": {
                "source_key": "tushare_primary",
                "source_revision": 3,
                "stream_key": "equity_daily_bar",
                "stream_revision": 7,
            },
        }
    )
    assert stable_hash(payload) == stable_hash(payload)


@pytest.mark.parametrize("revision", [0, -1, 2_147_483_648])
def test_references_reject_invalid_revisions(revision: int) -> None:
    with pytest.raises(ValueError):
        SourceRef(
            source_key=SourceKey("tushare_primary"),
            stream_key=StreamKey("equity_daily_bar"),
            source_revision=revision,
            stream_revision=1,
        )


def test_reference_ids_reject_whitespace_and_oversized_values() -> None:
    content_hash = ContentHash("sha256:" + "2" * 64)
    with pytest.raises(ValueError, match="snapshot_id"):
        SnapshotRef(
            asset_key=AssetKey("cn_a_daily_bars"),
            contract_version=ContractVersion(1),
            snapshot_id="snapshot with spaces",
            manifest_hash=content_hash,
        )
    with pytest.raises(ValueError, match="128"):
        SnapshotRef(
            asset_key=AssetKey("cn_a_daily_bars"),
            contract_version=ContractVersion(1),
            snapshot_id="s" * 129,
            manifest_hash=content_hash,
        )


def test_time_range_hash_does_not_depend_on_original_timezone_offset() -> None:
    china_range = TimeRange(
        datetime(2026, 7, 24, 8, tzinfo=CHINA),
        datetime(2026, 7, 25, 8, tzinfo=CHINA),
    )
    utc_range = TimeRange(
        datetime(2026, 7, 24, tzinfo=UTC),
        datetime(2026, 7, 25, tzinfo=UTC),
    )

    assert china_range == utc_range
    assert stable_hash(china_range) == stable_hash(utc_range)
    assert utc_range.end - utc_range.start == timedelta(days=1)
