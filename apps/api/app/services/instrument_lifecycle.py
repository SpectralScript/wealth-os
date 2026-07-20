from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime, time

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.time import CHINA_TZ, now_china
from app.models import (
    CorporateAction,
    DataQualityIssue,
    Instrument,
    InstrumentIdentifier,
    InstrumentLifecycleEventApplication,
    Market,
    Order,
    OrderPlan,
    Position,
)
from app.orders.state_machine import transition_order_plan
from app.schemas.corporate_action import CorporateActionSymbolChangeCreate
from app.services.auth import write_audit
from app.services.instrument_identity import (
    change_instrument_ticker,
    ensure_ticker_identifier,
)

OFFICIAL_LIFECYCLE_PROVIDER = "official_document_import"
SYMBOL_CHANGE_ACTION_TYPE = "symbol_change"
ACTIVE_ORDER_STATUSES = {
    "pending_submit",
    "submitted",
    "partially_filled",
    "cancel_pending",
}
INVALIDATABLE_PLAN_STATUSES = {"draft", "risk_checked", "approved"}


class InstrumentLifecycleError(ValueError):
    """证券身份事件缺少权威证据或无法安全登记。"""


def list_instrument_lifecycle_applications(
    db: Session,
    *,
    status: str | None = None,
    limit: int = 100,
) -> list[InstrumentLifecycleEventApplication]:
    statement = (
        select(InstrumentLifecycleEventApplication)
        .options(
            selectinload(InstrumentLifecycleEventApplication.corporate_action)
        )
        .order_by(
            InstrumentLifecycleEventApplication.effective_date.desc(),
            InstrumentLifecycleEventApplication.created_at.desc(),
        )
        .limit(limit)
    )
    if status is not None:
        statement = statement.where(
            InstrumentLifecycleEventApplication.status == status
        )
    return list(db.scalars(statement))


