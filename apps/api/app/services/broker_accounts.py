from __future__ import annotations

from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.time import ensure_china_timezone, now_china
from app.models import (
    Account,
    BrokerAccountBinding,
    BrokerConnection,
    Portfolio,
    ReconciliationRun,
)
from app.orders.connector import (
    BrokerConnectorError,
    BrokerConnectorSnapshotPuller,
)
from app.orders.provider_policy import is_supported_live_broker
from app.schemas.broker import (
    BrokerAccountBindingCreate,
    BrokerAccountBindingUpdate,
    BrokerAccountSnapshotCreate,
    ReconciliationCreate,
)
from app.services.auth import write_audit
from app.services.broker_admissions import record_shadow_observation
from app.services.reconciliation import (
    run_broker_reconciliation,
    run_broker_snapshot_gap,
)


class BrokerAccountBindingError(ValueError):
    """券商连接、内部账户和外部账户之间的映射无效。"""


class BrokerSnapshotPuller(Protocol):
    def pull_snapshot(
        self,
        *,
        connection_id: str,
        external_account_id: str,
    ) -> BrokerAccountSnapshotCreate:
        """从独立 connector 拉取标准化账户快照。"""


def upsert_broker_account_binding(
    db: Session,
    *,
    user_id: str,
    payload: BrokerAccountBindingCreate,
) -> BrokerAccountBinding:
    connection = db.scalar(
        select(BrokerConnection).where(
            BrokerConnection.id == payload.connection_id,
            BrokerConnection.user_id == user_id,
        )
    )
    portfolio = db.scalar(
        select(Portfolio).where(
            Portfolio.id == payload.portfolio_id,
            Portfolio.user_id == user_id,
        )
    )
    account = db.get(Account, payload.account_id)
    if connection is None:
        raise BrokerAccountBindingError("未找到券商连接。")
    if connection.status != "connected":
        raise BrokerAccountBindingError("券商连接当前不可用，不能绑定账户。")
    if not is_supported_live_broker(
        broker_type=connection.broker_type,
        environment=connection.environment,
    ):
        raise BrokerAccountBindingError("真实交易供应商不在 QMT/PTrade 白名单内。")
    if not connection.capabilities.get("account_snapshot"):
        raise BrokerAccountBindingError("券商连接不支持账户快照，不能启用自动对账。")
    if portfolio is None or account is None or account.portfolio_id != portfolio.id:
        raise BrokerAccountBindingError("未找到可绑定的组合账户。")

    binding = db.scalar(
        select(BrokerAccountBinding).where(
            BrokerAccountBinding.connection_id == connection.id,
            BrokerAccountBinding.account_id == account.id,
        )
    )
    now = now_china()
    if binding is None:
        external_bindings = list(
            db.scalars(
                select(BrokerAccountBinding)
                .options(selectinload(BrokerAccountBinding.account))
                .where(
                    BrokerAccountBinding.connection_id == connection.id,
                    BrokerAccountBinding.external_account_id == payload.external_account_id,
                )
            )
        )
        if any(item.portfolio_id != portfolio.id for item in external_bindings):
            raise BrokerAccountBindingError(
                "同一券商外部账户不能跨投资组合绑定；请先核对现有币种子账户。"
            )
        if any(item.account.currency == account.currency for item in external_bindings):
            raise BrokerAccountBindingError(
                "该券商外部账户已经绑定相同币种的内部账户。"
            )
        binding = BrokerAccountBinding(
            user_id=user_id,
            connection=connection,
            portfolio=portfolio,
            account=account,
            external_account_id=payload.external_account_id,
            status=payload.status,
            reconciliation_interval_minutes=payload.reconciliation_interval_minutes,
            snapshot_max_age_minutes=payload.snapshot_max_age_minutes,
            latest_snapshot={},
            next_reconcile_at=now,
        )
        db.add(binding)
    else:
        if binding.external_account_id != payload.external_account_id:
            raise BrokerAccountBindingError(
                "内部账户已绑定其它券商账户；变更映射前必须先暂停并审查。"
            )
        binding.status = payload.status
        binding.reconciliation_interval_minutes = payload.reconciliation_interval_minutes
        binding.snapshot_max_age_minutes = payload.snapshot_max_age_minutes
        if binding.status == "active" and ensure_china_timezone(binding.next_reconcile_at) > now:
            binding.next_reconcile_at = now
    db.flush()
    write_audit(
        db,
        action="broker.account_binding_upsert",
        entity_type="broker_account_binding",
        entity_id=binding.id,
        user_id=user_id,
        message="券商账户绑定已保存。",
        details={
            "connection_id": connection.id,
            "portfolio_id": portfolio.id,
            "account_id": account.id,
            "external_account_id": binding.external_account_id,
            "status": binding.status,
            "reconciliation_interval_minutes": (binding.reconciliation_interval_minutes),
            "snapshot_max_age_minutes": binding.snapshot_max_age_minutes,
        },
    )
    db.flush()
    db.refresh(binding)
    return binding


