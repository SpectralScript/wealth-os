"""冻结精确授权来源与公共定义；宿主配置不冒充量化 Dataset。"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta
from functools import partial
from typing import Any, Literal
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.data_preparation import preparation_source
from app.application.fixed_data import FixedDataCorruptionError
from app.application.program_runs import ExecutionEnvironmentError, ExecutionForbiddenError
from app.application.quant_gateway import (
    FactorPublicationKind,
    QuantFactorPage,
    QuantFactorValuesRequest,
    QuantFixedDataQuery,
    QuantFixedDataVersion,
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
from app.core.canonical import stable_hash
from app.domain.data_preparation import (
    freeze_preparation_input,
    prepared_row_limit,
)
from app.domain.dataset_readiness import freeze_policy
from app.domain.execution_identity import canonical, content_hash
from app.domain.factor_observation_scope import observation_limits
from app.domain.input_configuration import (
    InputConfigurationRequest,
    dataset_blockers,
    expected_dataset_features,
)
from app.domain.program_run import IdempotencyConflictError
from app.models import AuditLog, User
from app.models.factor_close_feed import FactorCloseFeed
from app.models.fixed_data import FixedDataAccessReference
from app.models.input_configuration import InputConfiguration, InputDatasetBinding
from app.models.program_run import ProgramRunRecord
from app.models.source_control import SourceControlConnection

_WRITE_ROLES = {"admin", "operator", "researcher"}
_READ_ROLES = _WRITE_ROLES | {"viewer", "trader"}
type _FactorPublicationSource = tuple[
    str, tuple[str, ...], tuple[date, date] | None, tuple[str, ...], date | None
]
type _FactorInputReadiness = dict[str, list[str]]


class InputConfigurationConflictError(ValueError):
    """冻结输入与当前环境、来源或技术桥接不相容。"""


class InputConfigurations:
    def __init__(
        self,
        sessions: Callable[[], Session],
        gateway: QuantGateway,
        materializer: Callable[[CatalogPrincipal, dict[str, Any], str], dict[str, Any]]
        | None = None,
        checker: Callable[[CatalogPrincipal, dict[str, Any], str], dict[str, Any]] | None = None,
    ):
        self.sessions, self.gateway = sessions, gateway
        self.materializer = materializer
        self.checker = checker

    def options(
        self, principal: CatalogPrincipal, reference_id: str | None = None
    ) -> dict[str, Any]:
        self._require(principal)
        definitions = self._call(self.gateway.describe_input_definitions)
        selected = asdict(definitions)
        if reference_id is not None:
            with self.sessions() as db, db.begin():
                ref = self._reference(db, principal, reference_id)
                self._source_binding(db, ref)
                run = (
                    db.get(ProgramRunRecord, ref.preparation_run_id)
                    if ref.preparation_run_id
                    else None
                )
                scope = json.loads(run.input_json) if run is not None else {}
                selected["observation_profile"] = scope.get("observation_profile")
                if identifier := scope.get("fixed_dataset_id"):
                    items = self._call(
                        lambda: self.gateway.describe_prepared_dataset(
                            identifier, workspace_key=ref.workspace_key
                        )
                    )
                    selected["items"] = [asdict(item) for item in items]
        return {
            **selected,
            "can_freeze": bool(principal.roles & _WRITE_ROLES),
            "dataset_status": "conditional",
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
            expanded = request.observation_profile is not None
            detail = self._call(
                lambda: self.gateway.describe_data_version(
                    reference.version_id,
                    workspace_key=reference.workspace_key,
                    **({"expanded": True} if expanded else {}),
                )
            )
            if source_binding is None and set(detail.source_names) != {"synthetic_local_fixture"}:
                raise InputConfigurationConflictError("来源缺少可核对使用限制的宿主运行绑定。")
            bundled = reference.input_versions_json is not None
            if request.factor_transforms and not bundled:
                raise CatalogValidationError("因子变换需要含固定交易日历的受管准备组。")
            limits = observation_limits(request.observation_profile)
            maximum_price_rows = limits.price_rows if bundled else 62
            maximum_partitions = limits.partitions if bundled else 2
            if request.observation_profile is not None and not bundled:
                raise CatalogValidationError("扩展观测范围要求完整固定准备组。")
            if (
                detail.kind != "standard"
                or "trade_date" not in detail.business_time_fields
                or not {"symbol", "trade_date", "known_at"} <= {f.name for f in detail.fields}
                or detail.physical_rows > maximum_price_rows
                or detail.encoded_bytes > 8 * 1024 * 1024
                or detail.partition_count > maximum_partitions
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
                        expanded=expanded,
                    )
                )
            )
            if set(request.symbols) != {r["symbol"] for r in preview.rows}:
                raise CatalogValidationError("所选范围内没有全部证券的可见记录，请检查日期或时点。")
            prepared_run = (
                db.get(ProgramRunRecord, reference.preparation_run_id) if bundled else None
            )
            scope = json.loads(prepared_run.input_json) if prepared_run is not None else {}
            fixed_dataset_id = scope.get("fixed_dataset_id")
            definitions = self._call(self.gateway.describe_input_definitions)
            options = (
                self._call(
                    lambda: self.gateway.describe_prepared_dataset(
                        fixed_dataset_id, workspace_key=reference.workspace_key
                    )
                )
                if fixed_dataset_id
                else definitions.items
            )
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
                    item = next((d for d in options if d.kind == kind and d.name == name), None)
                    if item is None:
                        raise CatalogValidationError("所选定义不在本轮已核验目录中。")
                    if kind == "features" and item.declaration_reason is not None:
                        raise CatalogValidationError(f"{name}：{item.declaration_reason}")
                    selected.append(asdict(item))
            values: dict[str, Any] = {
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
            if request.observation_profile is None:
                values["selection"].pop("observation_profile")
            if not request.factor_transforms:
                values["selection"].pop("factor_transforms")
            if bundled:
                bindings, missing = self._input_bindings(
                    db,
                    principal,
                    reference,
                    selected,
                    request.dependency_references,
                    expanded=expanded,
                    transforms=values["selection"].get("factor_transforms", ()),
                )
                assert prepared_run is not None
                if request.observation_profile != scope.get("observation_profile"):
                    raise CatalogValidationError("配置与授权准备组的观测范围不同。")
                if (
                    request.start.isoformat() < scope["start"]
                    or request.end.isoformat() > scope["end"]
                ):
                    raise CatalogValidationError(
                        "输出区间超出受管准备范围，预热原料仅用于计算窗口。"
                    )
                cutoff = reference.registered_at
                if cutoff.tzinfo is None:
                    cutoff = cutoff.replace(tzinfo=UTC)
                values.update(
                    contract="wealth-os.input-configuration/v3",
                    input_bindings=bindings,
                    missing_inputs=missing,
                    assembly_start=scope["start"],
                    assembly_end=scope["end"],
                    dataset_as_of=request.as_of.astimezone(UTC).isoformat()
                    if request.as_of
                    else cutoff.astimezone(UTC).isoformat(),
                    readiness_policy=freeze_policy(
                        request.readiness_profile,
                        dict(definitions.readiness_policies[request.readiness_profile]),
                    ),
                )
            if fixed_dataset_id:
                values["fixed_dataset_id"] = fixed_dataset_id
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
                return self._result(
                    existing, reused=True, binding=db.get(InputDatasetBinding, existing.id)
                )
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
                    message="已冻结来源、公共定义及精确输入选择。",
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

    def get(
        self,
        principal: CatalogPrincipal,
        identifier: str,
        *,
        include_dataset: bool = True,
        historical_values: bool = False,
    ) -> dict[str, Any]:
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
            binding = db.get(InputDatasetBinding, row.id)
            result = self._result(row, reused=False, binding=binding)
            values = result["snapshot"]
            selection = values["selection"]
            expanded = selection.get("observation_profile") is not None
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
                    values["version_id"],
                    workspace_key=reference.workspace_key,
                    **({"expanded": True} if expanded else {}),
                )
            )
            if detail.source_identity != values["source_identity"] and not (
                historical_values and binding is not None
            ):
                raise InputConfigurationConflictError("源码环境已漂移，旧配置不能用于当前执行。")
            if (
                detail.schema_hash != values["schema_hash"]
                or detail.recipe_hash != values["recipe_hash"]
            ):
                raise FixedDataCorruptionError("冻结版本规格或配方身份不一致。")
            if not (expanded and historical_values and binding is not None):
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
                            expanded=expanded,
                        )
                    )
                )
                if preview.query_hash != values["query_hash"]:
                    raise FixedDataCorruptionError("固定输入回读的查询身份不一致。")
            if values["contract"] in {
                "wealth-os.input-configuration/v2",
                "wealth-os.input-configuration/v3",
            }:
                bindings, missing = self._input_bindings(
                    db,
                    principal,
                    reference,
                    values["definitions"],
                    selection.get("dependency_references", {}),
                    expanded=expanded,
                    transforms=selection.get("factor_transforms", ()),
                )
                if bindings != values["input_bindings"] or missing != values["missing_inputs"]:
                    raise InputConfigurationConflictError(
                        "冻结的依赖授权或版本组已变化，请另冻新配置。"
                    )
                if binding is not None and include_dataset:
                    result["dataset"] = self._call(
                        lambda: self.gateway.read_dataset(
                            binding.dataset_id,
                            workspace_key=binding.workspace_key,
                            **({"expanded": True} if expanded else {}),
                        )
                    )
                elif binding is None:
                    from app.application.dataset_execution import latest_dataset_run

                    owner = principal.subject.removeprefix("user:")
                    active = latest_dataset_run(
                        db, owner, identifier, active_only=True
                    ) or latest_dataset_run(db, owner, identifier)
                    if active:
                        result["dataset_run_id"] = active.id
                        if active.status in {"QUEUED", "RUNNING"}:
                            result["dataset_status"] = "building"
            return result

    def materialize(
        self, principal: CatalogPrincipal, identifier: str, idempotency_key: str | None = None
    ) -> dict[str, Any]:
        self._require(principal, write=True)
        frozen = self.get(principal, identifier)
        if (
            frozen["snapshot"]["contract"]
            in {"wealth-os.input-configuration/v2", "wealth-os.input-configuration/v3"}
            and not frozen["blockers"]
            and self.materializer
        ):
            try:
                return self.materializer(
                    principal, frozen, idempotency_key or "dataset:" + frozen["configuration_hash"]
                )
            except ExecutionEnvironmentError as error:
                raise CatalogServiceUnavailableError(str(error)) from error
            except ExecutionForbiddenError as error:
                raise CatalogPermissionDeniedError(str(error)) from error
            except IdempotencyConflictError as error:
                raise InputConfigurationConflictError(str(error)) from error
            except ValueError as error:
                raise CatalogValidationError(str(error)) from error
        raise InputConfigurationConflictError(
            "当前配置仍缺精确依赖或执行环境；旧配置请另冻新输入，本次未登记计算任务。"
        )

    def _input_bindings(
        self,
        db: Session,
        principal: CatalogPrincipal,
        primary: FixedDataAccessReference,
        definitions: Sequence[dict[str, Any]],
        overrides: dict[str, str],
        *,
        expanded: bool = False,
        transforms: Sequence[dict[str, Any]] = (),
    ) -> tuple[Sequence[dict[str, Any]], Sequence[str]]:
        required = {"daily_prices", *(asset for d in definitions for asset in d["input_assets"])}
        needs_industry_history = any(
            item["method"] in {"IND_RANK", "IND_NEUTRAL"} for item in transforms
        )
        if transforms:
            required.add("trading_calendar")
        if needs_industry_history:
            required.add("industry_memberships")
        if set(overrides) - required or "daily_prices" in overrides:
            raise CatalogValidationError(
                "依赖引用只能覆盖所选定义的非行情资产，主行情由所选版本固定。"
            )
        bindings, missing = [], []
        for asset in sorted(required):
            reference = self._reference(db, principal, overrides.get(asset, primary.id))
            source_binding = self._source_binding(db, reference)
            group = json.loads(reference.input_versions_json or "{}")
            item = group.get(asset)
            if item is None:
                missing.append(asset)
                continue

            def describe_dependency(
                identifier: str = item["version_id"], key: str = reference.workspace_key
            ) -> QuantFixedDataVersion:
                return self.gateway.describe_data_version(
                    identifier, workspace_key=key, **({"expanded": True} if expanded else {})
                )

            detail = self._call(describe_dependency)
            if (
                needs_industry_history
                and asset == "industry_memberships"
                and detail.history_mode != "complete"
            ):
                raise CatalogValidationError("行业变换需要有完整披露历史的固定行业成分版本。")
            if (
                detail.data_name != asset
                or detail.kind != "standard"
                or detail.encoded_bytes > 8 * 1024 * 1024
                or detail.physical_rows > prepared_row_limit(asset)
            ):
                raise CatalogValidationError("精确依赖类型或大小超出输入准入范围。")
            bindings.append(
                {
                    "data_name": asset,
                    "reference_id": reference.id,
                    "workspace_key": reference.workspace_key,
                    "version_id": item["version_id"],
                    "plan_id": item["plan_id"],
                    "source_binding": source_binding,
                }
            )
        return bindings, missing

    def factor_scope(self, principal: CatalogPrincipal) -> str | None:
        self._require(principal)
        with self.sessions() as db, db.begin():
            sources = self._publication_sources(db, principal)
        return self._scope_key(principal, sources) if sources else None

    @staticmethod
    def _scope_key(
        principal: CatalogPrincipal,
        sources: Sequence[_FactorPublicationSource],
    ) -> str:
        return stable_hash((principal.subject, sorted(principal.roles), sources)).value

    def preview_factor(
        self,
        principal: CatalogPrincipal,
        name: str,
        *,
        expanded: bool = False,
        object_type: str | None = None,
        defer_market: bool = False,
        horizon: int | None = None,
        quick_market: bool = False,
        expected_scope: str | None = None,
        expected_identity: str | None = None,
    ) -> dict[str, Any]:
        """将当前授权样本的动态评估交给 Wealth Quant。"""
        self._require(principal)
        factor = self._call(lambda: self.gateway.describe_factor(name))
        if not factor or factor.factor.availability_reason:
            return {
                "state": "unsupported",
                "rows": [],
                "message": factor.factor.availability_reason if factor else "该因子暂无计算定义。",
            }
        fallback: dict[str, Any] | None = None
        best = (0, "", 0, -999)
        with self.sessions() as db, db.begin():
            sources = self._publication_sources(db, principal)
        if expected_scope and (
            self._scope_key(principal, sources) != expected_scope
            or factor.source_identity != expected_identity
        ):
            raise CatalogPermissionDeniedError("因子授权范围或运行版本已变化，请重新调度。")
        candidates = sorted(sources, key=lambda item: (item[4] is None, bool(item[0])))
        for key, versions, bounds, symbols, confirmed in candidates or [("", (), None, (), None)]:
            preview: dict[str, Any] = dict(
                self._call(
                    partial(
                        self.gateway.preview_factor,
                        factor.factor.name,
                        workspace_key=key,
                        allowed_versions=versions,
                        bounds=bounds,
                        authorized_symbols=symbols,
                        expanded=expanded,
                        closed_through=confirmed,
                        object_type=object_type,
                        horizon=horizon,
                        defer_market=bool(defer_market and confirmed and not symbols),
                        quick_market=bool(quick_market and confirmed and not symbols),
                    )
                )
            )
            evaluation = preview.get("evaluation") or {}
            scope = preview.get("scope") or {}
            paired = max(
                evaluation.get("paired_count") or 0,
                max(
                    (item["paired_count"] for item in evaluation.get("horizon_comparison", ())),
                    default=0,
                ),
            )
            if confirmed and not symbols and (paired or preview.get("state") == "pending"):
                return preview
            missing = min(
                (len(item["missing_inputs"]) for item in preview.get("sample_gaps", ())),
                default=0 if scope else 999,
            )
            rank = (
                2 if paired else 1 if preview.get("state") == "pending" else 0,
                str(scope.get("end") or ""),
                paired,
                -missing,
            )
            if fallback is None or rank > best:
                fallback = preview
                best = rank
        assert fallback is not None
        return fallback

    def industry_forecast(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import (
            INDUSTRY_RETURN_HORIZONS,
        )

        if horizon not in INDUSTRY_RETURN_HORIZONS:
            raise CatalogValidationError("预测周期须为 1、5、10、20 或 60 个交易日。")
        return self._published_forecast(principal, "G01", horizon, sample_date, version)

    def industry_ranking(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        round_trip_cost_bps: float,
        *,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import (
            RETURN_FORECAST_HORIZONS,
        )

        if horizon not in RETURN_FORECAST_HORIZONS:
            raise CatalogValidationError("排序周期须为 5、10、20 或 60 个交易日。")
        if not 0 <= round_trip_cost_bps <= 1000:
            raise CatalogValidationError("往返成本须在 0 至 1000 基点之间。")
        return self._published_forecast(
            principal,
            "G02",
            horizon,
            sample_date,
            version,
            variant=str(float(round_trip_cost_bps or 0)),
        )

    def stock_ranking(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        industry_history: Literal["observed", "restated"] | None = None,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import (
            STOCK_RANKING_HORIZONS,
        )

        if horizon not in STOCK_RANKING_HORIZONS:
            raise CatalogValidationError("选股周期须为 5、20 或 60 个交易日。")
        return self._published_forecast(
            principal,
            "S02" if industry_history else "S01",
            horizon,
            sample_date,
            version,
            variant=industry_history or "",
        )

    def stock_return_forecast(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        history: Literal["observed", "restated"] = "observed",
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import STOCK_RETURN_HORIZONS

        if horizon not in STOCK_RETURN_HORIZONS:
            raise CatalogValidationError("个股绝对收益预测周期须为 1、5、20 或 60 个交易日。")
        return self._published_forecast(
            principal,
            "S03",
            horizon,
            sample_date,
            version,
            variant=history,
        )

    def stock_risk_forecast(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        loss_threshold: float | None = None,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import stock_loss_threshold

        try:
            threshold = stock_loss_threshold(horizon, loss_threshold)
        except ValueError as error:
            raise CatalogValidationError(str(error)) from error
        return self._published_forecast(
            principal,
            "R01",
            horizon,
            sample_date,
            version,
            variant=str(threshold),
        )

    def market_forecast(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import (
            MARKET_RETURN_HORIZONS,
        )

        if horizon not in MARKET_RETURN_HORIZONS:
            raise CatalogValidationError("市场预测周期须为 5 或 20 个交易日。")
        return self._published_forecast(principal, "M01", horizon, sample_date, version)

    def market_direction(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        *,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import (
            MARKET_DIRECTION_HORIZONS,
        )

        if horizon not in MARKET_DIRECTION_HORIZONS:
            raise CatalogValidationError("市场方向预测周期须为 1、5、20 或 60 个交易日。")
        return self._published_forecast(
            principal,
            "M02",
            horizon,
            sample_date,
            version,
            variant=None,
        )

    def market_risk_forecast(
        self,
        principal: CatalogPrincipal,
        horizon: int,
        sample_date: date | None,
        loss_threshold: float | None,
        *,
        version: str | None = None,
    ) -> Mapping[str, object]:
        from app.infrastructure.wealth_quant.contracts.model_parameters import market_loss_threshold

        try:
            threshold = market_loss_threshold(horizon, loss_threshold)
        except ValueError as error:
            raise CatalogValidationError(str(error)) from error
        return self._published_forecast(
            principal,
            "M03",
            horizon,
            sample_date,
            version,
            variant=str(threshold),
        )

    @staticmethod
    def _authorized_close_feed(db: Session, principal: CatalogPrincipal) -> FactorCloseFeed | None:
        if not principal.subject.startswith("user:"):
            return None
        return db.scalar(
            select(FactorCloseFeed)
            .join(SourceControlConnection, FactorCloseFeed.source_id == SourceControlConnection.id)
            .where(
                FactorCloseFeed.owner_id == principal.subject.removeprefix("user:"),
                SourceControlConnection.enabled.is_(True),
                SourceControlConnection.lock_version == FactorCloseFeed.source_revision,
            )
        )

    def _model_source(
        self,
        principal: CatalogPrincipal,
    ) -> tuple[str, tuple[str, ...], str, date] | None:
        self._require(principal)
        with self.sessions() as db, db.begin():
            feed = self._authorized_close_feed(db, principal)
            if (
                feed
                and feed.market_wide
                and feed.workspace_key
                and feed.ready_through
                and feed.versions
            ):
                return (
                    feed.workspace_key,
                    tuple(feed.versions),
                    f"{feed.source_id}:{feed.source_revision}",
                    feed.ready_through,
                )
        return None

    def model_publications(self, principal: CatalogPrincipal) -> Sequence[dict[str, Any]]:
        source = self._model_source(principal)
        if source is None:
            return []
        key, allowed, authorization, confirmed = source
        return self._call(
            lambda: self.gateway.model_publications(
                workspace_key=key,
                allowed_versions=allowed,
                authorization=authorization,
                through=confirmed,
            )
        )

    def _published_forecast(
        self,
        principal: CatalogPrincipal,
        task: str,
        horizon: int,
        sample_date: date | None,
        version: str | None,
        *,
        variant: str | None = "",
    ) -> Mapping[str, object]:
        source = self._model_source(principal)
        if source is None:
            return {"state": "no_data", "message": "当前账号没有已授权的全市场模型报告。"}
        key, allowed, authorization, confirmed = source
        read = partial(
            self.gateway.model_publications,
            workspace_key=key,
            allowed_versions=allowed,
            authorization=authorization,
            task=task,
            horizon=horizon,
            variant=variant,
            through=min(sample_date or confirmed, confirmed),
        )
        versions = self._call(partial(read, limit=20))
        if not versions or (sample_date is not None and sample_date > confirmed):
            return {"state": "no_data", "message": "所选口径或日期暂无已发布研究结果。"}
        rows = (
            self._call(partial(read, variant="default", include_result=True, limit=1))
            if task == "M02" and version is None
            else ()
        )
        if rows and all(item["id"] != rows[0]["id"] for item in versions):
            versions = [
                {k: v for k, v in rows[0].items() if k != "result"},
                *versions[:19],
            ]
        if not rows:
            rows = self._call(
                partial(
                    read,
                    publication_id=version or versions[0]["id"],
                    include_result=True,
                    limit=1,
                )
            )
        if not rows:
            return {
                "state": "no_data",
                "message": "所选模型版本在当前范围内不可用。",
                "versions": versions,
            }
        row = rows[0]
        publication = {field: value for field, value in row.items() if field != "result"}
        return {**row["result"], "publication": publication, "versions": versions}

    def factor_input_readiness(self, principal: CatalogPrincipal) -> _FactorInputReadiness:
        self._require(principal)
        with self.sessions() as db, db.begin():
            sources = self._publication_sources(db, principal)
        return self._call(
            lambda: self.gateway.factor_input_readiness(
                tuple((key, versions) for key, versions, _, _, _ in sources)
            )
        )

    def factor_publications(
        self,
        principal: CatalogPrincipal,
        kind: FactorPublicationKind,
        *,
        subject: str | None = None,
        identifier: str | None = None,
    ) -> Sequence[dict[str, Any]]:
        """只读合并当前账号获授权的研究发布范围。"""
        self._require(principal)
        publications: dict[str, dict[str, Any]] = {}
        with self.sessions() as db, db.begin():
            for key, versions, bounds, symbols, _ in self._publication_sources(db, principal):
                for report in self._call(
                    partial(
                        self.gateway.factor_publications,
                        kind,
                        workspace_key=key,
                        allowed_versions=versions,
                        bounds=bounds,
                        authorized_symbols=symbols,
                        subject=subject,
                        identifier=identifier,
                    )
                ):
                    record: dict[str, Any] = dict(report)
                    publications.setdefault(record["id"], record)
        return sorted(
            publications.values(),
            key=lambda row: (row["created_at"], row["id"]),
            reverse=True,
        )[:20]

    def _publication_sources(
        self,
        db: Session,
        principal: CatalogPrincipal,
    ) -> Sequence[_FactorPublicationSource]:
        refs = db.scalars(
            select(FixedDataAccessReference)
            .where(
                or_(
                    FixedDataAccessReference.shared.is_(True),
                    FixedDataAccessReference.owner_subject == principal.subject,
                )
            )
            .order_by(
                FixedDataAccessReference.registered_at.desc(),
                FixedDataAccessReference.id,
            )
        ).all()
        sources: list[_FactorPublicationSource] = []
        for ref in refs:
            if not (ref.workspace_key and ref.input_versions_json and ref.preparation_run_id):
                continue
            try:
                self._source_binding(db, ref)
            except InputConfigurationConflictError:
                continue
            run = db.get(ProgramRunRecord, ref.preparation_run_id)
            assert run is not None
            coverage = json.loads(run.input_json)
            bounds = date.fromisoformat(coverage["start"]), date.fromisoformat(coverage["end"])
            versions = tuple(
                item["version_id"] for item in json.loads(ref.input_versions_json).values()
            )
            sources.append((ref.workspace_key, versions, bounds, tuple(coverage["symbols"]), None))
        common = tuple(dict.fromkeys(ref.version_id for ref in refs if not ref.workspace_key))
        if common:
            sources.append(("", common, None, (), None))
        feed = self._authorized_close_feed(db, principal)
        if (
            feed
            and feed.workspace_key
            and feed.sample_start
            and feed.ready_through
            and feed.versions
        ):
            from app.infrastructure.wealth_quant.contracts.model_parameters import (
                FACTOR_CLOSE_FUNDS,
            )

            sources.append(
                (
                    feed.workspace_key,
                    tuple(feed.versions),
                    (feed.sample_start, feed.ready_through + timedelta(days=1)),
                    () if feed.market_wide else tuple(feed.symbols) + FACTOR_CLOSE_FUNDS,
                    feed.ready_through,
                )
            )
        return sources

    def factor_values(
        self,
        principal: CatalogPrincipal,
        identifier: str,
        factor: str,
        *,
        page: QuantFactorPage | None = None,
    ) -> dict[str, Any]:
        from app.application.dataset_readiness import inspection_request

        frozen = self.get(principal, identifier, include_dataset=False, historical_values=True)
        snapshot = frozen["snapshot"]
        choice = snapshot["selection"]
        try:
            dataset = inspection_request(frozen)
        except ValueError as error:
            raise InputConfigurationConflictError(str(error)) from error
        definition = next(
            (
                item
                for item in snapshot["definitions"]
                if item["kind"] == "features" and item["name"] == factor
            ),
            None,
        )
        transform = next(
            (item for item in choice.get("factor_transforms", ()) if item["name"] == factor), None
        )
        if transform is None and (definition is None or factor not in choice["features"]):
            raise CatalogValidationError("固定 Dataset 未包含当前因子，请选择对应的冻结配置。")
        expanded = choice.get("observation_profile") is not None
        if page is not None and not expanded:
            raise CatalogValidationError("旧配置只能读取原固定范围，请另冻扩展配置后再筛选。")
        request = QuantFactorValuesRequest(
            dataset,
            factor,
            definition["definition_hash"] if definition is not None else None,
            (page or QuantFactorPage()) if expanded else None,
            canonical(transform) if transform is not None else None,
        )
        report: dict[str, Any] = dict(self._call(lambda: self.gateway.read_factor_values(request)))
        expected_versions = sorted(
            (item["data_name"], item["version_id"]) for item in snapshot["input_bindings"]
        )
        overlay = report.get("overlay")
        if overlay is not None and (
            factor != "sma_20d"
            or overlay["name"] != "adjusted_close_price"
            or not any(
                item["name"] == overlay["name"]
                and item["definition_hash"] == overlay["definition_hash"]
                for item in snapshot["definitions"]
                if item["kind"] == "features"
            )
        ):
            raise FixedDataCorruptionError("叠加价格与该固定配置的定义不同。")
        expected_features = {
            item["name"]: item["definition_hash"]
            for item in snapshot["definitions"]
            if item["kind"] == "features"
        }
        if any(
            expected_features.get(item["name"]) != item["definition_hash"]
            or len(item["values"]) != len(report["rows"])
            for item in report.get("companions", ())
        ):
            raise FixedDataCorruptionError("叠加因子的定义或样本键与冻结输入不同。")
        if (
            report["dataset_id"] != dataset.dataset_id
            or report["source_identity"] != snapshot["source_identity"]
            or canonical(report["policy"]) != dataset.policy_json
            or report["features"] != expected_dataset_features(choice)
            or any(report[k] != choice[k] for k in ("start", "end", "symbols", "labels"))
            or sorted((item["data_name"], item["version_id"]) for item in report["standard_inputs"])
            != expected_versions
            or report["factor"] != factor
            or (
                definition is not None
                and report["definition_hash"] != definition["definition_hash"]
            )
            or (
                choice["required_history_mode"] == "complete"
                and report["history_mode"] != "complete"
            )
            or (
                snapshot["history_mode"] == "current_restated"
                and report["history_mode"] != "current_restated"
            )
        ):
            raise FixedDataCorruptionError("因子观测的固定 Dataset、来源或覆盖策略与冻结输入不同。")
        return {
            **report,
            "configuration_id": identifier,
            "configuration_hash": frozen["configuration_hash"],
            "policy_hash": report["policy"]["policy_hash"],
        }

    def inspect(
        self,
        principal: CatalogPrincipal,
        identifier: str,
        *,
        after: str = "",
        limit: int = 20,
        run_after: str = "",
    ) -> dict[str, Any]:
        from app.application.input_inspection import InputInspections

        return InputInspections(self).inspect(
            principal, identifier, after=after, limit=limit, run_after=run_after
        )

    def check(
        self, principal: CatalogPrincipal, identifier: str, key: str | None = None
    ) -> dict[str, Any]:
        from app.application.dataset_readiness import inspection_request, validate_report
        from app.application.quant_gateway import QuantDatasetNotReadyError

        self._require(principal, write=True)
        frozen = self.get(principal, identifier)
        try:
            request = inspection_request(frozen)
        except ValueError as error:
            raise InputConfigurationConflictError(str(error)) from error

        def require_ready() -> dict[str, Any]:
            try:
                return dict(self.gateway.require_dataset_ready(request))
            except QuantDatasetNotReadyError as error:
                raise InputConfigurationConflictError(str(error)) from error

        report = self._call(require_ready)
        try:
            validate_report(frozen, report)
            if not self.checker:
                raise CatalogServiceUnavailableError("平台就绪验证 Worker 尚未装配。")
            return self.checker(principal, frozen, key or "check:" + frozen["configuration_hash"])
        except ExecutionEnvironmentError as error:
            raise CatalogServiceUnavailableError(str(error)) from error
        except ExecutionForbiddenError as error:
            raise CatalogPermissionDeniedError(str(error)) from error
        except IdempotencyConflictError as error:
            raise InputConfigurationConflictError(str(error)) from error
        except ValueError as error:
            raise CatalogValidationError(str(error)) from error

    @staticmethod
    def _result(
        row: InputConfiguration, *, reused: bool, binding: InputDatasetBinding | None = None
    ) -> dict[str, Any]:
        try:
            values = json.loads(row.snapshot_json)
            if (
                "sha256:" + content_hash(values) != row.configuration_hash
                or values["name"] != row.name
            ):
                raise ValueError
        except (ValueError, TypeError, KeyError) as error:
            raise FixedDataCorruptionError("宿主冻结配置损坏，请恢复平台数据库。") from error
        blockers = dataset_blockers()
        if values.get("contract") in {
            "wealth-os.input-configuration/v2",
            "wealth-os.input-configuration/v3",
        }:
            blockers = (
                [
                    {
                        "code": "INPUT-G02",
                        "owner": "WealthOS",
                        "message": "尚未绑定精确准备输入：" + ", ".join(values["missing_inputs"]),
                    }
                ]
                if values["missing_inputs"]
                else []
            )
        return {
            "id": row.id,
            "name": row.name,
            "configuration_hash": row.configuration_hash,
            "created_at": row.created_at,
            "reused": reused,
            "snapshot": values,
            "dataset_id": binding.dataset_id if binding else None,
            "dataset_workspace_key": binding.workspace_key if binding else None,
            "dataset_run_id": binding.run_id if binding else None,
            "dataset_status": "saved" if binding else "blocked" if blockers else "ready_to_build",
            "dataset": None,
            "blockers": blockers,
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
                or run.result_projection["contract"]
                not in {"wealth-os.data-preparation/v1", "wealth-os.data-preparation/v2"}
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
                    plan_ids=values.get("plan_ids"),
                    fixed_versions=values.get("fixed_versions"),
                    observation_profile=values.get("observation_profile"),
                    fixed_dataset_id=values.get("fixed_dataset_id"),
                )
                != run.input_json
            ):
                raise ValueError
            if "plan_ids" in values and json.loads(
                reference.input_versions_json or "{}"
            ) != run.result_projection.get("prepared_inputs"):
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
