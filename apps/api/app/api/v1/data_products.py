from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.application.data_products import (
    DataPipelineRunNotFoundError,
    DataProductError,
    DataProductNotFoundError,
    DatasetSnapshotNotFoundError,
    create_pipeline_run_use_case,
    query_data_product,
    query_data_product_workspace,
    query_data_products,
    query_pipeline_lineage,
    query_pipeline_runs,
    query_production_data_gate,
    query_releases,
    query_snapshot_data,
    query_snapshot_preview,
    query_snapshots,
)
from app.core.config import get_settings
from app.db.session import get_db
from app.models import User
from app.schemas.data_products import (
    DataPipelineLineageRead,
    DataPipelineRunCreate,
    DataPipelineRunRead,
    DataProductRead,
    DataProductWorkspaceRead,
    DatasetReleaseRead,
    DatasetSnapshotRead,
    DataSnapshotPreviewRead,
    DataSnapshotQueryRead,
    ProductionDataGateRead,
)

router = APIRouter(prefix="/data", tags=["data"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get(
    "/product-workspace",
    response_model=DataProductWorkspaceRead,
    summary="读取数据产品工作区",
    description="一次返回数据产品、Pipeline、Snapshot、Release 与就绪状态投影。",
)
def get_data_product_workspace(
    current_user: CurrentUser,
    db: DbSession,
) -> DataProductWorkspaceRead:
    return query_data_product_workspace(db)


@router.get(
    "/products",
    response_model=list[DataProductRead],
    summary="列出数据产品",
)
def list_data_products(
    current_user: CurrentUser,
    db: DbSession,
) -> list[DataProductRead]:
    return query_data_products(db)


@router.get(
    "/products/{product_code}",
    response_model=DataProductRead,
    summary="读取数据产品",
)
def get_data_product(
    product_code: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataProductRead:
    try:
        return query_data_product(db, product_code)
    except DataProductNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/products/{product_code}/production-gate",
    response_model=ProductionDataGateRead,
    summary="检查生产数据门禁",
    description="交易、估值和日终任务必须显式声明所需覆盖日期，并只消费 production Release。",
)
def get_production_data_gate(
    product_code: str,
    required_through: date,
    current_user: CurrentUser,
    db: DbSession,
) -> ProductionDataGateRead:
    try:
        return query_production_data_gate(
            db,
            product_code=product_code,
            required_through=required_through,
        )
    except DataProductNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/products/{product_code}/runs",
    response_model=DataPipelineRunRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="创建数据产品 Pipeline",
    description="仅写入任务、Pipeline 与 outbox；API 请求内不执行外部抓取或快照计算。",
)
def create_data_product_run(
    product_code: str,
    payload: DataPipelineRunCreate,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> DataPipelineRunRead:
    if payload.release_alias == "production" and {
        role.code for role in current_user.roles
    }.isdisjoint({"admin", "trader"}):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="只有管理员或交易员可以发布 production 数据版本。",
        )
    try:
        return create_pipeline_run_use_case(
            db,
            product_code=product_code,
            payload=payload,
            user_id=current_user.id,
            idempotency_key=idempotency_key,
        )
    except DataProductNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DataProductError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc


@router.get(
    "/pipeline-runs",
    response_model=list[DataPipelineRunRead],
    summary="列出数据 Pipeline 运行",
)
def list_data_pipeline_runs(
    current_user: CurrentUser,
    db: DbSession,
    product_code: str | None = None,
    limit: Limit = 50,
) -> list[DataPipelineRunRead]:
    return query_pipeline_runs(db, product_code=product_code, limit=limit)


@router.get(
    "/pipeline-runs/{pipeline_run_id}/lineage",
    response_model=DataPipelineLineageRead,
    summary="读取 Pipeline 输入输出血缘",
    description="返回 RawObject、canonical 分区、Snapshot 和 Release 的可追溯关联。",
)
def get_data_pipeline_lineage(
    pipeline_run_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> DataPipelineLineageRead:
    try:
        return query_pipeline_lineage(db, pipeline_run_id=pipeline_run_id)
    except DataPipelineRunNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/snapshots",
    response_model=list[DatasetSnapshotRead],
    summary="列出不可变数据快照",
)
def list_dataset_snapshots(
    current_user: CurrentUser,
    db: DbSession,
    product_code: str | None = None,
    limit: Limit = 50,
) -> list[DatasetSnapshotRead]:
    return query_snapshots(db, product_code=product_code, limit=limit)


@router.get(
    "/snapshots/{snapshot_id}/preview",
    response_model=DataSnapshotPreviewRead,
    summary="预览数据快照",
    description="经统一 Snapshot 查询端口读取 Parquet，响应受行数与对象大小上限保护。",
)
def preview_dataset_snapshot(
    snapshot_id: str,
    current_user: CurrentUser,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DataSnapshotPreviewRead:
    try:
        return query_snapshot_preview(
            db,
            snapshot_id=snapshot_id,
            settings=get_settings(),
            limit=limit,
        )
    except DatasetSnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/snapshots/{snapshot_id}/query",
    response_model=DataSnapshotQueryRead,
    summary="条件查询数据快照",
    description="通过 DuckDB SnapshotQueryPort 对 Parquet 执行证券与日期条件下推。",
)
def query_dataset_snapshot(
    snapshot_id: str,
    current_user: CurrentUser,
    db: DbSession,
    symbols: Annotated[list[str] | None, Query()] = None,
    start: date | None = None,
    end: date | None = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> DataSnapshotQueryRead:
    try:
        return query_snapshot_data(
            db,
            snapshot_id=snapshot_id,
            settings=get_settings(),
            symbols=symbols,
            start=start,
            end=end,
            limit=limit,
        )
    except DatasetSnapshotNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DataProductError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.get(
    "/releases",
    response_model=list[DatasetReleaseRead],
    summary="列出数据发布记录",
)
def list_dataset_releases(
    current_user: CurrentUser,
    db: DbSession,
    product_code: str | None = None,
    limit: Limit = 50,
) -> list[DatasetReleaseRead]:
    return query_releases(db, product_code=product_code, limit=limit)


__all__ = ["DataPipelineRunNotFoundError"]
