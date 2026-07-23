from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.data_jobs import provider_has_saved_tushare_token
from app.core.config import get_settings
from app.core.time import now_china
from app.datahub.catalog.control_plane import (
    DATA_DIMENSION_BY_CODE,
    DATA_DIMENSION_CATEGORY_CATALOG,
    DATASET_CATALOG,
    DATASET_CATALOG_BY_CODE,
    DATASET_SLA_HOURS,
    PROVIDER_CATALOG_BY_CODE,
    STOCK_RESEARCH_DIMENSION_CATEGORY_CODES,
    SUPPORTED_DATA_DIMENSION_DATASET_CODES,
    DataDimensionCatalog,
)
from app.models import (
    DataJob,
    DataProviderHealth,
    DataProviderRecord,
    DataQualityIssue,
    DataSourceSelection,
)
from app.schemas.datahub import (
    DataDatasetCatalogItemRead,
    DataDimensionCatalogRead,
    DataDimensionCategoryRead,
    DataDimensionItemRead,
    DataDimensionQualitySummaryRead,
    DataDimensionSourceRead,
    DataDimensionStatusCountsRead,
    DataJobRead,
    DataOverviewDatasetRead,
    DataOverviewRead,
    DataOverviewSummaryRead,
)

ATTENTION_DIMENSION_STATUSES = {"blocked", "degraded", "failed", "stale"}


@dataclass(frozen=True)
class DataHubOverviewInputs:
    providers: list[DataProviderRecord]
    provider_by_code: dict[str, DataProviderRecord]
    health_by_provider: dict[str, DataProviderHealth]
    selections: list[DataSourceSelection]
    jobs: list[DataJob]
    open_issues: list[DataQualityIssue]


@dataclass(frozen=True)
class DatasetFreshness:
    status: str
    reason: str
    sla_hours: int | None
    stale_after_at: datetime | None


@dataclass(frozen=True)
class DataHubAggregationIndexes:
    dataset_by_code: dict[str, DataOverviewDatasetRead]
    jobs_by_dataset: dict[str, list[DataJob]]
    issues_by_dataset: dict[str, list[DataQualityIssue]]
    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]]



def load_datahub_overview_inputs(db: Session) -> DataHubOverviewInputs:
    providers = list(db.scalars(select(DataProviderRecord)).all())
    provider_by_code = {provider.code: provider for provider in providers}
    health_by_provider = {
        health.provider_code: health for health in db.scalars(select(DataProviderHealth)).all()
    }
    selections = list(
        db.scalars(
            select(DataSourceSelection).order_by(
                DataSourceSelection.dataset,
                DataSourceSelection.market,
                DataSourceSelection.priority,
            )
        )
    )
    jobs = list(db.scalars(select(DataJob).order_by(DataJob.created_at.desc())).all())
    open_issues = list(
        db.scalars(
            select(DataQualityIssue)
            .where(DataQualityIssue.status == "OPEN")
            .order_by(DataQualityIssue.created_at.desc())
        )
    )
    return DataHubOverviewInputs(
        providers=providers,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=selections,
        jobs=jobs,
        open_issues=open_issues,
    )


def query_data_overview(db: Session) -> DataOverviewRead:
    inputs = load_datahub_overview_inputs(db)
    datasets = [
        build_overview_dataset(
            dataset,
            provider_by_code=inputs.provider_by_code,
            health_by_provider=inputs.health_by_provider,
            selections=inputs.selections,
            jobs=inputs.jobs,
            open_issues=inputs.open_issues,
        )
        for dataset in DATASET_CATALOG
    ]
    dimensions = build_dimension_catalog(
        datasets,
        provider_by_code=inputs.provider_by_code,
        health_by_provider=inputs.health_by_provider,
        selections=inputs.selections,
        jobs=inputs.jobs,
        open_issues=inputs.open_issues,
    ).categories
    summary = DataOverviewSummaryRead(
        dataset_count=len(datasets),
        data_dimension_count=count_dimension_items(dimensions),
        data_source_count=len(
            {
                source.code
                for category in dimensions
                for item in category.items
                for source in item.sources
            }
        ),
        ready_dataset_count=sum(1 for dataset in datasets if dataset.status == "ready"),
        degraded_dataset_count=sum(
            1 for dataset in datasets if dataset.status == "degraded"
        ),
        stale_dataset_count=sum(1 for dataset in datasets if dataset.status == "stale"),
        failed_dataset_count=sum(1 for dataset in datasets if dataset.status == "failed"),
        open_quality_issue_count=len(inputs.open_issues),
        running_job_count=sum(1 for job in inputs.jobs if job.status == "running"),
    )
    return DataOverviewRead(summary=summary, datasets=datasets, dimensions=dimensions)