def register_symbol_change(
    db: Session,
    *,
    user_id: str,
    payload: CorporateActionSymbolChangeCreate,
) -> InstrumentLifecycleEventApplication:
    """登记权威证券代码变更，不直接改写当前证券身份。"""

    observed_at = now_china()
    if payload.source_published_at > observed_at:
        raise InstrumentLifecycleError("权威来源发布时间不能晚于当前时间。")
    market_codes = {
        payload.market,
        {"CN": "CN_A", "CN_A": "CN"}.get(payload.market, payload.market),
    }
    source_identity = {
        "source_authority": payload.source_authority,
        "source_document_id": payload.source_document_id,
    }
    source_event_id = (
        "symbol-change:"
        + hashlib.sha256(_canonical_json(source_identity).encode("utf-8")).hexdigest()[:40]
    )
    terms: dict[str, object] = {
        "old_symbol": payload.current_symbol,
        "new_symbol": payload.new_symbol,
        "effective_date": payload.effective_date.isoformat(),
        "source_authority": payload.source_authority,
        "source_document_id": payload.source_document_id,
        "source_reference": payload.source_reference,
        "source_published_at": payload.source_published_at.isoformat(),
        "terms_confirmation": "explicit_authoritative_document",
    }
    existing_source = db.scalar(
        select(CorporateAction)
        .where(
            CorporateAction.provider_code == OFFICIAL_LIFECYCLE_PROVIDER,
            CorporateAction.source_event_id == source_event_id,
        )
        .order_by(CorporateAction.created_at.desc())
        .limit(1)
    )
    if existing_source is not None:
        existing_application = db.scalar(
            select(InstrumentLifecycleEventApplication)
            .options(
                selectinload(
                    InstrumentLifecycleEventApplication.corporate_action
                )
            )
            .where(
                InstrumentLifecycleEventApplication.corporate_action_id
                == existing_source.id
            )
        )
        if (
            existing_source.action_type != SYMBOL_CHANGE_ACTION_TYPE
            or existing_source.ex_date != payload.effective_date
            or existing_source.terms != terms
            or existing_application is None
            or existing_application.evidence.get("market") not in market_codes
        ):
            raise InstrumentLifecycleError(
                "该权威文件编号已登记为不同的证券事件，不能覆盖原始证据。"
            )
        return existing_application

    instrument = db.scalar(
        select(Instrument)
        .join(Market)
        .options(selectinload(Instrument.market), selectinload(Instrument.exchange))
        .where(
            Market.code.in_(market_codes),
            Instrument.symbol == payload.current_symbol,
        )
        .limit(1)
    )
    if instrument is None:
        raise InstrumentLifecycleError(
            "未找到当前代码对应的永久证券标识，请先同步证券主数据。"
        )
    if instrument.listed_on is not None and payload.effective_date < instrument.listed_on:
        raise InstrumentLifecycleError("代码变更生效日不能早于证券上市日。")
    ensure_ticker_identifier(
        db,
        instrument=instrument,
        provider_code=OFFICIAL_LIFECYCLE_PROVIDER,
        known_at=observed_at,
        ingested_at=observed_at,
    )

    source_payload: dict[str, object] = {
        "instrument_id": instrument.id,
        "action_type": SYMBOL_CHANGE_ACTION_TYPE,
        "effective_date": payload.effective_date.isoformat(),
        "terms": terms,
    }
    source_hash = _stable_hash(source_payload)
    conflicting_event = db.scalar(
        select(InstrumentLifecycleEventApplication).where(
            InstrumentLifecycleEventApplication.instrument_id == instrument.id,
            InstrumentLifecycleEventApplication.event_type
            == SYMBOL_CHANGE_ACTION_TYPE,
            InstrumentLifecycleEventApplication.effective_date
            == payload.effective_date,
        )
    )
    if conflicting_event is not None:
        raise InstrumentLifecycleError(
            "同一证券在该生效日已有代码变更事件；请核对权威文件，而不是重复登记。"
        )

    action = CorporateAction(
        instrument_id=instrument.id,
        action_type=SYMBOL_CHANGE_ACTION_TYPE,
        provider_code=OFFICIAL_LIFECYCLE_PROVIDER,
        source_event_id=source_event_id,
        source_hash=source_hash,
        ex_date=payload.effective_date,
        record_date=None,
        payable_date=None,
        effective_at=datetime.combine(
            payload.effective_date,
            time.min,
            tzinfo=CHINA_TZ,
        ),
        known_at=observed_at,
        ingested_at=observed_at,
        status="confirmed",
        terms=terms,
    )
    application = InstrumentLifecycleEventApplication(
        corporate_action=action,
        instrument_id=instrument.id,
        event_type=SYMBOL_CHANGE_ACTION_TYPE,
        effective_date=payload.effective_date,
        status="scheduled",
        input_hash=source_hash,
        evidence={
            "registered_by": user_id,
            "registered_at": observed_at.isoformat(),
            "market": instrument.market.code,
            "old_symbol": payload.current_symbol,
            "new_symbol": payload.new_symbol,
        },
    )
    db.add_all([action, application])
    db.flush()
    write_audit(
        db,
        action="instrument_lifecycle.symbol_change_registered",
        entity_type="instrument_lifecycle_event_application",
        entity_id=application.id,
        user_id=user_id,
        message="已登记带权威来源的证券代码变更事件。",
        details={
            "corporate_action_id": action.id,
            "instrument_id": instrument.id,
            "market": instrument.market.code,
            "old_symbol": payload.current_symbol,
            "new_symbol": payload.new_symbol,
            "effective_date": payload.effective_date.isoformat(),
            "source_authority": payload.source_authority,
            "source_document_id": payload.source_document_id,
            "source_reference": payload.source_reference,
            "source_hash": source_hash,
        },
    )
    return application


def process_instrument_lifecycle_application(
    db: Session,
    *,
    application_id: str,
    as_of: date,
    actor_user_id: str | None = None,
) -> InstrumentLifecycleEventApplication:
    application = db.scalar(
        select(InstrumentLifecycleEventApplication)
        .options(
            selectinload(InstrumentLifecycleEventApplication.corporate_action)
        )
        .where(InstrumentLifecycleEventApplication.id == application_id)
        .with_for_update()
    )
    if application is None:
        raise InstrumentLifecycleError("未找到证券身份事件应用状态。")
    if application.effective_date > as_of or application.status == "applied":
        return application
    return _apply_symbol_change(
        db,
        application=application,
        actor_user_id=actor_user_id,
    )


def process_due_instrument_lifecycle_events(
    db: Session,
    *,
    as_of: date,
    actor_user_id: str | None = None,
) -> list[InstrumentLifecycleEventApplication]:
    """按生效日顺序重试到期事件；阻断事件保留证据，不影响其他证券。"""

    application_ids = list(
        db.scalars(
            select(InstrumentLifecycleEventApplication.id)
            .where(
                InstrumentLifecycleEventApplication.status.in_(
                    {"scheduled", "blocked"}
                ),
                InstrumentLifecycleEventApplication.effective_date <= as_of,
            )
            .order_by(
                InstrumentLifecycleEventApplication.effective_date.asc(),
                InstrumentLifecycleEventApplication.created_at.asc(),
                InstrumentLifecycleEventApplication.id.asc(),
            )
        )
    )
    results: list[InstrumentLifecycleEventApplication] = []
    for application_id in application_ids:
        with db.begin_nested():
            results.append(
                process_instrument_lifecycle_application(
                    db,
                    application_id=application_id,
                    as_of=as_of,
                    actor_user_id=actor_user_id,
                )
            )
    return results


