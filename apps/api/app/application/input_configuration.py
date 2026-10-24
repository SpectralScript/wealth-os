"""冻结精确授权来源与公共定义；宿主配置不冒充量化 Dataset。"""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, date, datetime
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.data_preparation import preparation_source
from app.application.fixed_data import FixedDataCorruptionError
from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantGateway,
    QuantGatewayArtifactError,
    QuantGatewayError,
    QuantGatewayInputError,
)
from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogServiceUnavailableError,
    CatalogValidationError,
)
from app.domain.data_preparation import freeze_preparation_input
from app.domain.input_configuration import InputConfigurationRequest, dataset_blockers
from app.domain.risk_execution import canonical, content_hash
from app.models import AuditLog, User
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputConfiguration
from app.models.program_run import ProgramRunRecord

_WRITE_ROLES = {"admin", "operator", "researcher"}
_READ_ROLES = _WRITE_ROLES | {"viewer", "trader"}


class InputConfigurationConflictError(ValueError):
    """冻结输入与当前环境、来源或技术桥接不相容。"""


class InputConfigurations:
    def __init__(self, sessions: Callable[[], Session], gateway: QuantGateway):
        self.sessions, self.gateway = sessions, gateway

    def options(self, principal: CatalogPrincipal) -> dict[str, Any]:
        self._require(principal)
        definitions = self._call(self.gateway.describe_input_definitions)
        return {
            **asdict(definitions),
            "can_freeze": bool(principal.roles & _WRITE_ROLES),
            "dataset_status": "blocked",
            "blockers": dataset_blockers(),
        }

    def freeze(
        self, principal: CatalogPrincipal, request: InputConfigurationRequest
    ) -> dict[str, Any]:
        self._require(principal, write=True)
        with self.sessions() as db, db.begin():
            # 同一主体串行登记，避免重复请求和配置上限的并发竞态。
            user = db.scalar(
                select(User)
                .where(User.id == principal.subject.removeprefix("user:"))
                .with_for_update(key_share=True)
            )
            if (
                user is None
                or not user.is_active
                or not {r.code for r in user.roles} & _WRITE_ROLES
            ):
                raise CatalogPermissionDeniedError("当前主体不可冻结输入配置。")
            reference = self._reference(db, principal, request.reference_id)
            source_binding = self._source_binding(db, reference)
            detail = self._call(
                lambda: self.gateway.describe_data_version(
                    reference.version_id, workspace_key=reference.workspace_key
                )
            )
            if source_binding is None and set(detail.source_names) != {"synthetic_local_fixture"}:
                raise InputConfigurationConflictError("来源缺少可核对使用限制的宿主运行绑定。")
            if (
                detail.kind != "standard"
                or "trade_date" not in detail.business_time_fields
                or not {"symbol", "trade_date", "known_at"} <= {f.name for f in detail.fields}
                or detail.physical_rows > 62
                or detail.encoded_bytes > 8 * 1024 * 1024
                or detail.partition_count > 2
            ):
                raise CatalogValidationError("该固定版本不满足本轮有限日行情输入契约。")
            if request.required_history_mode == "complete" and detail.history_mode != "complete":
                raise CatalogValidationError("当前重述版本不能满足完整历史或时点输入要求。")
            if (
                not detail.business_time_start
                or not detail.business_time_end
                or request.start.isoformat() < detail.business_time_start[:10]
                or request.end.isoformat() > detail.business_time_end[:10]
            ):
                raise CatalogValidationError("输入日期超出固定版本已声明的业务时间范围。")
            preview = self._call(
                lambda: self.gateway.query_data_version(
                    QuantFixedDataQuery(
                        version_id=reference.version_id,
                        range_field="trade_date",
                        range_start=request.start,
                        range_end=request.end,
                        columns=("symbol", "trade_date", "known_at"),
                        revision_view=request.revision_view,
                        symbol_field="symbol",
                        symbols=tuple(sorted(request.symbols)),
                        as_of=request.as_of,
                        workspace_key=reference.workspace_key,
                    )
                )
            )
            if set(request.symbols) != {r["symbol"] for r in preview.rows}:
                raise CatalogValidationError("所选范围内没有全部证券的可见记录，请检查日期或时点。")
            definitions = self._call(self.gateway.describe_input_definitions)
            if (
                detail.source_identity != definitions.source_identity
                or preview.source_identity != detail.source_identity
            ):
                raise InputConfigurationConflictError("量化源码环境已变化，请重新读取来源和定义。")
            selected = []
            for kind, names in (
                ("universes", (request.universe,)),
                ("features", request.features),
                ("labels", request.labels),
            ):
                for name in sorted(names):
                    item = next(
                        (d for d in definitions.items if d.kind == kind and d.name == name), None
                    )
                    if item is None:
                        raise CatalogValidationError("所选定义不在本轮已核验目录中。")
                    selected.append(asdict(item))
            values = {
                "contract": "wealth-os.input-configuration/v1",
                "name": request.name,
                "reference_id": reference.id,
                "item_code": reference.item_code,
                "version_id": detail.version_id,
                "data_name": detail.data_name,
                "schema_hash": detail.schema_hash,
                "recipe_hash": detail.recipe_hash,
                "history_mode": detail.history_mode,
                "source_names": detail.source_names,
                "source_binding": source_binding,
                "fields": [asdict(f) for f in detail.fields],
                "selection": {
                    **asdict(request),
                    "symbols": sorted(request.symbols),
                    "features": sorted(request.features),
                    "labels": sorted(request.labels),
                    "start": request.start.isoformat(),
                    "end": request.end.isoformat(),
                    "as_of": request.as_of.astimezone(UTC).isoformat() if request.as_of else None,
                },
                "definitions": selected,
                "query_hash": preview.query_hash,
                "source_identity": detail.source_identity,
            }
            frozen = canonical(values)
            if len(frozen.encode()) > 32768:
                raise CatalogValidationError("冻结配置超过 32 KiB 预算。")
            digest = "sha256:" + content_hash(values)
            existing = db.scalar(
                select(InputConfiguration).where(
                    InputConfiguration.owner_subject == principal.subject,
                    InputConfiguration.configuration_hash == digest,
                )
            )
            if existing:
                return self._result(existing, reused=True)
            if (
                db.scalar(
                    select(func.count())
                    .select_from(InputConfiguration)
                    .where(InputConfiguration.owner_subject == principal.subject)
                )
                or 0
            ) >= 100:
                raise CatalogValidationError("已达到每个主体 100 个冻结配置的保留预算。")
            identifier = str(uuid5(NAMESPACE_URL, f"wealth-os:input:{principal.subject}:{digest}"))
            insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
            inserted = db.scalar(
                insert(InputConfiguration)
                .values(
                    id=identifier,
                    owner_subject=principal.subject,
                    name=request.name,
                    configuration_hash=digest,
                    snapshot_json=frozen,
                )
                .on_conflict_do_nothing(index_elements=["owner_subject", "configuration_hash"])
                .returning(InputConfiguration.id)
            )
            if inserted is None:
                existing = db.get(InputConfiguration, identifier)
                assert existing is not None
                return self._result(existing, reused=True)
            db.add(
                AuditLog(
                    user_id=user.id,
                    action="input_configuration.frozen",
                    entity_type="InputConfiguration",
                    entity_id=identifier,
                    message="已冻结输入配置；Dataset 构建和下游执行仍受公共桥接准入约束。",
                    details={"configuration_hash": digest, "reference_id": reference.id},
                )
            )
            row = db.get(InputConfiguration, identifier)
            assert row is not None
            return self._result(row, reused=False)

    def list(self, principal: CatalogPrincipal, after: str = "", limit: int = 20) -> dict[str, Any]:
        self._require(principal)
        if not 1 <= limit <= 20:
            raise CatalogValidationError("每页配置数量须在 1 至 20 之间。")
        with self.sessions() as db:
            rows = db.scalars(
                select(InputConfiguration)
                .where(
                    InputConfiguration.owner_subject == principal.subject,
                    InputConfiguration.id > after,
                )
                .order_by(InputConfiguration.id)
                .limit(limit + 1)
            ).all()
            return {
                "items": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "configuration_hash": r.configuration_hash,
                        "created_at": r.created_at,
                    }
                    for r in rows[:limit]
                ],
                "next_cursor": rows[limit - 1].id if len(rows) > limit else None,
            }

    def get(self, principal: CatalogPrincipal, identifier: str) -> dict[str, Any]:
        self._require(principal)
        with self.sessions() as db, db.begin():
            row = db.scalar(
                select(InputConfiguration).where(
                    InputConfiguration.id == identifier,
                    InputConfiguration.owner_subject == principal.subject,
                )
            )
            if row is None:
                raise CatalogNotFoundError("冻结配置不存在或不可见。")
            result = self._result(row, reused=False)
            values = result["snapshot"]
            reference = self._reference(db, principal, values["reference_id"])
            if (
                reference.version_id != values["version_id"]
                or self._source_binding(db, reference) != values["source_binding"]
            ):
                raise InputConfigurationConflictError(
                    "冻结来源授权或配置已变化，请保留旧配置并另行冻结。"
                )
            detail = self._call(
                lambda: self.gateway.describe_data_version(
                    values["version_id"], workspace_key=reference.workspace_key
                )
            )
            if detail.source_identity != values["source_identity"]:
                raise InputConfigurationConflictError("源码环境已漂移，旧配置不能用于当前执行。")
            if (
                detail.schema_hash != values["schema_hash"]
                or detail.recipe_hash != values["recipe_hash"]
            ):
                raise FixedDataCorruptionError("冻结版本规格或配方身份不一致。")
            selection = values["selection"]
            preview = self._call(
                lambda: self.gateway.query_data_version(
                    QuantFixedDataQuery(
                        version_id=values["version_id"],
                        range_field="trade_date",
                        range_start=date.fromisoformat(selection["start"]),
                        range_end=date.fromisoformat(selection["end"]),
                        columns=("symbol", "trade_date", "known_at"),
                        revision_view=selection["revision_view"],
                        symbol_field="symbol",
                        symbols=tuple(selection["symbols"]),
                        as_of=datetime.fromisoformat(selection["as_of"])
                        if selection["as_of"]
                        else None,
                        workspace_key=reference.workspace_key,
                    )
                )
            )
            if preview.query_hash != values["query_hash"]:
                raise FixedDataCorruptionError("固定输入回读的查询身份不一致。")
            return result

    def materialize(self, principal: CatalogPrincipal, identifier: str) -> None:
        self._require(principal, write=True)
        self.get(principal, identifier)
        raise InputConfigurationConflictError(
            "Dataset 固定输入公共桥接尚未准入（INPUT-G01、INPUT-G02），本次未登记计算任务。"
        )

    def inspect(
        self, principal: CatalogPrincipal, identifier: str, *, after: str = "", limit: int = 20
    ) -> dict[str, Any]:
        """只解释已冻结输入；影响索引仅覆盖本人对同一授权引用的配置绑定。"""
        self._require(principal)
        if isinstance(limit, bool) or not 1 <= limit <= 20:
            raise CatalogValidationError("每页影响配置数量须在 1 至 20 之间。")
        with self.sessions() as db:
            user = db.get(User, principal.subject.removeprefix("user:"))
            if not user or not user.is_active or not {r.code for r in user.roles} & _READ_ROLES:
                raise CatalogPermissionDeniedError("当前主体不可检查冻结输入。")
        frozen = self.get(principal, identifier)
        values = frozen["snapshot"]
        with self.sessions() as db:
            reference = self._reference(db, principal, values["reference_id"])
            workspace_key = reference.workspace_key
        report = self._call(
            lambda: self.gateway.inspect_data_version(
                values["version_id"], workspace_key=workspace_key
            )
        )
        if (
            report.version_id != values["version_id"]
            or report.source_identity != values["source_identity"]
        ):
            raise InputConfigurationConflictError("检查结果与冻结来源或源码环境不一致。")
        with self.sessions() as db, db.begin():
            user = db.get(User, principal.subject.removeprefix("user:"))
            if not user or not user.is_active or not {r.code for r in user.roles} & _READ_ROLES:
                raise CatalogPermissionDeniedError("当前主体不可检查冻结输入。")
            reference = self._reference(db, principal, values["reference_id"])
            if (
                reference.workspace_key != workspace_key
                or reference.version_id != report.version_id
                or self._source_binding(db, reference) != values["source_binding"]
            ):
                raise InputConfigurationConflictError("检查期间来源绑定已变化，请重新核对。")
            rows = db.scalars(
                select(InputConfiguration)
                .where(InputConfiguration.owner_subject == principal.subject)
                .order_by(InputConfiguration.id)
                .limit(101)
            ).all()
            if len(rows) > 100:
                raise CatalogValidationError("本人配置超过 100 个的检查预算。")
            affected = []
            for row in rows:
                if len(row.snapshot_json.encode()) > 32768:
                    raise FixedDataCorruptionError("宿主配置正文超过冻结预算。")
                bound = self._result(row, reused=False)["snapshot"]
                if (
                    bound["reference_id"] == reference.id
                    and bound["version_id"] == report.version_id
                ):
                    affected.append(
                        {
                            "id": row.id,
                            "name": row.name,
                            "configuration_hash": row.configuration_hash,
                        }
                    )
            following = [item for item in affected if item["id"] > after]
            run = (
                db.get(ProgramRunRecord, reference.preparation_run_id)
                if reference.preparation_run_id
                else None
            )
            producer = (
                {"run_id": run.id, "status": run.status}
                if run and run.owner_user_id == user.id
                else None
            )
            roles = principal.roles & {r.code for r in user.roles}
        return {
            "configuration_id": identifier,
            "configuration_hash": frozen["configuration_hash"],
            "execution_status": "blocked",
            "readiness": {
                "status": "not_evaluated",
                "ready": None,
                "coverage": None,
                "missing": None,
                "reason": (
                    "尚无消费精确版本的 Dataset，不能调用其公共 readiness；"
                    "物理行数和回读成功不代表研究质量合格。"
                ),
            },
            "blockers": frozen["blockers"],
            "source": asdict(report),
            "integrity_scope": "root_partitions_and_lineage_metadata",
            "history_notice": (
                "来源链包含当前重述版本，不能提升为完整历史或时点输入。"
                if report.history_mode == "current_restated"
                else "完整历史声明只对应此来源链，不代表真实市场完整性或下游用途已准入。"
            ),
            "dependencies": [
                {
                    "kind": d["kind"],
                    "definition": d["name"],
                    "asset": asset,
                    "status": "selected_source_only"
                    if asset == values["data_name"]
                    else "not_bound",
                }
                for d in values["definitions"]
                for asset in d["input_assets"]
            ],
            "impact": {
                "scope": "own_configurations_for_this_reference",
                "configurations": following[:limit],
                "total_configurations": len(affected),
                "next_cursor": following[limit - 1]["id"] if len(following) > limit else None,
                "producer_run": producer,
                "downstream_status": "not_admitted",
                "reason": "尚未准入固定 Dataset 下游执行；本页不提供跨账号或全局受影响运行结论。",
            },
            "recovery": {
                "can_prepare": bool(roles & {"admin", "operator"}),
                "can_freeze": bool(roles & _WRITE_ROLES),
                "preserves_old_references": True,
                "notice": (
                    "修复归档或公共契约后，准备新授权版本并冻结新配置；"
                    "旧配置和旧运行结果保持原身份，不就地改写。"
                ),
            },
        }

    @staticmethod
    def _result(row: InputConfiguration, *, reused: bool) -> dict[str, Any]:
        try:
            values = json.loads(row.snapshot_json)
            if (
                "sha256:" + content_hash(values) != row.configuration_hash
                or values["name"] != row.name
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError) as error:
            raise FixedDataCorruptionError("宿主冻结配置损坏，请恢复平台数据库。") from error
        return {
            "id": row.id,
            "name": row.name,
            "configuration_hash": row.configuration_hash,
            "created_at": row.created_at,
            "reused": reused,
            "snapshot": values,
            "dataset_id": None,
            "dataset_status": "blocked",
            "blockers": dataset_blockers(),
        }

    @staticmethod
    def _reference(
        db: Session, principal: CatalogPrincipal, identifier: str
    ) -> FixedDataAccessReference:
        row = db.scalar(
            select(FixedDataAccessReference)
            .where(FixedDataAccessReference.id == identifier)
            .with_for_update()
        )
        if row is None or not (row.shared or row.owner_subject == principal.subject):
            raise CatalogNotFoundError("固定数据引用不存在或不可见。")
        if row.item_code != "cn_a_daily_bars":
            raise CatalogValidationError("本轮配置只接受 A 股日行情产品的固定授权引用。")
        return row

    @staticmethod
    def _source_binding(db: Session, reference: FixedDataAccessReference) -> dict[str, Any] | None:
        if not reference.workspace_key:
            return None
        run = (
            db.get(ProgramRunRecord, reference.preparation_run_id)
            if reference.preparation_run_id
            else None
        )
        try:
            if (
                run is None
                or run.status != "SUCCEEDED"
                or not run.result_projection
                or run.result_projection["reference_id"] != reference.id
                or run.result_projection["workspace_key"] != reference.workspace_key
                or run.result_projection["version_id"] != reference.version_id
                or reference.owner_subject != "user:" + run.owner_user_id
                or run.result_projection["contract"] != "wealth-os.data-preparation/v1"
                or run.snapshot["runner"]["name"] != "data.prepare"
            ):
                raise ValueError
            values = json.loads(run.input_json)
            if (
                values["workspace_key"] != reference.workspace_key
                or freeze_preparation_input(
                    source_id=values["source_id"],
                    source_revision=values["source_revision"],
                    symbols=tuple(values["symbols"]),
                    start=date.fromisoformat(values["start"]),
                    end=date.fromisoformat(values["end"]),
                    shared=values["shared"],
                    execution_environment_id=values["execution_environment_id"],
                )
                != run.input_json
            ):
                raise ValueError
            source = preparation_source(db, values["source_id"])
            if source.lock_version != values["source_revision"]:
                raise ValueError
            return {
                "preparation_run_id": run.id,
                "source_id": source.id,
                "source_revision": source.lock_version,
            }
        except (ValueError, TypeError, KeyError) as error:
            raise InputConfigurationConflictError(
                "准备来源已变化、带有未支持限制，或缺少可信宿主运行绑定。"
            ) from error

    @staticmethod
    def _require(principal: CatalogPrincipal, *, write: bool = False) -> None:
        if not principal.roles & (_WRITE_ROLES if write else _READ_ROLES):
            raise CatalogPermissionDeniedError("当前角色不可执行输入配置操作。")

    @staticmethod
    def _call[T](operation: Callable[[], T]) -> T:
        try:
            return operation()
        except QuantGatewayInputError as error:
            raise CatalogValidationError(str(error)) from error
        except QuantGatewayArtifactError as error:
            raise FixedDataCorruptionError(str(error)) from error
        except QuantGatewayError as error:
            raise CatalogServiceUnavailableError(
                "输入公共契约暂不可用，请核对源码与受管数据。"
            ) from error