def query_data_dimensions(
    db: Session,
    *,
    q: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    importance: str | None = None,
    quality_status: str | None = None,
    issue_type: str | None = None,
) -> DataDimensionCatalogRead:
    inputs = load_datahub_overview_inputs(db)
    datasets = [
        build_overview_dataset(
            dataset,
            provider_by_code=inputs.provider_by_code,
            health_by_provider=inputs.health_by_provider,
            selections=inputs.selections,
            jobs=inputs.jobs,
            open_issues=inputs.open_issues,
        )
        for dataset in DATASET_CATALOG
    ]
    catalog = build_dimension_catalog(
        datasets,
        provider_by_code=inputs.provider_by_code,
        health_by_provider=inputs.health_by_provider,
        selections=inputs.selections,
        jobs=inputs.jobs,
        open_issues=inputs.open_issues,
    )
    return filter_dimension_catalog(
        catalog,
        q=q,
        category=category,
        status_filter=status_filter,
        importance=importance,
        quality_status=quality_status,
        issue_type=issue_type,
    )


def filter_dimension_catalog(
    catalog: DataDimensionCatalogRead,
    *,
    q: str | None = None,
    category: str | None = None,
    status_filter: str | None = None,
    importance: str | None = None,
    quality_status: str | None = None,
    issue_type: str | None = None,
) -> DataDimensionCatalogRead:
    normalized_query = q.strip().lower() if q else ""
    normalized_status = status_filter.strip().lower() if status_filter else ""
    normalized_importance = importance.strip() if importance else ""
    normalized_quality_status = quality_status.strip().lower() if quality_status else ""
    normalized_issue_type = issue_type.strip() if issue_type else ""
    categories: list[DataDimensionCategoryRead] = []

    for dimension_category in catalog.categories:
        if category and dimension_category.code != category:
            continue
        items = [
            item
            for item in dimension_category.items
            if dimension_matches_filters(
                item,
                query=normalized_query,
                status_filter=normalized_status,
                importance=normalized_importance,
                quality_status=normalized_quality_status,
                issue_type=normalized_issue_type,
            )
        ]
        if items:
            categories.append(
                DataDimensionCategoryRead(
                    code=dimension_category.code,
                    name=dimension_category.name,
                    description=dimension_category.description,
                    items=items,
                )
            )
    total_count = catalog.total_count or count_dimension_items(catalog.categories)
    return DataDimensionCatalogRead(
        categories=categories,
        total_count=total_count,
        filtered_count=count_dimension_items(categories),
        status_counts=build_dimension_status_counts(categories),
    )


def dimension_matches_filters(
    item: DataDimensionItemRead,
    *,
    query: str,
    status_filter: str,
    importance: str,
    quality_status: str,
    issue_type: str,
) -> bool:
    if status_filter == "attention" and item.status not in ATTENTION_DIMENSION_STATUSES:
        return False
    if status_filter and status_filter != "attention" and item.status != status_filter:
        return False
    if importance and item.importance != importance:
        return False
    if quality_status and not dimension_matches_quality_status(item, quality_status):
        return False
    if issue_type and issue_type not in item.quality_summary.issue_types:
        return False
    if not query:
        return True
    return query in dimension_search_text(item)


def dimension_matches_quality_status(item: DataDimensionItemRead, quality_status: str) -> bool:
    if quality_status == "with_issues":
        return item.quality_summary.open_issue_count > 0
    if quality_status == "blocking":
        return item.quality_summary.blocking
    if quality_status == "clean":
        return item.quality_summary.open_issue_count == 0
    return True


def count_dimension_items(categories: list[DataDimensionCategoryRead]) -> int:
    return sum(len(category.items) for category in categories)


