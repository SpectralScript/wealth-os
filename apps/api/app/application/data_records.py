from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.time import now_china
from app.models import DataItemRecord, DataLineageEvent, DataQualityIssue
from app.schemas.datahub import (
    DataItemRecordListRead,
    DataItemRecordRead,
    DataLineageEventRead,
    DataQualityIssueRead,
)


class DataQualityIssueNotFoundError(LookupError):
    """数据质量问题不存在。"""


class InvalidDataItemKeyFilterError(ValueError):
    """通用数据项 key 过滤条件不合法。"""


def query_quality_issues(
    db: Session,
    *,
    status_filter: str | None,
    severity: str | None,
    dataset: str | None,
    symbol: str | None,
    limit: int,
) -> list[DataQualityIssueRead]:
    statement = select(DataQualityIssue).order_by(DataQualityIssue.created_at.desc()).limit(limit)
    if status_filter is not None:
        statement = statement.where(DataQualityIssue.status == status_filter)
    if severity is not None:
        statement = statement.where(DataQualityIssue.severity == severity)
    if dataset is not None:
        statement = statement.where(DataQualityIssue.dataset == dataset)
    if symbol is not None:
        statement = statement.where(DataQualityIssue.symbol == symbol)
    return [DataQualityIssueRead.model_validate(issue) for issue in db.scalars(statement)]


def resolve_quality_issue_by_id(
    db: Session,
    *,
    issue_id: str,
    resolved_by: str,
) -> DataQualityIssueRead:
    issue = db.get(DataQualityIssue, issue_id)
    if issue is None:
        raise DataQualityIssueNotFoundError(issue_id)
    issue.status = "RESOLVED"
    issue.resolved_by = resolved_by
    issue.resolved_at = now_china()
    db.commit()
    db.refresh(issue)
    return DataQualityIssueRead.model_validate(issue)


def query_data_item_records(
    db: Session,
    *,
    data_item_code: str,
    provider_code: str | None,
    raw_key_filters: list[str],
    limit: int,
    offset: int,
) -> DataItemRecordListRead:
    statement = (
        select(DataItemRecord)
        .where(DataItemRecord.data_item_code == data_item_code)
        .order_by(
            DataItemRecord.known_at.desc(),
            DataItemRecord.ingested_at.desc(),
            DataItemRecord.created_at.desc(),
        )
    )
    if provider_code is not None:
        statement = statement.where(DataItemRecord.provider_code == provider_code)

    key_filters = parse_data_item_key_filters(raw_key_filters)
    matched = [
        record
        for record in db.scalars(statement)
        if data_item_record_matches_key_filters(record, key_filters)
    ]
    paged = matched[offset : offset + limit]
    return DataItemRecordListRead(
        items=[DataItemRecordRead.model_validate(record) for record in paged],
        total=len(matched),
        limit=limit,
        offset=offset,
    )


def parse_data_item_key_filters(raw_filters: list[str]) -> dict[str, str]:
    filters: dict[str, str] = {}
    for raw_filter in raw_filters:
        if "=" not in raw_filter:
            raise InvalidDataItemKeyFilterError("key 参数格式应为 field=value。")
        field, value = raw_filter.split("=", maxsplit=1)
        field = field.strip()
        if not field:
            raise InvalidDataItemKeyFilterError("key 参数字段名不能为空。")
        filters[field] = value.strip()
    return filters


def data_item_record_matches_key_filters(
    record: DataItemRecord,
    key_filters: dict[str, str],
) -> bool:
    return all(
        str(record.record_key.get(field, "")) == value for field, value in key_filters.items()
    )


def query_lineage_events(
    db: Session,
    *,
    dataset: str | None,
    source_provider: str | None,
    target_table: str | None,
    limit: int,
) -> list[DataLineageEventRead]:
    statement = select(DataLineageEvent).order_by(DataLineageEvent.created_at.desc()).limit(limit)
    if dataset is not None:
        statement = statement.where(DataLineageEvent.dataset == dataset)
    if source_provider is not None:
        statement = statement.where(DataLineageEvent.source_provider == source_provider)
    if target_table is not None:
        statement = statement.where(DataLineageEvent.target_table == target_table)
    return [DataLineageEventRead.model_validate(event) for event in db.scalars(statement)]