def _apply_symbol_change(
    db: Session,
    *,
    application: InstrumentLifecycleEventApplication,
    actor_user_id: str | None,
) -> InstrumentLifecycleEventApplication:
    now = now_china()
    action = application.corporate_action
    application.attempt_count += 1
    validation_error = _validate_application(application)
    if validation_error is not None:
        return _block_application(
            db,
            application=application,
            reason=validation_error,
            actor_user_id=actor_user_id,
        )
    old_symbol = str(action.terms["old_symbol"])
    new_symbol = str(action.terms["new_symbol"])
    instrument = db.scalar(
        select(Instrument)
        .options(selectinload(Instrument.market), selectinload(Instrument.exchange))
        .where(Instrument.id == application.instrument_id)
        .with_for_update()
    )
    if instrument is None:
        return _block_application(
            db,
            application=application,
            reason="永久证券标识不存在，不能应用代码变更。",
            actor_user_id=actor_user_id,
        )
    if instrument.symbol == new_symbol:
        identifier = _new_identifier(
            db,
            instrument_id=instrument.id,
            new_symbol=new_symbol,
            effective_date=application.effective_date,
        )
        if identifier is not None:
            return _mark_applied(
                db,
                application=application,
                identifier=identifier,
                old_symbol=old_symbol,
                new_symbol=new_symbol,
                position_ids=[],
                rejected_plan_ids=[],
                actor_user_id=actor_user_id,
                recovered=True,
            )
    if instrument.symbol != old_symbol:
        return _block_application(
            db,
            application=application,
            reason=(
                f"当前证券代码为 {instrument.symbol}，与权威事件旧代码 "
                f"{old_symbol} 不一致。"
            ),
            actor_user_id=actor_user_id,
        )

    conflicting_instrument = db.scalar(
        select(Instrument).where(
            Instrument.market_id == instrument.market_id,
            Instrument.symbol == new_symbol,
            Instrument.id != instrument.id,
        )
    )
    if conflicting_instrument is not None:
        return _block_application(
            db,
            application=application,
            reason="新证券代码已被同一市场的其他永久证券标识占用。",
            actor_user_id=actor_user_id,
        )
    overlapping_self_identifier = db.scalar(
        select(InstrumentIdentifier)
        .where(
            InstrumentIdentifier.instrument_id == instrument.id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value != new_symbol,
            InstrumentIdentifier.valid_from >= application.effective_date,
        )
        .limit(1)
    )
    if overlapping_self_identifier is not None:
        return _block_application(
            db,
            application=application,
            reason=(
                "旧 ticker 的有效期起点不早于代码变更生效日，"
                "无法生成不重叠历史；请先修复证券主数据日期。"
            ),
            actor_user_id=actor_user_id,
        )
    conflicting_identifier = db.scalar(
        select(InstrumentIdentifier)
        .join(Instrument)
        .where(
            Instrument.market_id == instrument.market_id,
            InstrumentIdentifier.instrument_id != instrument.id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value == new_symbol,
            InstrumentIdentifier.valid_from <= application.effective_date,
            or_(
                InstrumentIdentifier.valid_to.is_(None),
                InstrumentIdentifier.valid_to >= application.effective_date,
            ),
        )
        .limit(1)
    )
    if conflicting_identifier is not None:
        return _block_application(
            db,
            application=application,
            reason="新证券代码在生效日与其他证券的历史标识有效期冲突。",
            actor_user_id=actor_user_id,
        )

    active_orders = list(
        db.scalars(
            select(Order)
            .where(
                Order.instrument_id == instrument.id,
                Order.status.in_(ACTIVE_ORDER_STATUSES),
            )
            .order_by(Order.created_at.asc(), Order.id.asc())
        )
    )
    if active_orders:
        return _block_application(
            db,
            application=application,
            reason=(
                "存在待提交、已提交、部分成交或撤单中的活动订单；"
                "必须先由券商回报确认订单终态再重试代码变更。"
            ),
            actor_user_id=actor_user_id,
            extra_evidence={"active_order_ids": [order.id for order in active_orders]},
        )

    plan_candidates = list(
        db.scalars(
            select(OrderPlan)
            .where(
                or_(
                    OrderPlan.instrument_id == instrument.id,
                    (
                        OrderPlan.instrument_id.is_(None)
                        & (OrderPlan.market == instrument.market.code)
                        & (OrderPlan.symbol == old_symbol)
                    ),
                ),
                OrderPlan.status.in_(INVALIDATABLE_PLAN_STATUSES),
                ~OrderPlan.orders.any(),
            )
            .order_by(OrderPlan.created_at.asc(), OrderPlan.id.asc())
        )
    )
    rejection_reason = (
        f"证券代码已于 {application.effective_date.isoformat()} 从 "
        f"{old_symbol} 变更为 {new_symbol}，原计划的行情与风控证据已失效。"
    )
    for plan in plan_candidates:
        plan.status = transition_order_plan(plan.status, "rejected")
        plan.risk_status = "BLOCK"
        plan.warn_reason = rejection_reason
        plan.rejected_at = now
        write_audit(
            db,
            action="orders.plan_invalidated_by_symbol_change",
            entity_type="order_plan",
            entity_id=plan.id,
            user_id=plan.user_id,
            message="证券代码变更已使未提交订单计划失效。",
            details={
                "instrument_lifecycle_event_application_id": application.id,
                "instrument_id": instrument.id,
                "old_symbol": old_symbol,
                "new_symbol": new_symbol,
                "effective_date": application.effective_date.isoformat(),
            },
        )

    positions = list(
        db.scalars(
            select(Position)
            .where(Position.instrument_id == instrument.id)
            .order_by(Position.id.asc())
            .with_for_update()
        )
    )
    identifier = change_instrument_ticker(
        db,
        instrument=instrument,
        new_symbol=new_symbol,
        effective_from=application.effective_date,
        provider_code=OFFICIAL_LIFECYCLE_PROVIDER,
        known_at=action.known_at,
        ingested_at=now,
        metadata={
            "corporate_action_id": action.id,
            "instrument_lifecycle_event_application_id": application.id,
            "source_hash": action.source_hash,
        },
    )
    for position in positions:
        position.symbol = new_symbol
    return _mark_applied(
        db,
        application=application,
        identifier=identifier,
        old_symbol=old_symbol,
        new_symbol=new_symbol,
        position_ids=[position.id for position in positions],
        rejected_plan_ids=[plan.id for plan in plan_candidates],
        actor_user_id=actor_user_id,
        recovered=False,
    )