def update_broker_account_binding(
    db: Session,
    *,
    binding: BrokerAccountBinding,
    payload: BrokerAccountBindingUpdate,
) -> BrokerAccountBinding:
    now = now_china()
    if payload.status is not None:
        binding.status = payload.status
        if payload.status == "active":
            binding.next_reconcile_at = now
    if payload.reconciliation_interval_minutes is not None:
        binding.reconciliation_interval_minutes = payload.reconciliation_interval_minutes
    if payload.snapshot_max_age_minutes is not None:
        binding.snapshot_max_age_minutes = payload.snapshot_max_age_minutes
    write_audit(
        db,
        action="broker.account_binding_update",
        entity_type="broker_account_binding",
        entity_id=binding.id,
        user_id=binding.user_id,
        message="券商账户绑定策略已更新。",
        details={
            "status": binding.status,
            "reconciliation_interval_minutes": (binding.reconciliation_interval_minutes),
            "snapshot_max_age_minutes": binding.snapshot_max_age_minutes,
        },
    )
    db.flush()
    db.refresh(binding)
    return binding


def list_broker_account_bindings(
    db: Session,
    *,
    user_id: str,
) -> list[BrokerAccountBinding]:
    return list(
        db.scalars(
            select(BrokerAccountBinding)
            .options(
                selectinload(BrokerAccountBinding.connection),
                selectinload(BrokerAccountBinding.account),
                selectinload(BrokerAccountBinding.portfolio),
            )
            .where(BrokerAccountBinding.user_id == user_id)
            .order_by(BrokerAccountBinding.created_at.asc(), BrokerAccountBinding.id.asc())
        )
    )


def get_broker_account_binding(
    db: Session,
    *,
    user_id: str,
    binding_id: str,
) -> BrokerAccountBinding | None:
    return db.scalar(
        select(BrokerAccountBinding)
        .options(
            selectinload(BrokerAccountBinding.connection),
            selectinload(BrokerAccountBinding.account),
            selectinload(BrokerAccountBinding.portfolio),
        )
        .where(
            BrokerAccountBinding.id == binding_id,
            BrokerAccountBinding.user_id == user_id,
        )
    )


def ingest_broker_account_snapshot(
    db: Session,
    *,
    binding: BrokerAccountBinding,
    snapshot: BrokerAccountSnapshotCreate,
    received_at: datetime | None = None,
) -> ReconciliationRun:
    timestamp = received_at or now_china()
    snapshot_as_of = ensure_china_timezone(snapshot.as_of)
    if snapshot_as_of > timestamp + timedelta(minutes=5):
        raise BrokerAccountBindingError("券商账户快照时间不能显著晚于接收时间。")
    if binding.snapshot_as_of is not None and snapshot_as_of < ensure_china_timezone(
        binding.snapshot_as_of
    ):
        raise BrokerAccountBindingError("券商账户快照发生时间早于已接收版本。")
    if snapshot.currency != binding.account.currency:
        raise BrokerAccountBindingError("券商账户快照币种与内部账户不一致。")

    binding.latest_snapshot = snapshot.model_dump(mode="json")
    binding.snapshot_as_of = snapshot_as_of
    binding.snapshot_received_at = timestamp
    binding.last_error = None
    run = run_broker_reconciliation(
        db,
        user_id=binding.user_id,
        binding_id=binding.id,
        payload=_reconciliation_payload(binding, snapshot),
    )
    record_shadow_observation(
        db,
        binding=binding,
        reconciliation_status=run.status,
        reconciliation_run_id=run.id,
        reconciliation_summary=run.summary,
        snapshot=snapshot,
        observed_at=timestamp,
    )
    binding.last_error = None if run.status == "passed" else "最近一次券商账户对账存在阻断差异。"
    binding.last_reconciled_at = timestamp
    binding.last_reconciliation_run_id = run.id
    binding.next_reconcile_at = timestamp + timedelta(
        minutes=binding.reconciliation_interval_minutes
    )
    binding.connection.last_synced_at = timestamp
    db.flush()
    return run