def build_dimension_status_counts(
    categories: list[DataDimensionCategoryRead],
) -> DataDimensionStatusCountsRead:
    items = [item for category in categories for item in category.items]
    return DataDimensionStatusCountsRead(
        total=len(items),
        ready=sum(1 for item in items if item.status == "ready"),
        attention=sum(1 for item in items if item.status in ATTENTION_DIMENSION_STATUSES),
        not_configured=sum(1 for item in items if item.status == "not_configured"),
    )


def dimension_search_text(item: DataDimensionItemRead) -> str:
    parts = [
        item.code,
        item.name,
        item.description,
        item.importance,
        item.cadence,
        item.status,
        item.status_reason,
        item.update_trigger,
        item.update_frequency,
        item.primary_provider_name or "",
        *item.dataset_codes,
        *item.dataset_names,
        item.quality_summary.worst_severity or "",
        item.quality_summary.suggested_action,
        *item.quality_summary.issue_types,
        *item.quality_summary.affected_datasets,
        *item.quality_summary.affected_symbols,
    ]
    for field in item.schema_fields:
        parts.extend([field.key, field.label, field.data_type, field.description or ""])
    for mapping in item.provider_mappings:
        parts.extend(
            [
                mapping.provider_code,
                mapping.provider_name,
                mapping.provider_api,
                mapping.status,
                mapping.notes or "",
                *mapping.field_map.keys(),
                *mapping.field_map.values(),
            ]
        )
    return " ".join(parts).lower()


