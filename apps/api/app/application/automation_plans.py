"""保存并预检策略运行计划。预检只生成可供调度消费的计算请求。"""

from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Literal
from uuid import UUID, uuid4

from sqlalchemy import Select, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.application.dataset_readiness import inspection_request, validate_report
from app.application.fixed_data import FixedDataBrowser, FixedDataCorruptionError
from app.application.program_runs import (
    ExecutionEnvironmentError,
    ExecutionForbiddenError,
    ExecutionNotFoundError,
)
from app.application.quant_gateway import QuantFixedDataQuery, QuantGatewayError
from app.application.source_control_contracts import CatalogAccessError
from app.application.strategy_applications import StrategyApplications
from app.application.strategy_versions import StrategyVersionConflict
from app.core.time import CHINA_TZ, ensure_china_timezone, now_china
from app.domain.automation_plans import (
    AutomationAvailability,
    AutomationCalculationRequest,
    AutomationPlanPage,
    AutomationPlanRead,
    AutomationPlanSpec,
    AutomationPreview,
    Outcome,
    first_review,
    review_window,
)
from app.domain.execution_identity import canonical, content_hash
from app.domain.strategy_applications import (
    StrategyApplicationConflict,
    StrategyInputError,
    StrategyPreflight,
)
from app.domain.strategy_runs import OPERATION
from app.domain.strategy_versions import StrategyPackageError
from app.models.automation_plan import AutomationOccurrence, AutomationPlan
from app.services.auth import write_audit

PAGE_SIZE = 20
CALENDAR_ITEM = "cn_a_trade_calendar"