def reconcile_due_broker_accounts(
    db: Session,
    *,
    checked_at: datetime | None = None,
    limit: int = 100,
    snapshot_puller: BrokerSnapshotPuller | None = None,
) -> list[ReconciliationRun]:
    timestamp = checked_at or now_china()
    bindings = list(
        db.scalars(
            select(BrokerAccountBinding)
            .options(
                selectinload(BrokerAccountBinding.connection),
                selectinload(BrokerAccountBinding.account),
                selectinload(BrokerAccountBinding.portfolio),
            )
            .where(
                BrokerAccountBinding.status == "active",
                BrokerAccountBinding.next_reconcile_at <= timestamp,
            )
            .order_by(
                BrokerAccountBinding.next_reconcile_at.asc(),
                BrokerAccountBinding.id.asc(),
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    )
    runs: list[ReconciliationRun] = []
    for binding in bindings:
        if binding.connection.capabilities.get("account_snapshot_pull") is True:
            active_puller = snapshot_puller or BrokerConnectorSnapshotPuller()
            try:
                pulled_snapshot = active_puller.pull_snapshot(
                    connection_id=binding.connection_id,
                    external_account_id=binding.external_account_id,
                )
                run = ingest_broker_account_snapshot(
                    db,
                    binding=binding,
                    snapshot=pulled_snapshot,
                    received_at=timestamp,
                )
                write_audit(
                    db,
                    action="broker.account_snapshot_pulled",
                    entity_type="broker_account_binding",
                    entity_id=binding.id,
                    user_id=binding.user_id,
                    message="券商账户快照已通过独立 connector 主动拉取并对账。",
                    details={
                        "connection_id": binding.connection_id,
                        "external_account_id": binding.external_account_id,
                        "snapshot_as_of": pulled_snapshot.as_of.isoformat(),
                        "reconciliation_run_id": run.id,
                        "status": run.status,
                    },
                )
                runs.append(run)
                continue
            except (BrokerConnectorError, BrokerAccountBindingError) as exc:
                message = f"券商账户主动补拉失败，已阻断后续提交：{exc}"
                run = run_broker_snapshot_gap(
                    db,
                    binding=binding,
                    checked_at=timestamp,
                    issue_type="broker_snapshot_pull_failed",
                    message=message,
                )
                binding.last_error = message
                binding.last_reconciled_at = timestamp
                binding.last_reconciliation_run_id = run.id
                binding.next_reconcile_at = timestamp + timedelta(
                    minutes=binding.reconciliation_interval_minutes
                )
                runs.append(run)
                continue
        snapshot = _fresh_snapshot_or_none(binding, checked_at=timestamp)
        if snapshot is None:
            issue_type = (
                "broker_snapshot_missing"
                if binding.snapshot_as_of is None
                else "broker_snapshot_stale"
            )
            message = (
                "券商账户尚未收到可对账快照，已阻断后续提交。"
                if issue_type == "broker_snapshot_missing"
                else "券商账户快照已过期，已阻断后续提交。"
            )
            run = run_broker_snapshot_gap(
                db,
                binding=binding,
                checked_at=timestamp,
                issue_type=issue_type,
                message=message,
            )
            binding.last_error = message
        else:
            run = run_broker_reconciliation(
                db,
                user_id=binding.user_id,
                binding_id=binding.id,
                payload=_reconciliation_payload(binding, snapshot),
            )
            binding.last_error = (
                None if run.status == "passed" else "最近一次券商账户对账存在阻断差异。"
            )
        binding.last_reconciled_at = timestamp
        binding.last_reconciliation_run_id = run.id
        binding.next_reconcile_at = timestamp + timedelta(
            minutes=binding.reconciliation_interval_minutes
        )
        runs.append(run)
    db.flush()
    return runs


def _fresh_snapshot_or_none(
    binding: BrokerAccountBinding,
    *,
    checked_at: datetime,
) -> BrokerAccountSnapshotCreate | None:
    if not binding.latest_snapshot or binding.snapshot_as_of is None:
        return None
    snapshot_as_of = ensure_china_timezone(binding.snapshot_as_of)
    if snapshot_as_of < checked_at - timedelta(minutes=binding.snapshot_max_age_minutes):
        return None
    try:
        return BrokerAccountSnapshotCreate.model_validate(binding.latest_snapshot)
    except ValueError:
        return None


def _reconciliation_payload(
    binding: BrokerAccountBinding,
    snapshot: BrokerAccountSnapshotCreate,
) -> ReconciliationCreate:
    return ReconciliationCreate(
        portfolio_id=binding.portfolio_id,
        account_id=binding.account_id,
        broker_type=binding.connection.broker_type,
        environment=binding.connection.environment,
        **snapshot.model_dump(),
    )