def build_overview_dataset(
    dataset: DataDatasetCatalogItemRead,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> DataOverviewDatasetRead:
    dataset_selections = [
        selection
        for selection in selections
        if selection.dataset == dataset.code
        and (dataset.market is None or selection.market == dataset.market)
        and selection.is_enabled
    ]
    dataset_selections.sort(key=lambda selection: selection.priority)
    primary_selection = dataset_selections[0] if dataset_selections else None
    fallback_selections = dataset_selections[1:]
    latest_job = next((job for job in jobs if job.dataset == dataset.code), None)
    latest_success_job = next(
        (job for job in jobs if job.dataset == dataset.code and job.status == "completed"),
        None,
    )
    freshness = resolve_dataset_freshness(dataset.code, latest_success_job)
    dataset_issues = [issue for issue in open_issues if issue.dataset == dataset.code]
    status, status_reason = resolve_dataset_status(
        primary_selection=primary_selection,
        primary_provider=(
            provider_by_code.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        primary_health=(
            health_by_provider.get(primary_selection.provider_code)
            if primary_selection is not None
            else None
        ),
        latest_job=latest_job,
        freshness=freshness,
        open_issues=dataset_issues,
    )

    return DataOverviewDatasetRead(
        code=dataset.code,
        name=dataset.name,
        market=dataset.market,
        category=dataset.category,
        status=status,
        status_reason=status_reason,
        primary_provider_code=primary_selection.provider_code if primary_selection else None,
        primary_provider_name=provider_name(
            provider_by_code,
            primary_selection.provider_code if primary_selection else None,
        ),
        fallback_provider_codes=[selection.provider_code for selection in fallback_selections],
        fallback_provider_names=[
            provider_name(provider_by_code, selection.provider_code) or selection.provider_code
            for selection in fallback_selections
        ],
        latest_job=DataJobRead.model_validate(latest_job) if latest_job else None,
        latest_success_at=latest_success_job.finished_at if latest_success_job else None,
        latest_data_at=latest_data_marker(latest_success_job),
        freshness_status=freshness.status,
        freshness_reason=freshness.reason,
        sla_hours=freshness.sla_hours,
        stale_after_at=freshness.stale_after_at,
        open_quality_issue_count=len(dataset_issues),
        worst_quality_severity=worst_quality_severity(dataset_issues),
        quality_issue_types=sorted({issue.issue_type for issue in dataset_issues}),
    )


def build_dimension_catalog(
    datasets: list[DataOverviewDatasetRead],
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> DataDimensionCatalogRead:
    indexes = build_datahub_aggregation_indexes(
        datasets=datasets,
        jobs=jobs,
        open_issues=open_issues,
        selections=selections,
    )
    categories = []
    for category in DATA_DIMENSION_CATEGORY_CATALOG:
        if category.code not in STOCK_RESEARCH_DIMENSION_CATEGORY_CODES:
            continue
        items = [
            build_dimension_item(
                dimension,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
                indexes=indexes,
            )
            for item_code in category.item_codes
            if (dimension := DATA_DIMENSION_BY_CODE.get(item_code)) is not None
            and dimension_has_supported_dataset(dimension)
        ]
        if not items:
            continue
        categories.append(
            DataDimensionCategoryRead(
                code=category.code,
                name=category.name,
                description=category.description,
                items=items,
            )
        )
    return DataDimensionCatalogRead(
        categories=categories,
        total_count=count_dimension_items(categories),
        filtered_count=count_dimension_items(categories),
        status_counts=build_dimension_status_counts(categories),
    )


def dimension_has_supported_dataset(dimension: DataDimensionCatalog) -> bool:
    return any(
        dataset_code in SUPPORTED_DATA_DIMENSION_DATASET_CODES
        for dataset_code in dimension.dataset_codes
    )


def build_datahub_aggregation_indexes(
    *,
    datasets: list[DataOverviewDatasetRead],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
    selections: list[DataSourceSelection],
) -> DataHubAggregationIndexes:
    jobs_by_dataset: dict[str, list[DataJob]] = {}
    for job in jobs:
        jobs_by_dataset.setdefault(job.dataset, []).append(job)

    issues_by_dataset: dict[str, list[DataQualityIssue]] = {}
    for issue in open_issues:
        issues_by_dataset.setdefault(issue.dataset, []).append(issue)

    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]] = {}
    for selection in selections:
        selections_by_dataset.setdefault((selection.dataset, selection.market), []).append(
            selection
        )

    return DataHubAggregationIndexes(
        dataset_by_code={dataset.code: dataset for dataset in datasets},
        jobs_by_dataset=jobs_by_dataset,
        issues_by_dataset=issues_by_dataset,
        selections_by_dataset=selections_by_dataset,
    )


def build_dimension_item(
    dimension: DataDimensionCatalog,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    indexes: DataHubAggregationIndexes,
) -> DataDimensionItemRead:
    latest_job = latest_dimension_job_from_index(dimension, indexes.jobs_by_dataset)
    dimension_jobs = dimension_jobs_from_index(dimension, indexes.jobs_by_dataset)
    linked_datasets = [
        indexes.dataset_by_code[dataset_code]
        for dataset_code in dimension.dataset_codes
        if dataset_code in indexes.dataset_by_code
    ]
    dimension_issues = dimension_issues_from_index(dimension, indexes.issues_by_dataset)
    dimension_selections = dimension_selections_from_index(
        dimension,
        indexes.selections_by_dataset,
    )
    status, status_reason = resolve_dimension_status(
        dimension=dimension,
        linked_datasets=linked_datasets,
        selections=dimension_selections,
        jobs=dimension_jobs,
        open_issues=dimension_issues,
    )
    primary_dataset = next(
        (dataset for dataset in linked_datasets if dataset.primary_provider_code),
        None,
    )
    primary_provider_name_value = (
        primary_dataset.primary_provider_name if primary_dataset is not None else None
    )
    fallback_provider_codes = unique_codes(
        provider_code
        for dataset in linked_datasets
        for provider_code in dataset.fallback_provider_codes
    )
    sources = build_dimension_sources(
        dimension,
        provider_by_code=provider_by_code,
        health_by_provider=health_by_provider,
        selections=dimension_selections,
    )
    (
        recommended_action,
        recommended_action_label,
        recommended_action_reason,
        can_sync,
        sync_disabled_reason,
    ) = build_dimension_action_summary(
        item_status=status,
        primary_provider_name=primary_provider_name_value,
        open_issue_count=len(dimension_issues),
        latest_job=latest_job,
        linked_datasets=linked_datasets,
    )
    if dimension.code == "gics_classification":
        recommended_action = "reviewed_import"
        recommended_action_label = "前往 GICS 授权导入"
        recommended_action_reason = (
            "GICS 必须通过数据源管理中的授权文件工作台导入，不能创建通用抓取任务。"
        )
        can_sync = False
        sync_disabled_reason = (
            "该数据项采用授权文件整批复核导入。请前往“数据源管理 → S&P Global GICS”。"
        )
    return DataDimensionItemRead(
        code=dimension.code,
        name=dimension.name,
        description=dimension.description,
        importance=dimension.importance,
        cadence=dimension.cadence,
        status=status,
        status_reason=status_reason,
        dataset_codes=list(dimension.dataset_codes),
        dataset_names=[
            DATASET_CATALOG_BY_CODE[dataset_code].name
            if dataset_code in DATASET_CATALOG_BY_CODE
            else dataset_code
            for dataset_code in dimension.dataset_codes
        ],
        primary_provider_code=(
            primary_dataset.primary_provider_code if primary_dataset is not None else None
        ),
        primary_provider_name=primary_provider_name_value,
        fallback_provider_codes=fallback_provider_codes,
        fallback_provider_names=[
            provider_name(provider_by_code, provider_code) or provider_code
            for provider_code in fallback_provider_codes
        ],
        latest_job=DataJobRead.model_validate(latest_job) if latest_job else None,
        open_quality_issue_count=len(dimension_issues),
        quality_summary=build_dimension_quality_summary(
            dimension=dimension,
            issues=dimension_issues,
            status=status,
        ),
        recommended_action=recommended_action,
        recommended_action_label=recommended_action_label,
        recommended_action_reason=recommended_action_reason,
        can_sync=can_sync,
        sync_disabled_reason=sync_disabled_reason,
        source_health_summary=build_dimension_source_health_summary(
            primary_provider_name=primary_provider_name_value,
            sources=sources,
        ),
        latest_updated_at=latest_dimension_update_at_from_index(
            dimension,
            indexes.jobs_by_dataset,
        ),
        update_trigger=dimension.update_trigger,
        update_frequency=dimension.update_frequency,
        schema_version=dimension.schema_version,
        primary_key=list(dimension.primary_key),
        time_field=dimension.time_field,
        schema_fields=list(dimension.schema_fields),
        provider_mappings=list(dimension.provider_mappings),
        sources=sources,
    )


def build_dimension_action_summary(
    *,
    item_status: str,
    primary_provider_name: str | None,
    open_issue_count: int,
    latest_job: DataJob | None,
    linked_datasets: list[DataOverviewDatasetRead],
) -> tuple[str, str, str, bool, str | None]:
    del linked_datasets
    if not primary_provider_name or item_status == "not_configured":
        return (
            "configure_source",
            "配置主源",
            "当前数据项尚未配置主数据源。",
            False,
            "请先配置主数据源。",
        )
    if item_status in {"blocked", "failed"}:
        return (
            "check_source",
            "检查数据源",
            "当前数据项存在阻断或失败状态，请先查看数据源健康和最近失败任务。",
            False,
            "当前状态不适合直接同步，请先处理失败原因。",
        )
    if open_issue_count > 0 or item_status in {"degraded", "stale"}:
        return (
            "sync",
            "补跑同步",
            "存在待处理质量问题，建议补跑受影响数据集。",
            True,
            None,
        )
    if latest_job and latest_job.status not in {"completed", "queued", "running"}:
        return (
            "review_latest_job",
            "复查任务",
            "最近同步任务没有成功完成，请查看任务错误后重试。",
            True,
            None,
        )
    return ("none", "无需处理", "当前数据项可用。", True, None)


def build_dimension_source_health_summary(
    *,
    primary_provider_name: str | None,
    sources: list[DataDimensionSourceRead],
) -> str:
    if not primary_provider_name:
        return "尚未配置主数据源。"
    source_parts = []
    for source in sources:
        role_text = "主源" if source.role == "primary" else "备用源"
        if source.health_status is None:
            status_text = "未探测"
        elif source.health_status.upper() in {"FAILED", "ERROR", "DOWN"}:
            status_text = "需检查"
        else:
            status_text = "可用"
        source_parts.append(f"{role_text} {source.name} {status_text}")
    if source_parts:
        return "，".join(source_parts) + "。"
    return f"主源 {primary_provider_name} 已配置。"


def build_dimension_quality_summary(
    *,
    dimension: DataDimensionCatalog,
    issues: list[DataQualityIssue],
    status: str,
) -> DataDimensionQualitySummaryRead:
    worst_severity = worst_quality_severity(issues)
    return DataDimensionQualitySummaryRead(
        open_issue_count=len(issues),
        worst_severity=worst_severity,
        issue_types=sorted({issue.issue_type for issue in issues}),
        affected_datasets=sorted({issue.dataset for issue in issues}),
        affected_symbols=sorted({issue.symbol for issue in issues if issue.symbol}),
        latest_issue_at=latest_quality_issue_date(issues),
        suggested_action=suggest_dimension_quality_action(
            dimension=dimension,
            issues=issues,
            status=status,
        ),
        blocking=status in {"blocked", "failed"} or worst_severity in {"critical", "error"},
    )


def latest_quality_issue_date(issues: list[DataQualityIssue]) -> date | None:
    issue_dates = [issue.issue_date for issue in issues if issue.issue_date is not None]
    if issue_dates:
        return max(issue_dates)
    created_dates = [issue.created_at.date() for issue in issues if issue.created_at is not None]
    return max(created_dates) if created_dates else None


def suggest_dimension_quality_action(
    *,
    dimension: DataDimensionCatalog,
    issues: list[DataQualityIssue],
    status: str,
) -> str:
    if not dimension.dataset_codes or status == "not_configured":
        return "configure_source"
    if status in {"blocked", "failed"} and not issues:
        return "check_source"
    if any(
        issue.issue_type in {"STALE_DATA", "MISSING_DAILY_BAR", "MISSING_TRADE_DATE"}
        for issue in issues
    ):
        return "sync"
    if issues:
        return "resolve_issue"
    return "none"


def unique_codes(codes: Iterable[str]) -> list[str]:
    result: list[str] = []
    for code in codes:
        if code not in result:
            result.append(code)
    return result


def dimension_jobs_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> list[DataJob]:
    return [
        job
        for dataset_code in dimension.dataset_codes
        for job in jobs_by_dataset.get(dataset_code, [])
    ]


def dimension_issues_from_index(
    dimension: DataDimensionCatalog,
    issues_by_dataset: dict[str, list[DataQualityIssue]],
) -> list[DataQualityIssue]:
    return [
        issue
        for dataset_code in dimension.dataset_codes
        for issue in issues_by_dataset.get(dataset_code, [])
    ]


def dimension_selections_from_index(
    dimension: DataDimensionCatalog,
    selections_by_dataset: dict[tuple[str, str | None], list[DataSourceSelection]],
) -> list[DataSourceSelection]:
    selections: list[DataSourceSelection] = []
    seen_keys: set[tuple[str, str | None]] = set()
    for dataset_code in dimension.dataset_codes:
        catalog_dataset = DATASET_CATALOG_BY_CODE.get(dataset_code)
        market_candidates = unique_codes(
            market
            for market in [
                catalog_dataset.market if catalog_dataset is not None else None,
                dimension.market,
                None,
            ]
            if market is not None
        )
        for market in [*market_candidates, None]:
            key = (dataset_code, market)
            if key in seen_keys:
                continue
            selections.extend(selections_by_dataset.get(key, []))
            seen_keys.add(key)
        for key, indexed_selections in selections_by_dataset.items():
            if key[0] != dataset_code or key in seen_keys:
                continue
            selections.extend(indexed_selections)
            seen_keys.add(key)
    return selections


def latest_dimension_job_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> DataJob | None:
    jobs = dimension_jobs_from_index(dimension, jobs_by_dataset)
    return max(jobs, key=lambda job: job.created_at, default=None)


def latest_dimension_job(
    dimension: DataDimensionCatalog,
    jobs: list[DataJob],
) -> DataJob | None:
    dataset_codes = set(dimension.dataset_codes)
    return next((job for job in jobs if job.dataset in dataset_codes), None)


def resolve_dimension_status(
    *,
    dimension: DataDimensionCatalog,
    linked_datasets: list[DataOverviewDatasetRead],
    selections: list[DataSourceSelection],
    jobs: list[DataJob],
    open_issues: list[DataQualityIssue],
) -> tuple[str, str]:
    active_dataset_codes = {
        selection.dataset
        for selection in selections
        if selection.dataset in dimension.dataset_codes and selection.is_enabled
    }
    active_dataset_codes.update(
        job.dataset for job in jobs if job.dataset in dimension.dataset_codes
    )
    active_dataset_codes.update(
        issue.dataset for issue in open_issues if issue.dataset in dimension.dataset_codes
    )
    active_dataset_codes.update(
        dataset.code
        for dataset in linked_datasets
        if dataset.primary_provider_code or dataset.fallback_provider_codes
    )
    if not active_dataset_codes:
        active_dataset_codes.update(
            dataset.code for dataset in linked_datasets if dataset.primary_provider_code
        )

    active_datasets = [
        dataset for dataset in linked_datasets if dataset.code in active_dataset_codes
    ]
    if not active_datasets:
        return "not_configured", "尚未选择主数据源。"

    ranked_statuses = [
        (dimension_status_rank(dataset.status), dataset.status, dataset.status_reason)
        for dataset in active_datasets
    ]
    _rank, status, reason = min(ranked_statuses, key=lambda item: item[0])
    return status, reason


def dimension_status_rank(status: str) -> int:
    ranks = {
        "failed": 0,
        "blocked": 1,
        "degraded": 2,
        "stale": 3,
        "syncing": 4,
        "not_configured": 5,
        "ready": 6,
    }
    return ranks.get(status, 99)


def latest_dimension_update_at(
    dimension: DataDimensionCatalog,
    jobs: list[DataJob],
) -> datetime | None:
    dataset_codes = set(dimension.dataset_codes)
    completed_times = [
        job.finished_at
        for job in jobs
        if job.dataset in dataset_codes
        and job.status == "completed"
        and job.finished_at is not None
    ]
    return max(completed_times) if completed_times else None


def latest_dimension_update_at_from_index(
    dimension: DataDimensionCatalog,
    jobs_by_dataset: dict[str, list[DataJob]],
) -> datetime | None:
    completed_times = [
        job.finished_at
        for job in dimension_jobs_from_index(dimension, jobs_by_dataset)
        if job.status == "completed" and job.finished_at is not None
    ]
    return max(completed_times) if completed_times else None


def build_dimension_sources(
    dimension: DataDimensionCatalog,
    *,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
    selections: list[DataSourceSelection],
) -> list[DataDimensionSourceRead]:
    dataset_codes = set(dimension.dataset_codes)
    supported_provider_codes = {mapping.provider_code for mapping in dimension.provider_mappings}
    dataset_selections = [
        selection
        for selection in selections
        if selection.dataset in dataset_codes
        and selection.is_enabled
        and selection.provider_code in supported_provider_codes
    ]
    dataset_selections.sort(key=lambda selection: (selection.priority, selection.provider_code))
    sources: list[DataDimensionSourceRead] = []
    seen_codes: set[str] = set()
    for index, selection in enumerate(dataset_selections):
        if selection.provider_code in seen_codes:
            continue
        role = selection.purpose or ("primary" if index == 0 else "fallback")
        sources.append(
            build_dimension_source(
                selection.provider_code,
                role=role,
                configured=True,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
            )
        )
        seen_codes.add(selection.provider_code)

    for mapping in dimension.provider_mappings:
        provider_code = mapping.provider_code
        if provider_code in seen_codes:
            continue
        sources.append(
            build_dimension_source(
                provider_code,
                role="recommended",
                configured=False,
                provider_by_code=provider_by_code,
                health_by_provider=health_by_provider,
            )
        )
        seen_codes.add(provider_code)
    return sources


def build_dimension_source(
    provider_code: str,
    *,
    role: str,
    configured: bool,
    provider_by_code: dict[str, DataProviderRecord],
    health_by_provider: dict[str, DataProviderHealth],
) -> DataDimensionSourceRead:
    health = health_by_provider.get(provider_code)
    return DataDimensionSourceRead(
        code=provider_code,
        name=provider_name(provider_by_code, provider_code) or provider_code,
        role=role,
        configured=configured,
        health_status=health.status if health else None,
    )


def provider_name(
    provider_by_code: dict[str, DataProviderRecord],
    provider_code: str | None,
) -> str | None:
    if provider_code is None:
        return None
    provider = provider_by_code.get(provider_code)
    if provider is not None:
        return provider.name
    catalog_provider = PROVIDER_CATALOG_BY_CODE.get(provider_code)
    return catalog_provider.name if catalog_provider else provider_code


def resolve_dataset_status(
    *,
    primary_selection: DataSourceSelection | None,
    primary_provider: DataProviderRecord | None,
    primary_health: DataProviderHealth | None,
    latest_job: DataJob | None,
    freshness: DatasetFreshness,
    open_issues: list[DataQualityIssue],
) -> tuple[str, str]:
    if primary_selection is None:
        return "not_configured", "尚未选择主数据源。"
    if primary_provider is None:
        return "blocked", "主数据源尚未注册。"
    if not primary_provider.is_active:
        return "blocked", "主数据源已停用。"
    if (
        primary_provider.code == "tushare"
        and primary_health is None
        and not provider_has_saved_tushare_token(primary_provider)
        and not get_settings().tushare_token
    ):
        return "blocked", "TuShare Token 未配置，请先在数据源管理中保存。"
    if primary_health and primary_health.status.upper() in {"FAILED", "ERROR", "DOWN"}:
        return (
            "failed",
            primary_health.failure_reason or primary_health.message or "主数据源不可用。",
        )
    if latest_job and latest_job.status == "running":
        return "syncing", "数据同步正在执行。"
    if latest_job and latest_job.status == "failed":
        return "failed", latest_job.error_message or "最近一次同步失败。"
    severities = {issue.severity.lower() for issue in open_issues}
    if "critical" in severities or "error" in severities:
        return "failed", "存在待处理严重质量问题。"
    if severities:
        return "degraded", "存在待处理质量问题。"
    if freshness.status == "stale":
        return "stale", freshness.reason
    if primary_health and primary_health.status.upper() in {"DEGRADED", "STALE", "WARNING"}:
        return (
            "degraded",
            primary_health.failure_reason or primary_health.message or "数据源需要关注。",
        )
    if freshness.status == "unknown":
        return (
            "degraded",
            "主数据源已配置，但暂无成功同步记录，请先执行首次同步。",
        )
    return "ready", "同步数据已就绪。"


def resolve_dataset_freshness(
    dataset_code: str,
    latest_success_job: DataJob | None,
) -> DatasetFreshness:
    sla_hours = DATASET_SLA_HOURS.get(dataset_code)
    if sla_hours is None:
        return DatasetFreshness(
            status="not_tracked",
            reason="当前数据项未配置 SLA。",
            sla_hours=None,
            stale_after_at=None,
        )
    if latest_success_job is None or latest_success_job.finished_at is None:
        return DatasetFreshness(
            status="unknown",
            reason="暂无成功同步记录。",
            sla_hours=sla_hours,
            stale_after_at=None,
        )

    stale_after_at = latest_success_job.finished_at + timedelta(hours=sla_hours)
    current_time = comparable_datetime(now_china(), stale_after_at)
    if current_time > stale_after_at:
        return DatasetFreshness(
            status="stale",
            reason=f"最近成功同步已超过 {sla_hours} 小时 SLA。",
            sla_hours=sla_hours,
            stale_after_at=stale_after_at,
        )
    return DatasetFreshness(
        status="fresh",
        reason=f"最近成功同步在 {sla_hours} 小时 SLA 内。",
        sla_hours=sla_hours,
        stale_after_at=stale_after_at,
    )


def comparable_datetime(left: datetime, right: datetime) -> datetime:
    if left.tzinfo is not None and right.tzinfo is None:
        return left.replace(tzinfo=None)
    if left.tzinfo is None and right.tzinfo is not None:
        return left.replace(tzinfo=right.tzinfo)
    return left


def worst_quality_severity(issues: list[DataQualityIssue]) -> str | None:
    priority = {"critical": 0, "error": 1, "warning": 2, "info": 3}
    severities = {issue.severity.lower() for issue in issues}
    if not severities:
        return None
    return min(severities, key=lambda severity: priority.get(severity, 99))


def latest_data_marker(job: DataJob | None) -> str | None:
    if job is None:
        return None
    for key in ("end", "trade_date", "date", "period_end"):
        value = job.params.get(key)
        if isinstance(value, str) and value:
            return value
    if job.finished_at is not None:
        return job.finished_at.date().isoformat()
    return None
