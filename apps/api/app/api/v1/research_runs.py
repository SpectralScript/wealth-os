from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_user
from app.artifacts import ObjectStorageError, build_object_storage
from app.core.config import get_settings
from app.db.session import get_db
from app.models import BacktestRun, ResearchRun, User
from app.schemas.research import (
    FactorModelReleaseCreate,
    FactorModelReleaseRead,
    ResearchHistoryItemRead,
    ResearchRunRead,
    ResearchRunReviewRequest,
    RunArtifactRead,
)
from app.schemas.strategy import (
    StrategyVersionPromotionCreate,
    StrategyVersionPromotionRead,
)
from app.services.factor_model_releases import (
    FactorModelReleaseError,
    list_factor_model_releases,
    publish_factor_model_release,
)
from app.services.research_runs import (
    ResearchHistoryRecord,
    ResearchReviewConflictError,
    ResearchReviewError,
    get_research_run_for_user,
    list_research_history_for_user,
    list_research_runs_for_user,
    review_research_run,
)
from app.services.run_artifacts import get_artifact_for_user
from app.services.strategy_promotions import (
    StrategyPromotionError,
    promote_strategy_version,
)

router = APIRouter(tags=["research"])

DbSession = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


@router.get(
    "/research/history",
    response_model=list[ResearchHistoryItemRead],
    summary="列出统一研究历史",
    description="按时间合并正式 ResearchRun 与当前用户可见的旧引擎回测。",
)
def get_research_history(
    current_user: CurrentUser,
    db: DbSession,
    source_type: Literal["formal", "legacy"] | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[ResearchHistoryItemRead]:
    records = list_research_history_for_user(
        db,
        owner_user_id=current_user.id,
        source_type=source_type,
        limit=limit,
        offset=offset,
    )
    return [research_history_record_to_read(record) for record in records]


@router.get(
    "/research/runs",
    response_model=list[ResearchRunRead],
    summary="列出正式研究运行",
)
def get_research_runs(
    current_user: CurrentUser,
    db: DbSession,
    run_type: str | None = None,
    review_status: str | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[ResearchRunRead]:
    runs = list_research_runs_for_user(
        db,
        owner_user_id=current_user.id,
        run_type=run_type,
        review_status=review_status,
        limit=limit,
        offset=offset,
    )
    return [ResearchRunRead.model_validate(run) for run in runs]


@router.get(
    "/research/runs/{research_run_id}",
    response_model=ResearchRunRead,
    summary="获取正式研究运行",
)
def get_research_run(
    research_run_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> ResearchRunRead:
    run = get_research_run_for_user(
        db,
        research_run_id=research_run_id,
        owner_user_id=current_user.id,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该研究运行。",
        )
    return ResearchRunRead.model_validate(run)


@router.patch(
    "/research/runs/{research_run_id}/review",
    response_model=ResearchRunRead,
    summary="复核正式研究运行",
)
def patch_research_run_review(
    research_run_id: str,
    payload: ResearchRunReviewRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> ResearchRunRead:
    run = get_research_run_for_user(
        db,
        research_run_id=research_run_id,
        owner_user_id=current_user.id,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该研究运行。",
        )
    try:
        reviewed_run = review_research_run(
            db,
            research_run=run,
            reviewer_user_id=current_user.id,
            target_status=payload.review_status,
            note=payload.note,
            expected_version=payload.expected_review_version,
        )
    except ResearchReviewConflictError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None
    except ResearchReviewError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    db.commit()
    db.refresh(reviewed_run)
    return ResearchRunRead.model_validate(reviewed_run)


@router.post(
    "/research/runs/{research_run_id}/strategy-promotions",
    response_model=StrategyVersionPromotionRead,
    status_code=status.HTTP_201_CREATED,
    summary="将已验收研究晋级为不可变策略版本",
)
def post_strategy_version_promotion(
    research_run_id: str,
    payload: StrategyVersionPromotionCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> StrategyVersionPromotionRead:
    run = get_research_run_for_user(
        db,
        research_run_id=research_run_id,
        owner_user_id=current_user.id,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该策略验收运行。",
        )
    try:
        promotion = promote_strategy_version(
            db,
            owner_user_id=current_user.id,
            validation_run=run,
            exploration_run_id=payload.exploration_research_run_id,
            strategy_code=payload.strategy_code,
            strategy_name=payload.strategy_name,
            version=payload.version,
            note=payload.note,
        )
    except StrategyPromotionError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    db.commit()
    db.refresh(promotion)
    return StrategyVersionPromotionRead.model_validate(promotion)


@router.post(
    "/research/runs/{research_run_id}/factor-model-release",
    response_model=FactorModelReleaseRead,
    status_code=status.HTTP_201_CREATED,
    summary="发布已批准研究因子模型",
)
def post_factor_model_release(
    research_run_id: str,
    payload: FactorModelReleaseCreate,
    current_user: CurrentUser,
    db: DbSession,
) -> FactorModelReleaseRead:
    run = get_research_run_for_user(
        db,
        research_run_id=research_run_id,
        owner_user_id=current_user.id,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该研究运行。",
        )
    try:
        release = publish_factor_model_release(
            db,
            research_run=run,
            owner_user_id=current_user.id,
            name=payload.name,
            version=payload.version,
            as_of=payload.as_of,
            settings=get_settings(),
        )
    except FactorModelReleaseError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None
    db.commit()
    db.refresh(release)
    return FactorModelReleaseRead.model_validate(release)


@router.get(
    "/research/factor-models",
    response_model=list[FactorModelReleaseRead],
    summary="列出已发布研究因子模型",
)
def get_factor_model_releases(
    current_user: CurrentUser,
    db: DbSession,
) -> list[FactorModelReleaseRead]:
    releases = list_factor_model_releases(
        db,
        owner_user_id=current_user.id,
    )
    return [FactorModelReleaseRead.model_validate(release) for release in releases]


@router.get(
    "/research/runs/{research_run_id}/artifacts",
    response_model=list[RunArtifactRead],
    summary="列出研究运行制品",
)
def get_research_run_artifacts(
    research_run_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> list[RunArtifactRead]:
    run = get_research_run_for_user(
        db,
        research_run_id=research_run_id,
        owner_user_id=current_user.id,
    )
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该研究运行。",
        )
    return [RunArtifactRead.model_validate(artifact) for artifact in run.artifacts]


@router.get(
    "/research/artifacts/{artifact_id}/content",
    summary="下载研究制品",
)
def download_research_artifact(
    artifact_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> Response:
    artifact = get_artifact_for_user(
        db,
        artifact_id=artifact_id,
        owner_user_id=current_user.id,
    )
    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="未找到该研究制品。",
        )
    settings = get_settings()
    try:
        content = build_object_storage(settings).get_bytes(
            object_key=artifact.object_key,
            max_bytes=settings.artifact_download_limit_bytes,
            expected_sha256=artifact.sha256,
        )
    except ObjectStorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from None
    headers = {
        "Content-Disposition": (f'attachment; filename="{artifact.kind}-{artifact.id}.json.gz"'),
        "ETag": f'"{artifact.sha256}"',
        "X-Content-Type-Options": "nosniff",
        "X-Artifact-Media-Type": artifact.media_type,
    }
    return Response(
        content=content,
        media_type=(
            "application/gzip" if artifact.content_encoding == "gzip" else artifact.media_type
        ),
        headers=headers,
    )


def research_history_record_to_read(
    record: ResearchHistoryRecord,
) -> ResearchHistoryItemRead:
    run = record.run
    if isinstance(run, ResearchRun):
        return ResearchHistoryItemRead(
            id=run.id,
            source_type="formal",
            job_run_id=run.job_run_id,
            run_type=run.run_type,
            name=run.name,
            status=run.status,
            review_status=run.review_status,
            quality_status=run.quality_status,
            quality_policy_version=run.quality_policy_version,
            engine=run.engine,
            market=run.market,
            universe=run.universe,
            start_date=run.start_date,
            end_date=run.end_date,
            metrics=run.metrics,
            summary=run.summary,
            environment_hash=run.environment_hash,
            dataset_snapshot_id=run.dataset_snapshot_id,
            dataset_read_mode=run.dataset_read_mode,
            artifact_count=len(run.artifacts),
            review_supported=True,
            is_shared_legacy=False,
            created_at=run.created_at,
        )
    if not isinstance(run, BacktestRun):
        raise TypeError("不支持的研究历史记录类型。")
    report = run.report
    engine = run.rule_snapshot.get("engine", "legacy_event_backtest")
    return ResearchHistoryItemRead(
        id=run.id,
        source_type="legacy",
        job_run_id=None,
        run_type="legacy_backtest",
        name=run.name,
        status=run.status,
        review_status=None,
        quality_status="unknown",
        quality_policy_version=None,
        engine=str(engine),
        market=run.market,
        universe=run.universe,
        start_date=run.start_date,
        end_date=run.end_date,
        metrics=report.metrics if report is not None else {},
        summary=(report.summary if report is not None else run.message or "旧引擎回测未生成报告。"),
        environment_hash=None,
        dataset_snapshot_id=None,
        dataset_read_mode=None,
        artifact_count=0,
        review_supported=False,
        is_shared_legacy=run.owner_user_id is None,
        created_at=run.created_at,
    )