def _validate_application(
    application: InstrumentLifecycleEventApplication,
) -> str | None:
    action = application.corporate_action
    if application.event_type != SYMBOL_CHANGE_ACTION_TYPE:
        return "不支持的证券身份事件类型。"
    if (
        action.instrument_id != application.instrument_id
        or action.action_type != SYMBOL_CHANGE_ACTION_TYPE
        or action.provider_code != OFFICIAL_LIFECYCLE_PROVIDER
        or action.source_hash != application.input_hash
        or action.ex_date != application.effective_date
    ):
        return "证券身份事件与冻结的权威来源哈希不一致。"
    required_terms = {
        "old_symbol",
        "new_symbol",
        "effective_date",
        "source_authority",
        "source_document_id",
        "source_reference",
        "source_published_at",
        "terms_confirmation",
    }
    if not required_terms.issubset(action.terms):
        return "权威代码变更条款不完整。"
    if action.terms["effective_date"] != application.effective_date.isoformat():
        return "权威条款中的生效日与应用状态不一致。"
    if action.terms["old_symbol"] == action.terms["new_symbol"]:
        return "权威条款中的新旧证券代码相同。"
    source_reference = str(action.terms["source_reference"])
    if not source_reference.startswith("https://"):
        return "权威来源不是 HTTPS 地址。"
    source_payload: dict[str, object] = {
        "instrument_id": action.instrument_id,
        "action_type": action.action_type,
        "effective_date": application.effective_date.isoformat(),
        "terms": action.terms,
    }
    if _stable_hash(source_payload) != action.source_hash:
        return "权威条款内容已被改写，来源哈希校验失败。"
    return None


def _block_application(
    db: Session,
    *,
    application: InstrumentLifecycleEventApplication,
    reason: str,
    actor_user_id: str | None,
    extra_evidence: dict[str, object] | None = None,
) -> InstrumentLifecycleEventApplication:
    application.status = "blocked"
    application.last_error = reason
    application.evidence = {
        **application.evidence,
        **(extra_evidence or {}),
        "last_attempt_at": now_china().isoformat(),
    }
    _record_blocking_issue(db, application=application, reason=reason)
    write_audit(
        db,
        action="instrument_lifecycle.symbol_change_blocked",
        entity_type="instrument_lifecycle_event_application",
        entity_id=application.id,
        user_id=actor_user_id,
        message="证券代码变更因安全条件不满足而保持阻断。",
        details={
            "corporate_action_id": application.corporate_action_id,
            "instrument_id": application.instrument_id,
            "effective_date": application.effective_date.isoformat(),
            "attempt_count": application.attempt_count,
            "reason": reason,
            **(extra_evidence or {}),
        },
    )
    db.flush()
    return application


