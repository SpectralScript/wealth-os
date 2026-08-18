"""WealthQuant 迁移生产目标的强制只读盘点。"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import boto3
import psycopg
from botocore.config import Config
from psycopg import sql
from psycopg.rows import dict_row

from app.core.config import Settings

REPORT_SCHEMA_VERSION = "wealth-os.wealth-quant-migration-readonly-inventory/v1"
AUDIT_APPLICATION_NAME = "wealth-os-m6-readonly-inventory"
DEFAULT_STATEMENT_TIMEOUT_MS = 15_000
DEFAULT_LOCK_TIMEOUT_MS = 1_000
MAX_OBSERVATION_SECONDS = 300
MAX_OBJECTS_LIMIT = 1_000_000
MAX_REFERENCES_LIMIT = 1_000_000

PUBLIC_TABLES = frozenset(
    {
        "accounts",
        "account_ledger_snapshots",
        "backtest_equity_points",
        "backtest_reports",
        "backtest_runs",
        "backtest_trades",
        "corporate_actions",
        "exchanges",
        "factor_definitions",
        "factor_model_releases",
        "fx_rate_ledger_snapshots",
        "instruments",
        "instrument_classifications",
        "instrument_identifiers",
        "instrument_trading_statuses",
        "market_calendars",
        "market_rules",
        "market_sessions",
        "markets",
        "performance_daily",
        "portfolio_ledger_snapshots",
        "portfolio_optimization_runs",
        "portfolios",
        "position_ledger_snapshots",
        "position_lot_ledger_snapshots",
        "position_lots",
        "positions",
        "research_runs",
        "risk_budgets",
        "risk_check_results",
        "risk_rules",
        "risk_snapshots",
        "run_artifacts",
        "signals",
        "strategies",
        "strategy_health_alert_deliveries",
        "strategy_health_checks",
        "strategy_health_scan_runs",
        "strategy_runs",
        "strategy_version_promotions",
        "strategy_versions",
    }
)
TIME_COLUMN_NAMES = frozenset(
    {
        "as_of",
        "created_at",
        "effective_at",
        "effective_end",
        "effective_start",
        "end_date",
        "finished_at",
        "ingested_at",
        "ingested_end",
        "ingested_start",
        "known_at",
        "known_end",
        "known_start",
        "occurred_at",
        "published_at",
        "requested_at",
        "responded_at",
        "started_at",
        "start_date",
        "updated_at",
    }
)
REFERENCE_COLUMN_NAMES = frozenset(
    {
        "manifest_uri",
        "object_key",
        "object_uri",
        "partition_manifest_uri",
        "storage_key",
        "uri",
    }
)
S3_INVENTORY_PREFIXES = (
    ".staging/",
    "raw/sha256/",
    "source_replica/partitions/sha256/",
    "standard/partitions/sha256/",
    "canonical/",
    "snapshots/standard/sha256/",
    "snapshots/manifests/sha256/",
    "exports/",
    "research/",
)
CONTENT_HASH_PATTERN = re.compile(r"(?:^|/)([0-9a-f]{64})(?=[./-]|$)")
WRITE_QUERY_PATTERN = (
    r"^\s*(insert|update|delete|merge|copy|create|alter|drop|truncate|grant|revoke|"
    r"vacuum|reindex|refresh|call)\M"
)


class MigrationInventoryError(RuntimeError):
    """只读盘点无法在安全边界内完成。"""


@dataclass(frozen=True)
class DatabaseCollection:
    report: dict[str, Any]
    object_references: frozenset[str]
    references_complete: bool


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _canonical_hash(value: dict[str, Any]) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _database_target_fingerprint(database_url: str) -> str:
    parsed = urlsplit(database_url)
    hostname = parsed.hostname or ""
    port = f":{parsed.port}" if parsed.port is not None else ""
    sanitized = urlunsplit(
        (
            parsed.scheme,
            f"{hostname}{port}",
            parsed.path,
            "",
            "",
        )
    )
    return _fingerprint(sanitized)


def _object_target_fingerprint(settings: Settings) -> str | None:
    if settings.artifact_storage_backend != "s3" or not settings.artifact_s3_endpoint_url:
        return None
    parsed = urlsplit(settings.artifact_s3_endpoint_url)
    endpoint = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    return _fingerprint(f"{endpoint}|{settings.artifact_s3_bucket}")


def build_preflight_report(settings: Settings) -> dict[str, Any]:
    database_ready = settings.database_url.startswith(("postgresql://", "postgresql+psycopg://"))
    object_ready = bool(
        settings.artifact_storage_backend == "s3"
        and settings.artifact_s3_endpoint_url
        and settings.artifact_s3_bucket
        and settings.artifact_s3_access_key
        and settings.artifact_s3_secret_key
    )
    blockers: list[str] = []
    if settings.environment not in {"staging", "production"}:
        blockers.append("APP_ENV 不是 staging 或 production。")
    if not database_ready:
        blockers.append("DATABASE_URL 不是 PostgreSQL 目标。")
    if not object_ready:
        blockers.append("S3 只读盘点配置不完整。")
    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": _utc_now(),
        "environment": settings.environment,
        "status": "READY" if not blockers else "BLOCKED_NO_TARGET",
        "database": {
            "configured": database_ready,
            "target_fingerprint": (
                _database_target_fingerprint(settings.database_url) if database_ready else None
            ),
        },
        "object_storage": {
            "backend": settings.artifact_storage_backend,
            "configured": object_ready,
            "target_fingerprint": _object_target_fingerprint(settings),
        },
        "secret_presence": {
            "artifact_access_key": bool(settings.artifact_s3_access_key),
            "artifact_secret_key": bool(settings.artifact_s3_secret_key),
            "data_source_credential_secret": bool(settings.data_source_credential_secret),
            "data_query_receipt_signing_secret": bool(
                settings.data_query_receipt_signing_secret
            ),
        },
        "blockers": blockers,
        "secret_values_emitted": False,
    }


def _is_relevant_table(schema_name: str, table_name: str) -> bool:
    return schema_name == "data_platform" or (
        schema_name == "public" and table_name in PUBLIC_TABLES
    )


def _fetch_all(
    connection: Any,
    query: str | sql.Composable,
    parameters: tuple[object, ...] = (),
) -> list[dict[str, Any]]:
    with connection.cursor() as cursor:
        cursor.execute(query, parameters)
        return [dict(row) for row in cursor.fetchall()]


def _fetch_one(
    connection: Any,
    query: str | sql.Composable,
    parameters: tuple[object, ...] = (),
) -> dict[str, Any]:
    rows = _fetch_all(connection, query, parameters)
    if len(rows) != 1:
        raise MigrationInventoryError("只读查询未返回唯一结果。")
    return rows[0]


def _safe_query_error(exc: BaseException) -> dict[str, str | None]:
    return {
        "error_type": type(exc).__name__,
        "sqlstate": getattr(exc, "sqlstate", None),
    }


def _catalog_tables(connection: Any) -> list[dict[str, Any]]:
    rows = _fetch_all(
        connection,
        """
        SELECT
          n.nspname AS schema_name,
          c.relname AS table_name,
          c.reltuples::bigint AS estimated_rows,
          pg_relation_size(c.oid)::bigint AS table_bytes,
          pg_indexes_size(c.oid)::bigint AS index_bytes,
          pg_total_relation_size(c.oid)::bigint AS total_bytes
        FROM pg_class AS c
        JOIN pg_namespace AS n ON n.oid = c.relnamespace
        WHERE c.relkind IN ('r', 'p')
          AND n.nspname IN ('public', 'data_platform')
        ORDER BY n.nspname, c.relname
        """,
    )
    return [
        row
        for row in rows
        if _is_relevant_table(str(row["schema_name"]), str(row["table_name"]))
    ]


def _catalog_columns(connection: Any) -> dict[tuple[str, str], list[dict[str, Any]]]:
    rows = _fetch_all(
        connection,
        """
        SELECT
          table_schema AS schema_name,
          table_name,
          column_name,
          data_type,
          is_nullable
        FROM information_schema.columns
        WHERE table_schema IN ('public', 'data_platform')
        ORDER BY table_schema, table_name, ordinal_position
        """,
    )
    result: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key = (str(row["schema_name"]), str(row["table_name"]))
        if _is_relevant_table(*key):
            result[key].append(row)
    return dict(result)


def _measure_table(
    connection: Any,
    *,
    schema_name: str,
    table_name: str,
    columns: list[dict[str, Any]],
    exact_counts: bool,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "exact_row_count": None,
        "time_ranges": {},
        "nullable_reference_counts": {},
        "measurement_status": "ESTIMATE_ONLY",
    }
    if not exact_counts:
        return result
    table_identifier = sql.Identifier(schema_name, table_name)
    try:
        count_row = _fetch_one(
            connection,
            sql.SQL("SELECT COUNT(*)::bigint AS row_count FROM {}").format(table_identifier),
        )
        result["exact_row_count"] = int(count_row["row_count"])

        time_columns = [
            str(column["column_name"])
            for column in columns
            if str(column["column_name"]) in TIME_COLUMN_NAMES
            and str(column["data_type"])
            in {"date", "timestamp with time zone", "timestamp without time zone"}
        ]
        for column_name in time_columns:
            row = _fetch_one(
                connection,
                sql.SQL(
                    "SELECT MIN({column})::text AS minimum, "
                    "MAX({column})::text AS maximum FROM {table}"
                ).format(
                    column=sql.Identifier(column_name),
                    table=table_identifier,
                ),
            )
            result["time_ranges"][column_name] = {
                "minimum": row["minimum"],
                "maximum": row["maximum"],
            }

        nullable_reference_columns = [
            str(column["column_name"])
            for column in columns
            if str(column["column_name"]) in REFERENCE_COLUMN_NAMES
            and str(column["is_nullable"]) == "YES"
        ]
        for column_name in nullable_reference_columns:
            row = _fetch_one(
                connection,
                sql.SQL(
                    "SELECT COUNT(*) FILTER (WHERE {column} IS NULL)::bigint AS null_count "
                    "FROM {table}"
                ).format(
                    column=sql.Identifier(column_name),
                    table=table_identifier,
                ),
            )
            result["nullable_reference_counts"][column_name] = int(row["null_count"])
        result["measurement_status"] = "EXACT"
    except psycopg.Error as exc:
        result["measurement_status"] = "FAILED"
        result["error"] = _safe_query_error(exc)
    return result


def _foreign_keys(connection: Any) -> list[dict[str, Any]]:
    rows = _fetch_all(
        connection,
        """
        SELECT
          con.conname AS constraint_name,
          child_ns.nspname AS child_schema,
          child.relname AS child_table,
          parent_ns.nspname AS parent_schema,
          parent.relname AS parent_table,
          array_agg(child_att.attname ORDER BY keys.ordinality) AS child_columns,
          array_agg(parent_att.attname ORDER BY keys.ordinality) AS parent_columns
        FROM pg_constraint AS con
        JOIN pg_class AS child ON child.oid = con.conrelid
        JOIN pg_namespace AS child_ns ON child_ns.oid = child.relnamespace
        JOIN pg_class AS parent ON parent.oid = con.confrelid
        JOIN pg_namespace AS parent_ns ON parent_ns.oid = parent.relnamespace
        CROSS JOIN LATERAL unnest(con.conkey, con.confkey)
          WITH ORDINALITY AS keys(child_attnum, parent_attnum, ordinality)
        JOIN pg_attribute AS child_att
          ON child_att.attrelid = child.oid AND child_att.attnum = keys.child_attnum
        JOIN pg_attribute AS parent_att
          ON parent_att.attrelid = parent.oid AND parent_att.attnum = keys.parent_attnum
        WHERE con.contype = 'f'
          AND child_ns.nspname IN ('public', 'data_platform')
        GROUP BY
          con.conname,
          child_ns.nspname,
          child.relname,
          parent_ns.nspname,
          parent.relname
        ORDER BY child_ns.nspname, child.relname, con.conname
        """,
    )
    return [
        row
        for row in rows
        if _is_relevant_table(str(row["child_schema"]), str(row["child_table"]))
    ]


def _measure_orphans(
    connection: Any,
    foreign_keys: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for foreign_key in foreign_keys:
        child_columns = [str(value) for value in foreign_key["child_columns"]]
        parent_columns = [str(value) for value in foreign_key["parent_columns"]]
        not_null = sql.SQL(" AND ").join(
            sql.SQL("child.{} IS NOT NULL").format(sql.Identifier(column))
            for column in child_columns
        )
        join_predicate = sql.SQL(" AND ").join(
            sql.SQL("parent.{parent} = child.{child}").format(
                parent=sql.Identifier(parent),
                child=sql.Identifier(child),
            )
            for child, parent in zip(child_columns, parent_columns, strict=True)
        )
        query = sql.SQL(
            "SELECT COUNT(*)::bigint AS orphan_count "
            "FROM {child_table} AS child "
            "WHERE {not_null} AND NOT EXISTS ("
            "SELECT 1 FROM {parent_table} AS parent WHERE {join_predicate})"
        ).format(
            child_table=sql.Identifier(
                str(foreign_key["child_schema"]), str(foreign_key["child_table"])
            ),
            parent_table=sql.Identifier(
                str(foreign_key["parent_schema"]), str(foreign_key["parent_table"])
            ),
            not_null=not_null,
            join_predicate=join_predicate,
        )
        result: dict[str, Any] = {
            "constraint": str(foreign_key["constraint_name"]),
            "child": f"{foreign_key['child_schema']}.{foreign_key['child_table']}",
            "parent": f"{foreign_key['parent_schema']}.{foreign_key['parent_table']}",
            "orphan_count": None,
        }
        try:
            row = _fetch_one(connection, query)
            result["orphan_count"] = int(row["orphan_count"])
        except psycopg.Error as exc:
            result["error"] = _safe_query_error(exc)
        results.append(result)
    return results


def _normalize_object_reference(value: str, bucket: str) -> str | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlsplit(cleaned)
    if parsed.scheme == "s3":
        if parsed.netloc != bucket:
            return None
        return parsed.path.lstrip("/") or None
    if parsed.scheme in {"http", "https"}:
        return parsed.path.lstrip("/") or None
    if parsed.scheme:
        return None
    return cleaned.lstrip("/") or None


def _collect_object_references(
    connection: Any,
    *,
    columns_by_table: dict[tuple[str, str], list[dict[str, Any]]],
    bucket: str,
    max_references: int,
) -> tuple[frozenset[str], bool, dict[str, Any]]:
    references: set[str] = set()
    scanned_columns = 0
    unparseable = 0
    truncated = False
    for (schema_name, table_name), columns in sorted(columns_by_table.items()):
        for column in columns:
            column_name = str(column["column_name"])
            if column_name not in REFERENCE_COLUMN_NAMES:
                continue
            scanned_columns += 1
            remaining = max_references - len(references)
            if remaining <= 0:
                truncated = True
                break
            query = sql.SQL(
                "SELECT DISTINCT {column}::text AS value FROM {table} "
                "WHERE {column} IS NOT NULL LIMIT %s"
            ).format(
                column=sql.Identifier(column_name),
                table=sql.Identifier(schema_name, table_name),
            )
            rows = _fetch_all(connection, query, (remaining + 1,))
            if len(rows) > remaining:
                rows = rows[:remaining]
                truncated = True
            for row in rows:
                normalized = _normalize_object_reference(str(row["value"]), bucket)
                if normalized is None:
                    unparseable += 1
                else:
                    references.add(normalized)
            if truncated:
                break
        if truncated:
            break
    summary = {
        "scanned_reference_columns": scanned_columns,
        "distinct_reference_count": len(references),
        "unparseable_reference_count": unparseable,
        "truncated": truncated,
    }
    return frozenset(references), not truncated, summary


def _database_counters(connection: Any) -> dict[str, Any]:
    return _fetch_one(
        connection,
        """
        SELECT
          xact_commit::bigint,
          xact_rollback::bigint,
          tup_inserted::bigint,
          tup_updated::bigint,
          tup_deleted::bigint,
          stats_reset::text
        FROM pg_stat_database
        WHERE datname = current_database()
        """,
    )


def _active_writer_sessions(connection: Any) -> list[dict[str, Any]]:
    rows = _fetch_all(
        connection,
        """
        SELECT
          COALESCE(NULLIF(application_name, ''), '<unset>') AS application_name,
          usename AS database_role,
          state,
          COUNT(*)::bigint AS session_count,
          MIN(xact_start)::text AS earliest_transaction_start,
          MIN(query_start)::text AS earliest_query_start
        FROM pg_stat_activity
        WHERE datname = current_database()
          AND pid <> pg_backend_pid()
          AND (backend_xid IS NOT NULL OR (state = 'active' AND query ~* %s))
        GROUP BY application_name, usename, state
        ORDER BY application_name, usename, state
        """,
        (WRITE_QUERY_PATTERN,),
    )
    return rows


def _observe_writers(connection: Any, seconds: int) -> dict[str, Any]:
    before = _database_counters(connection)
    samples = _active_writer_sessions(connection)
    if seconds:
        time.sleep(seconds)
    after = _database_counters(connection)
    if seconds:
        samples.extend(_active_writer_sessions(connection))
    unique_samples = {
        json.dumps(sample, sort_keys=True, default=str): sample for sample in samples
    }
    counter_names = ("xact_commit", "xact_rollback", "tup_inserted", "tup_updated", "tup_deleted")
    deltas = {
        name: int(after[name]) - int(before[name])
        for name in counter_names
    }
    return {
        "observation_seconds": seconds,
        "counter_before": before,
        "counter_after": after,
        "counter_delta": deltas,
        "active_writer_sessions": list(unique_samples.values()),
        "writer_activity_observed": bool(
            unique_samples
            or deltas["tup_inserted"]
            or deltas["tup_updated"]
            or deltas["tup_deleted"]
        ),
    }


def collect_postgresql_inventory(
    database_url: str,
    *,
    bucket: str,
    exact_counts: bool,
    observe_seconds: int,
    max_references: int,
    statement_timeout_ms: int = DEFAULT_STATEMENT_TIMEOUT_MS,
) -> DatabaseCollection:
    if not database_url.startswith(("postgresql://", "postgresql+psycopg://")):
        raise MigrationInventoryError("M6.1 只允许盘点 PostgreSQL 目标。")
    if not 0 <= observe_seconds <= MAX_OBSERVATION_SECONDS:
        raise MigrationInventoryError(
            f"observe_seconds 必须位于 0 到 {MAX_OBSERVATION_SECONDS}。"
        )
    if not 1 <= max_references <= MAX_REFERENCES_LIMIT:
        raise MigrationInventoryError(
            f"max_references 必须位于 1 到 {MAX_REFERENCES_LIMIT}。"
        )
    if not 1_000 <= statement_timeout_ms <= 120_000:
        raise MigrationInventoryError("statement_timeout_ms 必须位于 1000 到 120000。")

    normalized_url = database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    options = (
        "-c default_transaction_read_only=on "
        f"-c statement_timeout={statement_timeout_ms} "
        f"-c lock_timeout={DEFAULT_LOCK_TIMEOUT_MS} "
        "-c idle_in_transaction_session_timeout=5000"
    )
    connection = psycopg.connect(
        normalized_url,
        autocommit=True,
        connect_timeout=10,
        application_name=AUDIT_APPLICATION_NAME,
        options=options,
        row_factory=dict_row,
    )
    try:
        protection = _fetch_one(
            connection,
            """
            SELECT
              current_setting('transaction_read_only') AS transaction_read_only,
              current_setting('default_transaction_read_only') AS default_transaction_read_only,
              pg_is_in_recovery() AS is_replica,
              current_user AS database_role,
              pg_has_role(current_user, 'pg_read_all_stats', 'MEMBER') AS has_pg_read_all_stats
            """,
        )
        if protection["transaction_read_only"] != "on" or protection[
            "default_transaction_read_only"
        ] != "on":
            raise MigrationInventoryError("PostgreSQL 会话未强制进入只读模式。")

        catalog_tables = _catalog_tables(connection)
        columns_by_table = _catalog_columns(connection)
        table_reports: list[dict[str, Any]] = []
        for table in catalog_tables:
            schema_name = str(table["schema_name"])
            table_name = str(table["table_name"])
            measurements = _measure_table(
                connection,
                schema_name=schema_name,
                table_name=table_name,
                columns=columns_by_table.get((schema_name, table_name), []),
                exact_counts=exact_counts,
            )
            table_reports.append({**table, **measurements})

        foreign_key_reports = (
            _measure_orphans(connection, _foreign_keys(connection)) if exact_counts else []
        )
        references, references_complete, reference_summary = _collect_object_references(
            connection,
            columns_by_table=columns_by_table,
            bucket=bucket,
            max_references=max_references,
        )
        writer_observation = _observe_writers(connection, observe_seconds)
        failed_tables = sum(
            table["measurement_status"] == "FAILED" for table in table_reports
        )
        orphan_failures = sum("error" in item for item in foreign_key_reports)
        complete = bool(
            exact_counts
            and observe_seconds >= 30
            and not failed_tables
            and not orphan_failures
            and references_complete
        )
        report = {
            "target_fingerprint": _database_target_fingerprint(database_url),
            "session_protection": protection,
            "exact_counts_requested": exact_counts,
            "catalog_table_count": len(table_reports),
            "tables": table_reports,
            "foreign_key_orphans": foreign_key_reports,
            "object_references": reference_summary,
            "writer_observation": writer_observation,
            "status": "COMPLETE" if complete else "PARTIAL",
            "failed_table_measurements": failed_tables,
            "failed_orphan_measurements": orphan_failures,
        }
        return DatabaseCollection(report, references, references_complete)
    except psycopg.Error as exc:
        raise MigrationInventoryError(
            f"PostgreSQL 只读盘点失败：{_safe_query_error(exc)}。"
        ) from exc
    finally:
        connection.close()


def build_s3_client(settings: Settings) -> Any:
    if settings.artifact_storage_backend != "s3":
        raise MigrationInventoryError("对象盘点要求 ARTIFACT_STORAGE_BACKEND=s3。")
    if not settings.artifact_s3_endpoint_url or not settings.artifact_s3_access_key:
        raise MigrationInventoryError("对象盘点缺少 S3 endpoint 或 access key。")
    if settings.artifact_s3_secret_key is None:
        raise MigrationInventoryError("对象盘点缺少 S3 secret key。")
    return boto3.client(
        "s3",
        endpoint_url=settings.artifact_s3_endpoint_url,
        region_name=settings.artifact_s3_region,
        aws_access_key_id=settings.artifact_s3_access_key,
        aws_secret_access_key=settings.artifact_s3_secret_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            connect_timeout=5,
            read_timeout=15,
            retries={"max_attempts": 2, "mode": "standard"},
            max_pool_connections=1,
        ),
    )


def _join_prefix(base_prefix: str, prefix: str) -> str:
    normalized_base = base_prefix.strip("/")
    return f"{normalized_base}/{prefix}" if normalized_base else prefix


def _expected_sha256_from_key(key: str) -> str | None:
    marker = "sha256/"
    marker_index = key.find(marker)
    if marker_index < 0:
        return None
    match = CONTENT_HASH_PATTERN.search(key[marker_index + len(marker) :])
    return match.group(1) if match else None


def _read_sample(
    client: Any,
    *,
    bucket: str,
    key: str,
    size: int,
    max_bytes: int,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "key_fingerprint": _fingerprint(key),
        "size_bytes": size,
        "read": False,
        "sha256_matches_key": None,
    }
    if size > max_bytes:
        result["skip_reason"] = "OBJECT_EXCEEDS_SAMPLE_LIMIT"
        return result
    try:
        response = client.get_object(Bucket=bucket, Key=key)
        body = response["Body"]
        payload = body.read(max_bytes + 1)
        close = getattr(body, "close", None)
        if callable(close):
            close()
        if len(payload) != size or len(payload) > max_bytes:
            result["skip_reason"] = "BODY_SIZE_MISMATCH"
            return result
        actual = hashlib.sha256(payload).hexdigest()
        expected = _expected_sha256_from_key(key)
        result["read"] = True
        result["content_sha256"] = actual
        result["sha256_matches_key"] = actual == expected if expected is not None else None
    except Exception as exc:  # boto3 的运行时异常没有稳定公共基类
        result["error_type"] = type(exc).__name__
    return result


def collect_s3_inventory(
    client: Any,
    *,
    bucket: str,
    base_prefix: str,
    referenced_keys: frozenset[str],
    references_complete: bool,
    max_objects: int,
    sample_per_prefix: int,
    sample_max_bytes: int,
) -> dict[str, Any]:
    if not 1 <= max_objects <= MAX_OBJECTS_LIMIT:
        raise MigrationInventoryError(f"max_objects 必须位于 1 到 {MAX_OBJECTS_LIMIT}。")
    if not 0 <= sample_per_prefix <= 10:
        raise MigrationInventoryError("sample_per_prefix 必须位于 0 到 10。")
    if not 1_024 <= sample_max_bytes <= 64 * 1024 * 1024:
        raise MigrationInventoryError("sample_max_bytes 必须位于 1 KiB 到 64 MiB。")

    all_keys: set[str] = set()
    prefix_reports: list[dict[str, Any]] = []
    truncated = False
    for logical_prefix in S3_INVENTORY_PREFIXES:
        actual_prefix = _join_prefix(base_prefix, logical_prefix)
        continuation_token: str | None = None
        object_count = 0
        total_bytes = 0
        oldest: str | None = None
        newest: str | None = None
        samples: list[dict[str, Any]] = []
        while True:
            request: dict[str, Any] = {
                "Bucket": bucket,
                "Prefix": actual_prefix,
                "MaxKeys": 1_000,
            }
            if continuation_token is not None:
                request["ContinuationToken"] = continuation_token
            response = client.list_objects_v2(**request)
            contents = response.get("Contents", [])
            for item in contents:
                key = str(item["Key"])
                size = int(item["Size"])
                last_modified_raw = item.get("LastModified")
                last_modified = (
                    last_modified_raw.astimezone(UTC).isoformat().replace("+00:00", "Z")
                    if isinstance(last_modified_raw, datetime)
                    else None
                )
                if len(all_keys) >= max_objects:
                    truncated = True
                    break
                all_keys.add(key)
                object_count += 1
                total_bytes += size
                if last_modified is not None:
                    oldest = min(oldest, last_modified) if oldest else last_modified
                    newest = max(newest, last_modified) if newest else last_modified
                if len(samples) < sample_per_prefix:
                    samples.append(
                        _read_sample(
                            client,
                            bucket=bucket,
                            key=key,
                            size=size,
                            max_bytes=sample_max_bytes,
                        )
                    )
            if truncated or not response.get("IsTruncated"):
                break
            token = response.get("NextContinuationToken")
            if not isinstance(token, str) or not token:
                raise MigrationInventoryError("S3 分页响应缺少 continuation token。")
            continuation_token = token
        prefix_reports.append(
            {
                "prefix": logical_prefix,
                "object_count": object_count,
                "total_bytes": total_bytes,
                "oldest_last_modified": oldest,
                "newest_last_modified": newest,
                "samples": samples,
            }
        )
        if truncated:
            break

    missing_references = referenced_keys - all_keys
    orphan_candidates = (
        all_keys - referenced_keys if references_complete and not truncated else set()
    )
    sample_failures = sum(
        not sample.get("read") and "skip_reason" not in sample
        for prefix in prefix_reports
        for sample in prefix["samples"]
    )
    hash_mismatches = sum(
        sample.get("sha256_matches_key") is False
        for prefix in prefix_reports
        for sample in prefix["samples"]
    )
    complete = bool(
        not truncated
        and references_complete
        and not sample_failures
        and not hash_mismatches
    )
    return {
        "status": "COMPLETE" if complete else "PARTIAL",
        "bucket_fingerprint": _fingerprint(bucket),
        "base_prefix_fingerprint": _fingerprint(base_prefix.strip("/")),
        "listed_object_count": len(all_keys),
        "listed_total_bytes": sum(int(prefix["total_bytes"]) for prefix in prefix_reports),
        "prefixes": prefix_reports,
        "truncated": truncated,
        "reference_coverage_complete": references_complete,
        "referenced_object_count": len(referenced_keys),
        "missing_reference_count": len(missing_references),
        "orphan_candidate_count": (
            len(orphan_candidates) if references_complete and not truncated else None
        ),
        "orphan_candidates_are_deletion_authority": False,
        "sample_failure_count": sample_failures,
        "sample_hash_mismatch_count": hash_mismatches,
    }


def build_inventory_report(
    settings: Settings,
    *,
    scope: str,
    exact_counts: bool,
    observe_seconds: int,
    max_references: int,
    max_objects: int,
    sample_per_prefix: int,
    sample_max_bytes: int,
    object_base_prefix: str,
) -> dict[str, Any]:
    if scope not in {"database", "objects", "all"}:
        raise MigrationInventoryError("scope 必须是 database、objects 或 all。")
    preflight = build_preflight_report(settings)
    if settings.environment not in {"staging", "production"}:
        raise MigrationInventoryError("生产只读盘点只允许 APP_ENV=staging 或 production。")

    database: DatabaseCollection | None = None
    if scope in {"database", "all"}:
        database = collect_postgresql_inventory(
            settings.database_url,
            bucket=settings.artifact_s3_bucket,
            exact_counts=exact_counts,
            observe_seconds=observe_seconds,
            max_references=max_references,
        )

    object_report: dict[str, Any] | None = None
    if scope in {"objects", "all"}:
        client = build_s3_client(settings)
        object_report = collect_s3_inventory(
            client,
            bucket=settings.artifact_s3_bucket,
            base_prefix=object_base_prefix,
            referenced_keys=database.object_references if database else frozenset(),
            references_complete=database.references_complete if database else False,
            max_objects=max_objects,
            sample_per_prefix=sample_per_prefix,
            sample_max_bytes=sample_max_bytes,
        )

    component_statuses = [
        component["status"]
        for component in (database.report if database else None, object_report)
        if component is not None
    ]
    status = (
        "COMPLETE"
        if component_statuses and set(component_statuses) == {"COMPLETE"}
        else "PARTIAL"
    )
    report: dict[str, Any] = {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": _utc_now(),
        "environment": settings.environment,
        "scope": scope,
        "mode": "FORCED_READ_ONLY",
        "status": status,
        "protections": {
            "postgres_default_transaction_read_only": True,
            "bounded_statement_timeout": True,
            "bounded_lock_timeout": True,
            "s3_operations": ["ListObjectsV2", "GetObject"],
            "s3_write_operations": [],
            "secret_values_emitted": False,
            "orphan_candidates_are_deletion_authority": False,
        },
        "preflight": preflight,
        "database": database.report if database else None,
        "object_storage": object_report,
    }
    report["evidence_sha256"] = _canonical_hash(report)
    return report


__all__ = [
    "DatabaseCollection",
    "MigrationInventoryError",
    "REPORT_SCHEMA_VERSION",
    "build_inventory_report",
    "build_preflight_report",
    "collect_postgresql_inventory",
    "collect_s3_inventory",
]
