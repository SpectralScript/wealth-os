#!/usr/bin/env python3
"""独立校验数据平台 golden baseline，不导入任何旧数据模块。"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

EXPECTED_ASSETS = {
    "cn_a_daily_bars",
    "cn_a_trade_calendar",
    "cn_a_trading_statuses",
    "cn_a_adj_factors",
    "cn_a_corporate_actions",
}


class BaselineValidationError(ValueError):
    """表示固定基线不完整、被篡改或内部不一致。"""


def canonical_json(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def semantic_hash(value: object) -> str:
    return f"sha256:{hashlib.sha256(canonical_json(value)).hexdigest()}"


def file_hash(path: Path) -> str:
    return f"sha256:{hashlib.sha256(path.read_bytes()).hexdigest()}"


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BaselineValidationError(f"无法读取 JSON 文件 {path}: {exc}") from exc


def load_jsonl(path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise BaselineValidationError(f"无法读取 canonical 文件 {path}: {exc}") from exc
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            raise BaselineValidationError(f"{path}:{line_number} 不允许空行。")
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise BaselineValidationError(f"{path}:{line_number} 不是有效 JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise BaselineValidationError(f"{path}:{line_number} 必须是 JSON object。")
        rows.append(value)
    return rows


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BaselineValidationError(message)


def parse_date(value: object, *, label: str) -> date:
    require(isinstance(value, str), f"{label} 必须是 ISO date 字符串。")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise BaselineValidationError(f"{label} 不是有效 ISO date。") from exc


def parse_datetime(value: object, *, label: str) -> datetime:
    require(isinstance(value, str), f"{label} 必须是 ISO datetime 字符串。")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise BaselineValidationError(f"{label} 不是有效 ISO datetime。") from exc
    require(parsed.tzinfo is not None, f"{label} 必须带明确时区。")
    return parsed


def validate_scalar(value: object, field: dict[str, object], *, label: str) -> None:
    nullable = field.get("nullable") is True
    if value is None:
        require(nullable, f"{label} 不允许为 null。")
        return
    field_type = field.get("type")
    if field_type == "string":
        require(isinstance(value, str), f"{label} 必须是 string。")
    elif field_type == "boolean":
        require(type(value) is bool, f"{label} 必须是 boolean。")
    elif field_type == "int64":
        require(type(value) is int, f"{label} 必须是 int64 JSON number。")
    elif field_type == "date":
        parse_date(value, label=label)
    elif field_type == "datetime":
        parse_datetime(value, label=label)
    elif isinstance(field_type, str) and field_type.startswith("decimal("):
        require(isinstance(value, str), f"{label} 的 decimal 必须用字符串无损表示。")
        try:
            Decimal(value)
        except InvalidOperation as exc:
            raise BaselineValidationError(f"{label} 不是有效 decimal。") from exc
    else:
        raise BaselineValidationError(f"{label} 使用未知 schema type：{field_type}")


def validate_schema(
    asset_code: str,
    rows: list[dict[str, object]],
    schema: list[dict[str, object]],
) -> None:
    names = [field.get("name") for field in schema]
    require(
        all(isinstance(name, str) and name for name in names), f"{asset_code} schema 字段名无效。"
    )
    require(len(names) == len(set(names)), f"{asset_code} schema 字段名重复。")
    for row_number, row in enumerate(rows, start=1):
        require(
            list(row) == names,
            f"{asset_code} 第 {row_number} 行字段或字段顺序与 schema 不一致。",
        )
        for field in schema:
            name = str(field["name"])
            validate_scalar(row[name], field, label=f"{asset_code}[{row_number}].{name}")


def primary_key_values(
    asset_code: str,
    rows: list[dict[str, object]],
    primary_key: list[str],
) -> list[list[object]]:
    require(primary_key, f"{asset_code} primary_key 不能为空。")
    values = [[row[field] for field in primary_key] for row in rows]
    encoded = [canonical_json(value) for value in values]
    require(len(encoded) == len(set(encoded)), f"{asset_code} canonical 主键不唯一。")
    require(encoded == sorted(encoded), f"{asset_code} canonical 行必须按主键稳定排序。")
    return values


def temporal_ranges(
    asset_code: str,
    rows: list[dict[str, object]],
    semantics: dict[str, object],
) -> dict[str, object]:
    result: dict[str, object] = {}
    for role in ("effective", "known", "ingested"):
        field = semantics.get(role)
        if field is None:
            result[role] = None
            continue
        require(isinstance(field, str) and field, f"{asset_code} {role} 时间字段声明无效。")
        values = [str(row[field]) for row in rows]
        result[role] = {"field": field, "min": min(values), "max": max(values)}
    return result


def coverage(rows: list[dict[str, object]], semantics: dict[str, object]) -> dict[str, object]:
    effective_field = semantics["effective"]
    assert isinstance(effective_field, str)
    effective_dates = sorted({str(row[effective_field])[:10] for row in rows})
    return {
        "markets": sorted({str(row["market"]) for row in rows if "market" in row}),
        "symbols": sorted({str(row["symbol"]) for row in rows if "symbol" in row}),
        "instrument_ids": sorted(
            {str(row["instrument_id"]) for row in rows if "instrument_id" in row}
        ),
        "effective_dates": effective_dates,
    }


def daily_bar_quality(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    invalid = 0
    for row in rows:
        open_price = Decimal(str(row["open"]))
        high = Decimal(str(row["high"]))
        low = Decimal(str(row["low"]))
        close = Decimal(str(row["close"]))
        if low > min(open_price, close) or high < max(open_price, close) or low > high:
            invalid += 1
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed",
            "evidence": {"duplicate_count": 0},
        },
        {
            "check_code": "ohlc_consistency",
            "status": "passed" if invalid == 0 else "failed",
            "evidence": {"invalid_count": invalid},
        },
    ]


def calendar_quality(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    dates = {parse_date(row["trade_date"], label="trade_date") for row in rows}
    missing: list[str] = []
    if dates:
        current = min(dates)
        while current <= max(dates):
            if current not in dates:
                missing.append(current.isoformat())
            current += timedelta(days=1)
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed",
            "evidence": {"duplicate_count": 0},
        },
        {
            "check_code": "natural_date_coverage",
            "status": "passed" if rows and not missing else "failed",
            "evidence": {"missing_count": len(missing), "missing_dates": missing[:20]},
        },
    ]


def trading_status_quality(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    invalid_statuses = sorted(
        {
            str(row["status"])
            for row in rows
            if row["status"] not in {"trading", "suspended", "resumed"}
        }
    )
    covered = {(str(row["instrument_id"]), str(row["effective_at"])[:10]) for row in rows}
    baselines = {
        (str(row["instrument_id"]), str(row["effective_at"])[:10])
        for row in rows
        if str(row["effective_at"])[11:19] == "00:00:00"
    }
    missing = sorted(covered - baselines)
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "point_in_time_unique",
            "status": "passed",
            "evidence": {"duplicate_count": 0},
        },
        {
            "check_code": "allowed_status",
            "status": "passed" if not invalid_statuses else "failed",
            "evidence": {"invalid_statuses": invalid_statuses},
        },
        {
            "check_code": "open_day_instrument_coverage",
            "status": "passed" if rows and not missing else "failed",
            "evidence": {
                "missing_count": len(missing),
                "missing": [
                    {"instrument_id": instrument_id, "trade_date": trade_date}
                    for instrument_id, trade_date in missing
                ],
            },
        },
    ]


def adjustment_factor_quality(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    invalid = [
        [str(row["symbol"]), str(row["trade_date"]), str(row["adj_factor"])]
        for row in rows
        if Decimal(str(row["adj_factor"])) <= 0
    ]
    missing_identity = sum(1 for row in rows if not row["instrument_id"])
    return [
        {
            "check_code": "non_empty",
            "status": "passed" if rows else "failed",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "primary_key_unique",
            "status": "passed",
            "evidence": {"duplicate_count": 0},
        },
        {
            "check_code": "positive_factor",
            "status": "passed" if not invalid else "failed",
            "evidence": {"invalid_count": len(invalid), "invalid": invalid[:20]},
        },
        {
            "check_code": "permanent_identity_coverage",
            "status": "passed" if rows and missing_identity == 0 else "failed",
            "evidence": {"missing_count": missing_identity},
        },
    ]


def corporate_action_quality(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    missing_identity = sum(1 for row in rows if not row["instrument_id"])
    invalid_temporal = sum(
        1
        for row in rows
        if str(row["effective_at"])[:10] != row["ex_date"]
        or parse_datetime(row["known_at"], label="known_at")
        > parse_datetime(row["ingested_at"], label="ingested_at")
    )
    return [
        {
            "check_code": "complete_event_scope",
            "status": "passed",
            "evidence": {"row_count": len(rows)},
        },
        {
            "check_code": "version_identity_unique",
            "status": "passed",
            "evidence": {"duplicate_count": 0},
        },
        {
            "check_code": "permanent_identity_coverage",
            "status": "passed" if missing_identity == 0 else "failed",
            "evidence": {"missing_count": missing_identity},
        },
        {
            "check_code": "point_in_time_fields",
            "status": "passed" if invalid_temporal == 0 else "failed",
            "evidence": {"invalid_count": invalid_temporal},
        },
    ]


QUALITY_CHECKERS = {
    "cn_a_daily_bars": daily_bar_quality,
    "cn_a_trade_calendar": calendar_quality,
    "cn_a_trading_statuses": trading_status_quality,
    "cn_a_adj_factors": adjustment_factor_quality,
    "cn_a_corporate_actions": corporate_action_quality,
}


def derive_asset_evidence(
    asset_code: str,
    asset: dict[str, object],
    rows: list[dict[str, object]],
) -> dict[str, object]:
    schema = asset["schema"]
    primary_key = asset["primary_key"]
    semantics = asset["temporal_semantics"]
    assert isinstance(schema, list)
    assert isinstance(primary_key, list)
    assert isinstance(semantics, dict)
    validate_schema(asset_code, rows, schema)
    key_values = primary_key_values(asset_code, rows, primary_key)
    quality = QUALITY_CHECKERS[asset_code](rows)
    return {
        "row_count": len(rows),
        "canonical_hash": semantic_hash(rows),
        "schema_hash": semantic_hash(schema),
        "primary_key_hash": semantic_hash(key_values),
        "temporal_ranges": temporal_ranges(asset_code, rows, semantics),
        "coverage": coverage(rows, semantics),
        "quality_results": quality,
        "quality_status": (
            "passed" if all(item["status"] == "passed" for item in quality) else "failed"
        ),
    }


def validate_bundle(bundle_dir: Path) -> dict[str, object]:
    manifest_path = bundle_dir / "manifest.json"
    manifest = load_json(manifest_path)
    require(isinstance(manifest, dict), "manifest.json 顶层必须是 object。")
    checksum_path = bundle_dir / "manifest.sha256"
    try:
        expected_manifest_hash = checksum_path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise BaselineValidationError(f"无法读取 {checksum_path}: {exc}") from exc
    require(
        semantic_hash(manifest) == expected_manifest_hash,
        "manifest.json 语义哈希与 manifest.sha256 不一致。",
    )
    require(manifest.get("format_version") == 1, "不支持的 baseline format_version。")
    assets = manifest.get("assets")
    require(isinstance(assets, dict), "manifest.assets 必须是 object。")
    require(set(assets) == EXPECTED_ASSETS, "manifest 必须且只能覆盖五个已验证资产。")
    file_metadata = manifest.get("files")
    require(isinstance(file_metadata, dict), "manifest.files 必须是 object。")

    derived_assets: dict[str, object] = {}
    referenced_files: set[str] = set()
    for asset_code in sorted(EXPECTED_ASSETS):
        asset = assets[asset_code]
        require(isinstance(asset, dict), f"{asset_code} manifest 必须是 object。")
        raw_file = asset.get("raw_file")
        canonical_file = asset.get("canonical_file")
        require(isinstance(raw_file, str), f"{asset_code}.raw_file 缺失。")
        require(isinstance(canonical_file, str), f"{asset_code}.canonical_file 缺失。")
        referenced_files.update({raw_file, canonical_file})
        for relative_path in (raw_file, canonical_file):
            metadata = file_metadata.get(relative_path)
            require(isinstance(metadata, dict), f"{relative_path} 缺少文件元数据。")
            for required_key in (
                "sha256",
                "source",
                "generation_command",
                "temporal_semantics",
                "scope",
            ):
                require(
                    metadata.get(required_key) not in (None, "", {}),
                    f"{relative_path} 缺少 {required_key}。",
                )
            path = bundle_dir / relative_path
            require(path.is_file(), f"基线文件不存在：{relative_path}")
            require(file_hash(path) == metadata["sha256"], f"{relative_path} 文件哈希不一致。")
        raw_value = load_json(bundle_dir / raw_file)
        require(
            isinstance(raw_value, dict) and isinstance(raw_value.get("rows"), list),
            f"{raw_file} 不是固定 RawObject 导出。",
        )
        rows = load_jsonl(bundle_dir / canonical_file)
        derived = derive_asset_evidence(asset_code, asset, rows)
        snapshot = asset.get("snapshot_manifest")
        release = asset.get("release_manifest")
        require(isinstance(snapshot, dict), f"{asset_code} 缺少 snapshot_manifest。")
        require(isinstance(release, dict), f"{asset_code} 缺少 release_manifest。")
        for field, value in derived.items():
            require(
                snapshot.get(field) == value,
                f"{asset_code} snapshot_manifest.{field} 与固定导出不一致。",
            )
        require(
            release.get("snapshot_id") == snapshot.get("snapshot_id"),
            f"{asset_code} Release 未引用当前 Snapshot。",
        )
        require(
            release.get("eligible") is (derived["quality_status"] == "passed"),
            f"{asset_code} Release eligibility 与质量结果不一致。",
        )
        derived_assets[asset_code] = derived
    require(set(file_metadata) == referenced_files, "manifest.files 存在未引用或缺失的基线文件。")
    return {
        "manifest_hash": semantic_hash(manifest),
        "assets": derived_assets,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="校验数据平台 golden baseline。")
    parser.add_argument("--bundle", type=Path, required=True, help="golden baseline 目录。")
    parser.add_argument(
        "--emit-hashes",
        action="store_true",
        help="校验成功后输出 manifest 与各资产 canonical hash。",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        result = validate_bundle(args.bundle.resolve())
    except BaselineValidationError as exc:
        print(f"golden baseline 校验失败：{exc}", file=sys.stderr)
        return 1
    if args.emit_hashes:
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2))
    else:
        print("golden baseline 校验通过。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
