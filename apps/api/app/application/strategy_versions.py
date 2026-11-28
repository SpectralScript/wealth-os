"""业务登记与使用授权。制品由管理员安装，读取目录时只验真。"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cached_property
from types import FunctionType
from typing import Any
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.quant_gateway import QuantGateway
from app.core.time import now_china
from app.domain.strategy_versions import StrategyPackageError, StrategyReceipt
from app.infrastructure.strategy_packages import StrategyPackages, current_source_identity
from app.models.strategy_version import StrategyVersion
from app.services.auth import write_audit

EDITORS = frozenset({"admin", "operator", "researcher"})
PAGE_SIZE = 24


class StrategyVersionConflict(ValueError):
    """版本登记、可用状态或当前制品有冲突。"""


class StrategyVersions:
    def __init__(
        self, db: Session, packages: StrategyPackages, *, owner: str, roles: frozenset[str]
    ):
        self.db = db
        self.packages = packages
        self.owner = owner
        self.can_manage = bool(roles & EDITORS)

    def _require_editor(self) -> None:
        if not self.can_manage:
            raise ExecutionForbiddenError("当前账号无权登记或启停策略版本。")

    def owned(self, version_id: str, *, lock: bool = False) -> StrategyVersion:
        selection = select(StrategyVersion).where(
            StrategyVersion.id == version_id, StrategyVersion.owner_user_id == self.owner
        )
        row = self.db.scalar(selection.with_for_update() if lock else selection)
        if row is None:
            raise ExecutionNotFoundError("未找到该策略版本。")
        return row

    @staticmethod
    def _view(row: StrategyVersion, current: StrategyReceipt | None) -> dict[str, Any]:
        return {
            "id": row.id,
            "artifact_id": row.artifact_id,
            "receipt": row.receipt,
            "enabled": row.enabled,
            "revision": row.revision,
            "available": row.enabled
            and current is not None
            and row.receipt == current.model_dump(mode="json"),
        }

    def list(self, offset: int) -> dict[str, Any]:
        rows = list(
            self.db.scalars(
                select(StrategyVersion)
                .where(StrategyVersion.owner_user_id == self.owner)
                .order_by(StrategyVersion.name, StrategyVersion.version)
                .offset(offset)
                .limit(PAGE_SIZE + 1)
            )
        )
        issue = None
        rejected = 0
        try:
            if self.can_manage:
                installed, rejected = self.packages.discover()
            else:
                installed = {}
                for row in rows[:PAGE_SIZE]:
                    try:
                        installed[row.artifact_id] = self.packages.inspect(row.artifact_id)
                    except StrategyPackageError:
                        continue
            identity = current_source_identity() if installed else None
            packages = {
                key: item for key, item in installed.items() if item.source_identity == identity
            }
            rejected += len(installed) - len(packages)
        except StrategyPackageError as error:
            packages = {}
            issue = str(error)
        return {
            "can_manage": self.can_manage,
            "catalog_configured": self.can_manage and self.packages.root is not None,
            "catalog_issue": issue if self.can_manage else None,
            "rejected_packages": rejected if self.can_manage else 0,
            "packages": [
                {"artifact_id": key, "receipt": receipt} for key, receipt in packages.items()
            ]
            if self.can_manage
            else [],
            "items": [self._view(row, packages.get(row.artifact_id)) for row in rows[:PAGE_SIZE]],
            "next_offset": offset + PAGE_SIZE if len(rows) > PAGE_SIZE else None,
        }

    def _current(self, artifact_id: str) -> StrategyReceipt:
        current = self.packages.inspect(artifact_id)
        if current.source_identity != current_source_identity():
            raise StrategyVersionConflict("策略制品绑定的源码环境已变化，请安装新版本。")
        return current

    @cached_property
    def _inspection_source_identity(self) -> str | None:
        try:
            return current_source_identity()
        except StrategyPackageError:
            return None

    def is_available(self, version: StrategyVersion) -> bool:
        identity = self._inspection_source_identity if version.enabled else None
        if identity is None:
            return False
        try:
            current = self.packages.inspect(version.artifact_id)
        except StrategyPackageError:
            return False
        return current.source_identity == identity and version.receipt == current.model_dump(
            mode="json"
        )

    def register(self, artifact_id: str) -> dict[str, Any]:
        self._require_editor()
        receipt = self._current(artifact_id)
        package = receipt.package
        model = StrategyVersion
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        statement = (
            insert(model)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                name=package.name,
                version=package.version,
                artifact_id=artifact_id,
                receipt=receipt.model_dump(mode="json"),
                enabled=True,
                revision=1,
                created_at=now_china(),
            )
            .on_conflict_do_nothing(index_elements=[model.owner_user_id, model.name, model.version])
        )
        registered = self.db.scalar(statement.returning(model.id))
        row = self.db.scalars(
            select(model).where(
                model.owner_user_id == self.owner,
                model.name == package.name,
                model.version == package.version,
            )
        ).one()
        if row.artifact_id != artifact_id or row.receipt != receipt.model_dump(mode="json"):
            raise StrategyVersionConflict("同名同版本已登记其他制品，请使用新版本。")
        view = self._view(row, receipt)
        if registered:
            write_audit(
                self.db,
                "strategy_version.registered",
                "StrategyVersion",
                "已登记固定策略版本。",
                self.owner,
                row.id,
                {"artifact_id": artifact_id},
            )
        self.db.commit()
        return view

    def set_enabled(self, version_id: str, *, enabled: bool, revision: int) -> dict[str, Any]:
        self._require_editor()
        row = self.owned(version_id)
        if row.revision != revision:
            raise StrategyVersionConflict("策略版本状态已变化，请刷新后重试。")
        receipt = self._current(row.artifact_id) if enabled else None
        if receipt is not None and row.receipt != receipt.model_dump(mode="json"):
            raise StrategyVersionConflict("策略制品与登记时的回执不同。")
        if row.enabled != enabled:
            updated = self.db.scalar(
                update(StrategyVersion)
                .where(
                    StrategyVersion.id == version_id,
                    StrategyVersion.owner_user_id == self.owner,
                    StrategyVersion.revision == revision,
                )
                .values(enabled=enabled, revision=revision + 1)
                .returning(StrategyVersion.id)
            )
            if updated is None:
                raise StrategyVersionConflict("策略版本状态已变化，请刷新后重试。")
            write_audit(
                self.db,
                "strategy_version.availability_changed",
                "StrategyVersion",
                "已更新策略版本启用状态。",
                self.owner,
                version_id,
                {"enabled": enabled},
            )
        view = self._view(row, receipt)
        self.db.commit()
        return view

    def execution_receipt(
        self, version_id: str, *, revision: int | None = None, lock: bool = False
    ) -> StrategyReceipt:
        self._require_editor()
        row = self.owned(version_id, lock=lock)
        if not row.enabled:
            raise StrategyVersionConflict("该策略版本已禁用。")
        if revision is not None and row.revision != revision:
            raise StrategyVersionConflict("策略版本修订已变化，请刷新后重新预检。")
        receipt = self._current(row.artifact_id)
        if row.receipt != receipt.model_dump(mode="json"):
            raise StrategyVersionConflict("策略制品与登记时的回执不同。")
        return receipt

    @contextmanager
    def resolve(self, version_id: str, gateway: QuantGateway) -> Iterator[FunctionType]:
        receipt = self.execution_receipt(version_id)
        with self.packages.load(gateway, receipt) as entry:
            yield entry
