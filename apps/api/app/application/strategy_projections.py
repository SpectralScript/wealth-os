from typing import Literal, cast

from app.models import Signal, Strategy, StrategyRun, StrategyVersion
from app.schemas.strategy import (
    SignalRead,
    StrategyRead,
    StrategyRunRead,
    StrategyVersionRead,
)


def strategy_to_read(strategy: Strategy, *, owner_user_id: str) -> StrategyRead:
    current_version = max(
        strategy.versions,
        key=lambda version: version.created_at,
        default=None,
    )
    return StrategyRead(
        id=strategy.id,
        code=strategy.code,
        name=strategy.name,
        description=strategy.description,
        is_active=strategy.is_active,
        created_at=strategy.created_at,
        current_version=(
            strategy_version_to_read(current_version, owner_user_id=owner_user_id)
            if current_version is not None
            else None
        ),
    )


def strategy_version_to_read(
    version: StrategyVersion,
    *,
    owner_user_id: str,
) -> StrategyVersionRead:
    owned_promotions = [
        promotion for promotion in version.promotions if promotion.owner_user_id == owner_user_id
    ]
    latest = max(
        owned_promotions,
        key=lambda promotion: promotion.created_at,
        default=None,
    )
    active = next(
        (promotion for promotion in owned_promotions if promotion.status == "promoted"),
        None,
    )
    visible = active or latest
    return StrategyVersionRead(
        id=version.id,
        strategy_id=version.strategy_id,
        version=version.version,
        parameters=version.parameters,
        description=version.description,
        language=version.language,
        source_code=version.source_code,
        runtime=version.runtime,
        data_items=version.data_items,
        is_active=version.is_active,
        lifecycle_status=cast(
            Literal["active", "paused", "retired"],
            version.lifecycle_status,
        ),
        lifecycle_version=version.lifecycle_version,
        lifecycle_reason=version.lifecycle_reason,
        lifecycle_updated_at=version.lifecycle_updated_at,
        health_status=cast(
            Literal["unknown", "healthy", "attention", "blocked"],
            version.health_status,
        ),
        health_policy_version=version.health_policy_version,
        health_findings=version.health_findings,
        health_checked_at=version.health_checked_at,
        promotion_status=(
            "promoted"
            if active is not None
            else "revoked"
            if latest is not None
            else "not_promoted"
        ),
        promotion_id=visible.id if visible is not None else None,
        exploration_research_run_id=(
            visible.exploration_research_run_id if visible is not None else None
        ),
        validation_research_run_id=(
            visible.validation_research_run_id if visible is not None else None
        ),
        promotion_policy_version=(visible.policy_version if visible is not None else None),
        promoted_at=visible.promoted_at if visible is not None else None,
        created_at=version.created_at,
    )


def signal_to_read(signal: Signal) -> SignalRead:
    return SignalRead(
        id=signal.id,
        strategy_version_id=signal.strategy_version_id,
        strategy_run_id=signal.strategy_run_id,
        strategy_code=signal.strategy_version.strategy.code,
        strategy_version=signal.strategy_version.version,
        market=signal.market,
        symbol=signal.symbol,
        signal_date=signal.signal_date,
        signal_type=signal.signal_type,
        direction=signal.direction,
        confidence=signal.confidence,
        status=signal.status,
        reason=signal.reason,
        expires_at=signal.expires_at,
        details=signal.details,
        created_at=signal.created_at,
    )


def strategy_run_to_read(run: StrategyRun) -> StrategyRunRead:
    return StrategyRunRead(
        id=run.id,
        strategy_version_id=run.strategy_version_id,
        strategy_code=run.strategy_version.strategy.code,
        strategy_version=run.strategy_version.version,
        run_type=run.run_type,
        status=run.status,
        universe=run.universe,
        start_date=run.start_date,
        end_date=run.end_date,
        started_at=run.started_at,
        finished_at=run.finished_at,
        message=run.message,
        created_at=run.created_at,
    )