def _mark_applied(
    db: Session,
    *,
    application: InstrumentLifecycleEventApplication,
    identifier: InstrumentIdentifier,
    old_symbol: str,
    new_symbol: str,
    position_ids: list[str],
    rejected_plan_ids: list[str],
    actor_user_id: str | None,
    recovered: bool,
) -> InstrumentLifecycleEventApplication:
    applied_at = now_china()
    application.status = "applied"
    application.last_error = None
    application.applied_at = applied_at
    application.evidence = {
        **application.evidence,
        "applied_at": applied_at.isoformat(),
        "new_identifier_id": identifier.id,
        "updated_position_ids": position_ids,
        "rejected_order_plan_ids": rejected_plan_ids,
        "recovered_from_materialized_identity": recovered,
    }
    issues = list(
        db.scalars(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == "instrument_master",
                DataQualityIssue.issue_type
                == "symbol_change_application_blocked",
                DataQualityIssue.status == "OPEN",
            )
        )
    )
    for issue in issues:
        if issue.evidence.get("application_id") == application.id:
            issue.status = "RESOLVED"
            issue.resolved_at = applied_at
    write_audit(
        db,
        action="instrument_lifecycle.symbol_change_applied",
        entity_type="instrument_lifecycle_event_application",
        entity_id=application.id,
        user_id=actor_user_id,
        message="证券代码变更已应用到永久证券身份和当前持仓。",
        details={
            "corporate_action_id": application.corporate_action_id,
            "instrument_id": application.instrument_id,
            "old_symbol": old_symbol,
            "new_symbol": new_symbol,
            "effective_date": application.effective_date.isoformat(),
            "new_identifier_id": identifier.id,
            "updated_position_ids": position_ids,
            "rejected_order_plan_ids": rejected_plan_ids,
            "recovered": recovered,
        },
    )
    db.flush()
    return application


def _record_blocking_issue(
    db: Session,
    *,
    application: InstrumentLifecycleEventApplication,
    reason: str,
) -> None:
    existing = list(
        db.scalars(
            select(DataQualityIssue).where(
                DataQualityIssue.dataset == "instrument_master",
                DataQualityIssue.issue_type
                == "symbol_change_application_blocked",
                DataQualityIssue.status == "OPEN",
            )
        )
    )
    for issue in existing:
        if issue.evidence.get("application_id") == application.id:
            issue.description = reason
            issue.evidence = {
                **issue.evidence,
                "attempt_count": application.attempt_count,
                "last_attempt_at": now_china().isoformat(),
            }
            return
    action = application.corporate_action
    db.add(
        DataQualityIssue(
            dataset="instrument_master",
            provider_code=action.provider_code,
            market=(
                str(application.evidence.get("market"))
                if application.evidence.get("market")
                else None
            ),
            symbol=str(action.terms.get("old_symbol") or ""),
            issue_type="symbol_change_application_blocked",
            severity="critical",
            issue_date=application.effective_date,
            description=reason,
            evidence={
                "application_id": application.id,
                "corporate_action_id": action.id,
                "instrument_id": application.instrument_id,
                "source_hash": action.source_hash,
                "attempt_count": application.attempt_count,
                "last_attempt_at": now_china().isoformat(),
            },
            status="OPEN",
        )
    )


def _new_identifier(
    db: Session,
    *,
    instrument_id: str,
    new_symbol: str,
    effective_date: date,
) -> InstrumentIdentifier | None:
    return db.scalar(
        select(InstrumentIdentifier).where(
            InstrumentIdentifier.instrument_id == instrument_id,
            InstrumentIdentifier.identifier_type == "ticker",
            InstrumentIdentifier.value == new_symbol,
            InstrumentIdentifier.provider_code == OFFICIAL_LIFECYCLE_PROVIDER,
            InstrumentIdentifier.valid_from == effective_date,
            InstrumentIdentifier.is_primary.is_(True),
        )
    )


def _stable_hash(payload: Mapping[str, object]) -> str:
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def _canonical_json(payload: Mapping[str, object]) -> str:
    return json.dumps(
        payload,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