class AutomationPlans:
    def __init__(
        self,
        applications: StrategyApplications,
        browser: FixedDataBrowser,
        profiles: Callable[[], list[dict[str, Any]]],
    ) -> None:
        self.applications = applications
        self.browser = browser
        self.profiles = profiles
        self.db = applications.db
        self.owner = applications.versions.owner
        self.principal = applications.principal

    def _require_editor(self) -> None:
        if not self.applications.versions.can_manage:
            raise ExecutionForbiddenError("当前账号无权配置运行计划。")

    def _owner_rows(self) -> Select[tuple[AutomationPlan]]:
        return select(AutomationPlan).where(AutomationPlan.owner_user_id == self.owner)

    def _row(self, identifier: UUID, *, lock: bool = False) -> AutomationPlan:
        statement = self._owner_rows().where(AutomationPlan.id == str(identifier))
        row = self.db.scalar(statement.with_for_update() if lock else statement)
        if row is None:
            raise ExecutionNotFoundError("未找到该运行计划。")
        return row

    @staticmethod
    def _read(row: AutomationPlan) -> AutomationPlanRead:
        try:
            spec = AutomationPlanSpec.model_validate_json(row.spec_json)
            if str(spec.application_id) != row.application_id:
                raise ValueError
            if "sha256:" + content_hash(spec.model_dump(mode="json")) != row.spec_hash:
                raise ValueError
        except ValueError as error:
            raise StrategyApplicationConflict("运行计划的固定规格无法验真。") from error
        return AutomationPlanRead(
            id=UUID(row.id),
            spec=spec,
            spec_hash=row.spec_hash,
            strategy_version_id=UUID(row.strategy_version_id),
            application_hash=row.application_hash,
            enabled=row.enabled,
            revision=row.revision,
            created_at=ensure_china_timezone(row.created_at),
        )

    def get(self, identifier: UUID) -> AutomationPlanRead:
        return self._read(self._row(identifier))

    def list(
        self, cursor: UUID | None, *, limit: int = PAGE_SIZE, enabled: bool | None = None
    ) -> AutomationPlanPage:
        statement = self._owner_rows().where(AutomationPlan.id > str(cursor or ""))
        if enabled is not None:
            statement = statement.where(AutomationPlan.enabled == enabled)
        rows = self.db.scalars(statement.order_by(AutomationPlan.id).limit(limit + 1)).all()
        page = [self._read(row) for row in rows[:limit]]
        return AutomationPlanPage(
            items=page, next_cursor=page[-1].id if len(rows) > limit else None
        )

    def _template(self, spec: AutomationPlanSpec) -> StrategyPreflight:
        saved = self.applications.get(str(spec.application_id))
        template = StrategyPreflight.model_validate(
            {k: saved[k] for k in ("plan", "snapshot", "snapshot_hash")}
        )
        if template.plan.portfolio is not None:
            raise StrategyInputError("运行计划只接受未绑定组合快照的研究申请。")
        return template

    def _require_profile(self, spec: AutomationPlanSpec, source_identity: str) -> None:
        entry = next(
            (item for item in self.profiles() if item["profile_id"] == spec.profile_id), None
        )
        if (
            entry is None
            or entry["operation"] != OPERATION
            or entry["execution_environment_id"] != source_identity
            or not entry["dispatch_enabled"]
        ):
            raise StrategyApplicationConflict("所选策略执行配置已失效，请重新选择。")
        isolation = entry["isolation"]
        if (
            isolation["wall_seconds"] > spec.budget.wall_seconds
            or isolation["memory_mb"] > spec.budget.memory_mb
        ):
            raise StrategyInputError("资源预算小于所选执行配置的时间或内存上限。")

    def _require_calendar(self, spec: AutomationPlanSpec) -> None:
        detail = self.browser.describe(self.principal, str(spec.calendar_reference_id))
        if (
            detail["reference"]["item_code"] != CALENDAR_ITEM
            or detail["version_id"] != spec.calendar_version_id
            or detail["data_name"] != "trading_calendar"
            or detail["kind"] != "standard"
        ):
            raise StrategyInputError("请绑定已授权的精确交易日历版本。")

    def _require_configuration(self, spec: AutomationPlanSpec, template: StrategyPreflight) -> None:
        receipt = self.applications.versions.execution_receipt(
            str(template.plan.strategy_version_id),
            revision=template.plan.strategy_revision,
            lock=True,
        )
        if receipt != template.snapshot.receipt:
            raise StrategyApplicationConflict("原申请与当前策略制品不同。")
        self._require_profile(spec, receipt.source_identity)
        self._require_calendar(spec)

    def create(self, spec: AutomationPlanSpec) -> AutomationPlanRead:
        self._require_editor()
        template = self._template(spec)
        self._require_configuration(spec, template)
        values = spec.model_dump(mode="json")
        digest = "sha256:" + content_hash(values)
        model = AutomationPlan
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        identifier = self.db.scalar(
            insert(model)
            .values(
                id=str(uuid4()),
                owner_user_id=self.owner,
                application_id=str(spec.application_id),
                strategy_version_id=str(template.plan.strategy_version_id),
                application_hash=template.snapshot_hash,
                spec_hash=digest,
                spec_json=canonical(values),
                enabled=False,
                revision=1,
                created_at=now_china(),
            )
            .on_conflict_do_nothing(index_elements=[model.owner_user_id, model.spec_hash])
            .returning(model.id)
        )
        row = self.db.scalars(self._owner_rows().where(model.spec_hash == digest)).one()
        if identifier:
            write_audit(
                self.db,
                "automation_plan.created",
                "AutomationPlan",
                "已登记运行计划。",
                self.owner,
                identifier,
                {"spec_hash": digest, "revision": 1},
            )
        result = self._read(row)
        self.db.commit()
        return result

    def set_availability(
        self, identifier: UUID, command: AutomationAvailability
    ) -> AutomationPlanRead:
        self._require_editor()
        row = self._row(identifier, lock=True)
        current = self._read(row)
        if command.revision != current.revision:
            raise StrategyApplicationConflict("运行计划修订已变化，请刷新后重试。")
        if command.enabled == current.enabled:
            return current
        if command.enabled:
            template = self._template(current.spec)
            if template.snapshot_hash != current.application_hash:
                raise StrategyApplicationConflict("原申请摘要已变化。")
            self._require_configuration(current.spec, template)
        at = now_china()
        next_revision = current.revision + 1
        changed = self.db.scalar(
            update(AutomationPlan)
            .where(AutomationPlan.id == row.id, AutomationPlan.revision == command.revision)
            .values(
                enabled=command.enabled,
                revision=next_revision,
                next_review_at=first_review(current.spec, at).astimezone(UTC)
                if command.enabled
                else None,
            )
            .returning(AutomationPlan.id)
        )
        if changed is None:
            raise StrategyApplicationConflict("运行计划修订已变化，请刷新后重试。")
        if not command.enabled:
            self.db.execute(
                update(AutomationOccurrence)
                .where(
                    AutomationOccurrence.plan_id == row.id, AutomationOccurrence.phase == "waiting"
                )
                .values(
                    phase="skipped",
                    outcome="disabled",
                    message="人工停用计划，结束此次等待。",
                    observed_at=at.astimezone(UTC),
                )
            )
        write_audit(
            self.db,
            "automation_plan.availability",
            "AutomationPlan",
            "已更新计划启停。",
            self.owner,
            row.id,
            {"enabled": command.enabled, "revision": next_revision},
        )
        self.db.refresh(row)
        result = self._read(row)
        self.db.commit()
        return result

    def preview(self, identifier: UUID, at: datetime) -> AutomationPreview:
        self._require_editor()
        plan = self._read(self._row(identifier))
        preview, _ = self.evaluate(plan, at.astimezone(CHINA_TZ).date(), at, mode="preview")
        return preview

    def evaluate(
        self,
        plan: AutomationPlanRead,
        day: date,
        at: datetime,
        *,
        mode: Literal["preview", "scheduled", "backfill"],
    ) -> tuple[AutomationPreview, StrategyPreflight | None]:
        self._require_editor()
        spec = plan.spec
        local = at.astimezone(CHINA_TZ)
        scheduled, cutoff = review_window(spec, day)
        query_hash: str | None = None

        def result(
            outcome: Outcome, message: str, checked: StrategyPreflight | None = None
        ) -> tuple[AutomationPreview, StrategyPreflight | None]:
            request = (
                AutomationCalculationRequest(
                    plan_id=plan.id,
                    revision=plan.revision,
                    profile_id=spec.profile_id,
                    strategy_plan=checked.plan,
                    snapshot_hash=checked.snapshot_hash,
                )
                if checked is not None
                else None
            )
            return AutomationPreview(
                at=local,
                scheduled_at=scheduled,
                deadline_at=cutoff,
                outcome=outcome,
                message=message,
                calendar_query_hash=query_hash,
                request=request,
            ), checked

        if not plan.enabled:
            return result("disabled", "运行计划已停用。")
        if spec.weekday is not None and day.isoweekday() != spec.weekday:
            return result("off_schedule", "该自然日不在每周计划内。")
        if local < scheduled:
            return result("before_window", "尚未到达计划时刻。")
        if mode == "preview" and local >= cutoff:
            return result("deadline_passed", "已达到截止时间。")
        try:
            self._require_calendar(spec)
            data = self.browser.preview(
                self.principal,
                str(spec.calendar_reference_id),
                QuantFixedDataQuery(
                    spec.calendar_version_id,
                    "calendar_date",
                    day,
                    day + timedelta(days=1),
                    ("is_open", "previous_trading_date", "known_at"),
                    symbol_field="calendar_id",
                    symbols=(spec.calendar_id,),
                ),
                limit=2,
            )
            query_hash = data["query_hash"]
            if data["total_rows"] != 1:
                return result("calendar_unavailable", "固定日历缺少唯一的当天记录。")
            calendar = data["rows"][0]
            known = datetime.fromisoformat(calendar["known_at"])
            if known.tzinfo is None or known > local or type(calendar["is_open"]) is not bool:
                return result("calendar_unavailable", "该时点缺少已可知的开闭市证据。")
            if mode == "scheduled" and known >= cutoff:
                return result("calendar_unavailable", "截止前缺少已可知的开闭市证据。")
            if not calendar["is_open"]:
                return result("market_closed", "固定日历标记当天休市。")
            previous = datetime.fromisoformat(calendar["previous_trading_date"]).date()
            if previous >= day:
                raise ValueError("上一交易日无效。")
        except (
            CatalogAccessError,
            FixedDataCorruptionError,
            QuantGatewayError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
        ):
            return result("calendar_unavailable", "无法核验该时点的固定交易日历。")

        if mode == "scheduled" and local >= cutoff:
            return result("deadline_passed", "已达到截止时间。")

        try:
            template = self._template(spec)
            if template.snapshot_hash != plan.application_hash:
                raise StrategyApplicationConflict("原申请摘要已变化。")
        except (ExecutionNotFoundError, StrategyApplicationConflict, StrategyInputError) as error:
            return result("input_not_ready", str(error))

        try:
            self._require_profile(spec, template.snapshot.receipt.source_identity)
        except (
            ExecutionEnvironmentError,
            StrategyApplicationConflict,
            StrategyInputError,
        ) as error:
            return result("environment_unavailable", str(error))

        try:
            execution = template.plan.model_copy(update={"logical_time": local.astimezone(UTC)})
            checked = (
                self.applications.preflight(execution)
                if mode == "preview"
                else self.applications.preflight(execution, lock=True)
            )
            for slot, dataset in checked.snapshot.datasets.items():
                if previous >= dataset.end:
                    return result(
                        "data_stale", f"Dataset 槽位 {slot} 已早于上一交易日，须另行固定输入。"
                    )
                if previous < dataset.start:
                    return result(
                        "input_not_ready", f"Dataset 槽位 {slot} 未覆盖上一交易日，须另行固定输入。"
                    )
                if mode == "backfill" and dataset.end > day + timedelta(days=1):
                    return result(
                        "input_not_ready", f"Dataset 槽位 {slot} 的日期范围超出原计划日。"
                    )
                frozen = self.applications.configurations.get(
                    self.principal, str(dataset.configuration_id), include_dataset=False
                )
                report = dict(
                    self.applications.gateway.require_dataset_ready(inspection_request(frozen))
                )
                validate_report(frozen, report)
        except (
            CatalogAccessError,
            ExecutionNotFoundError,
            FixedDataCorruptionError,
            QuantGatewayError,
            StrategyVersionConflict,
            StrategyPackageError,
            ValueError,
        ) as error:
            return result("input_not_ready", str(error))
        return result("ready", "固定输入已就绪，可以生成计算请求。", checked)
