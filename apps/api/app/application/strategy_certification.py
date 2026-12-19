"""锁定认证研究范围，以原生回执和同项目证据审核晋级。"""

from collections import Counter
from collections.abc import Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.application.fixed_data import visible_fixed_data_reference
from app.application.portfolio_risk_data import CalendarRow
from app.application.program_runs import ExecutionForbiddenError, ExecutionNotFoundError
from app.application.quant_gateway import QuantFixedDataQuery, QuantGateway
from app.application.research_projects import utc
from app.application.research_synthesis import ResearchSynthesis
from app.application.strategy_versions import StrategyVersionConflict, StrategyVersions
from app.core.canonical import stable_hash
from app.domain.execution_identity import content_hash
from app.domain.fixed_backtest import OPERATION, REAL_MARKET_POLICY, FixedBacktestInput
from app.domain.portfolio_risk import CALENDAR_ITEM
from app.domain.research_judgments import CHINA
from app.domain.research_validation import FrozenResearchValidation, ResearchBacktestTrace
from app.domain.strategy_applications import resolve_parameters
from app.domain.strategy_certification import (
    COMMON_DATA,
    CRITERIA,
    FAMILY_DATA,
    CertificationCalendarEvidence,
    CertificationDay,
    CertificationExport,
    CertificationFinding,
    CertificationLevel,
    CertificationPlan,
    CertificationReceipt,
    CertificationRegistration,
    CertificationSubmission,
    StrategyCertificationRead,
)
from app.domain.strategy_runs import StrategyRunInput
from app.domain.strategy_versions import StrategyReceipt
from app.models.program_run import ProgramRunRecord
from app.models.strategy_certification import StrategyCertification
from app.models.strategy_version import StrategyVersion
from app.services.auth import write_audit

LEVELS: tuple[CertificationLevel, ...] = ("L0", "L1", "L2", "L3", "L4", "L5", "L6")
SOURCE_TOLERANCE = Decimal("0.0000000001")


def _trade_key(
    entry: date, exit_: date, rate: Decimal | float, pnl: Decimal | float | None
) -> tuple[date, date, Decimal, Decimal]:
    return (
        entry,
        exit_,
        Decimal(str(rate)).quantize(Decimal("0.00000001")),
        Decimal(str(pnl)).quantize(Decimal("0.0001")),
    )


def certification_now() -> datetime:
    return datetime.now(UTC)


class StrategyCertifications:
    def __init__(self, versions: StrategyVersions, research: ResearchSynthesis):
        self.versions = versions
        self.research = research
        self.db = versions.db
        self.can_manage = versions.can_manage and research.projects.can_manage

    def _require_editor(self) -> None:
        if not self.can_manage:
            raise ExecutionForbiddenError("当前账号无权登记或提交策略认证。")

    def _row(self, version: StrategyVersion) -> StrategyCertification | None:
        return self.db.get(StrategyCertification, version.id)

    @staticmethod
    def _registration(row: StrategyCertification) -> CertificationRegistration:
        return CertificationRegistration.model_validate(row.registration)

    def _freeze_trials(
        self, version: StrategyVersion, plan: CertificationPlan
    ) -> tuple[dict[str, str], dict[str, str], dict[str, UUID]]:
        roles: Counter[str] = Counter(row.role for row in plan.trials)
        if (
            len({row.code for row in plan.trials}) != len(plan.trials)
            or any(
                roles[role] != 1
                for role in ("primary", "benchmark", "risk_benchmark", "cost_stress")
            )
            or roles["neighbor"] < 2
            or roles["ablation"] < 1
        ):
            raise StrategyVersionConflict(
                "确认方案须冻结主策略、双基准、至少两个参数邻居、消融和成本压力组。"
            )
        parameter_hashes, artifacts, version_ids, parameters = {}, {}, {}, {}
        bindings = {version.id: version}
        for trial in plan.trials:
            identity = str(trial.comparison_version_id or version.id)
            if identity != version.id and trial.role in {"primary", "neighbor", "cost_stress"}:
                raise StrategyVersionConflict("主策略、参数邻居与压力组须使用当前策略版本。")
            if identity not in bindings:
                bindings[identity] = self.versions.owned(identity)
            chosen = bindings[identity]
            receipt = StrategyReceipt.model_validate(chosen.receipt)
            try:
                resolved = resolve_parameters(
                    receipt.package.parameter_defaults, trial.parameter_overrides
                )
            except ValueError as error:
                raise StrategyVersionConflict(str(error)) from error
            parameters[trial.code] = resolved
            parameter_hashes[trial.code] = "sha256:" + content_hash(resolved)
            artifacts[trial.code] = chosen.artifact_id
            version_ids[trial.code] = UUID(identity)
        identities = [
            (artifacts[row.code], parameter_hashes[row.code])
            for row in plan.trials
            if row.role != "cost_stress"
        ]
        if len(set(identities)) != len(identities):
            raise StrategyVersionConflict(
                "双基准、相邻参数、消融及交互组须对应各自的固定参数或制品。"
            )
        primary = next(row.code for row in plan.trials if row.role == "primary")
        stress = next(row.code for row in plan.trials if row.role == "cost_stress")
        if parameter_hashes[primary] != parameter_hashes[stress]:
            raise StrategyVersionConflict("成本压力组须沿用主策略参数。")
        neighborhoods: dict[str, set[bool]] = {}
        base = parameters[primary]
        for trial in plan.trials:
            if trial.role != "neighbor":
                continue
            changed = [
                (key, value, parameters[trial.code][key])
                for key, value in base.items()
                if value != parameters[trial.code][key]
            ]
            if len(changed) != 1:
                raise StrategyVersionConflict("每个参数邻居须只改变一个数值参数。")
            key, baseline, neighbor = changed[0]
            if (
                not isinstance(baseline, int | float)
                or isinstance(baseline, bool)
                or not isinstance(neighbor, int | float)
                or isinstance(neighbor, bool)
            ):
                raise StrategyVersionConflict("参数邻居须使用适合上下对照的数值参数。")
            neighborhoods.setdefault(key, set()).add(neighbor > baseline)
        if any(len(directions) != 2 for directions in neighborhoods.values()):
            raise StrategyVersionConflict("每个参数邻域须同时冻结低于和高于主参数的对照。")
        return parameter_hashes, artifacts, version_ids

    def _prior_exposure(self, version: StrategyVersion, plan: CertificationPlan) -> bool:
        if plan.holdout.start > certification_now().astimezone(CHINA).date():
            return False
        run = ProgramRunRecord
        rows = self.db.scalars(
            select(run.input_json)
            .where(
                run.owner_user_id == self.versions.owner,
                run.snapshot["runner"]["name"].as_string() == OPERATION,
            )
            .limit(1001)
        ).all()
        if len(rows) > 1000:
            return True
        for body in rows:
            try:
                backtest = FixedBacktestInput.from_json(body)
            except ValueError:
                return True
            source = backtest.market
            if source is None or (
                source.source.end <= plan.holdout.start or source.source.start >= plan.holdout.end
            ):
                continue
            upstream = self.db.get(ProgramRunRecord, str(backtest.source_run_id))
            if upstream and upstream.owner_user_id == self.versions.owner:
                strategy = StrategyRunInput.from_json(upstream.input_json)
                if strategy.snapshot.artifact_id == version.artifact_id:
                    return True
        return False

    def register(
        self,
        version_id: UUID,
        plan: CertificationPlan,
        gateway: QuantGateway,
    ) -> CertificationRegistration:
        self._require_editor()
        version = self.versions.owned(str(version_id), lock=True)
        self.research.projects.require_project(plan.project_id, lock=True)
        plan = plan.model_copy(
            update={
                "required_data": tuple(
                    sorted(
                        set(plan.required_data) | COMMON_DATA | FAMILY_DATA[plan.sub_strategy[0]]
                    )
                ),
            }
        )
        registration_row = self._row(version)
        if registration_row is not None:
            existing = self._registration(registration_row)
            if existing.study == plan and existing.artifact_id == version.artifact_id:
                return existing
            raise StrategyVersionConflict("该策略版本已冻结认证方案。修改规则须登记新的策略版本。")
        now = certification_now()
        if (
            plan.validation_type == "prospective"
            and plan.holdout.start <= now.astimezone(CHINA).date()
        ):
            raise StrategyVersionConflict("正式前向认证须在最终保留窗口开始前冻结。")
        if plan.external_evidence_id:
            _, ref = self.research.projects.evidence_source(
                str(plan.project_id), plan.external_evidence_id
            )
            if ref.state != "available" or ref.kind == "quant" or utc(ref.known_at) > now:
                raise StrategyVersionConflict("外部实证须使用冻结前可用的公开研究材料。")
        hashes, artifacts, version_ids = self._freeze_trials(version, plan)
        windows = gateway.certification_windows(plan)
        value = CertificationRegistration(
            strategy_version_id=version_id,
            artifact_id=version.artifact_id,
            plan_hash=str(
                stable_hash(
                    {
                        "artifact": version.artifact_id,
                        "plan": plan.model_dump(mode="json"),
                        "parameters": hashes,
                        "artifacts": artifacts,
                        "versions": {key: str(item) for key, item in version_ids.items()},
                    }
                )
            ),
            registered_at=now,
            study=plan,
            parameter_hashes=hashes,
            artifact_ids=artifacts,
            version_ids=version_ids,
        )
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else pg_insert
        written = self.db.scalar(
            insert(StrategyCertification)
            .values(
                strategy_version_id=version.id,
                project_id=str(plan.project_id),
                registration=value.model_dump(mode="json"),
                requested_by=self.versions.owner,
                windows={key: [day.isoformat() for day in days] for key, days in windows.items()},
                prior_holdout_access=self._prior_exposure(version, plan),
            )
            .on_conflict_do_nothing(index_elements=["strategy_version_id"])
            .returning(StrategyCertification.strategy_version_id)
        )
        if written is None:
            raise StrategyVersionConflict("该版本已同时登记认证，请刷新查看已登记方案。")
        write_audit(
            self.db,
            "strategy_certification.registered",
            "StrategyVersion",
            "已冻结认证阈值、基准、比较族及验证时段。",
            self.versions.owner,
            version.id,
            {"plan_hash": value.plan_hash},
        )
        self.db.commit()
        return value

    def _confirm_calendar(
        self,
        plan: CertificationPlan,
        reference_id: UUID | None,
        gateway: QuantGateway,
        *,
        cutoff: datetime,
    ) -> CertificationCalendarEvidence:
        reference = (
            visible_fixed_data_reference(self.db, f"user:{self.versions.owner}", str(reference_id))
            if reference_id
            else None
        )
        if reference is None or reference.item_code != CALENDAR_ITEM or reference_id is None:
            raise StrategyVersionConflict("正式验证须引用有权限的历史交易日历版本。")
        detail = gateway.describe_data_version(
            reference.version_id, workspace_key=reference.workspace_key
        )
        if detail.data_name != "trading_calendar" or detail.history_mode != "complete":
            raise StrategyVersionConflict("认证日历须支持可知时点回读。")
        expected, stop = plan.calendar[0], plan.calendar[-1] + timedelta(days=1)
        open_days: list[date] = []
        hashes: list[str] = []
        while expected < stop:
            end = min(stop, expected + timedelta(days=365))
            result = gateway.query_data_version(
                QuantFixedDataQuery(
                    version_id=reference.version_id,
                    workspace_key=reference.workspace_key,
                    range_field="calendar_date",
                    range_start=expected,
                    range_end=end,
                    columns=(
                        "calendar_date",
                        "calendar_id",
                        "exchange",
                        "security_type",
                        "known_at",
                        "is_open",
                    ),
                    symbol_field="exchange",
                    symbols=(plan.calendar_exchange,),
                    revision_view="point_in_time",
                    as_of=cutoff,
                )
            )
            rows = {}
            try:
                for item in result.rows:
                    row = CalendarRow.model_validate(item)
                    if row.security_type != "stock":
                        continue
                    if (
                        row.exchange != plan.calendar_exchange
                        or row.known_at > cutoff
                        or not expected <= row.calendar_date < end
                        or row.calendar_date in rows
                    ):
                        raise ValueError
                    rows[row.calendar_date] = row
            except ValueError as exc:
                raise StrategyVersionConflict("固定日历出现重复、未来修订或交易所不一致。") from exc
            if (
                len(rows) != (end - expected).days
                or result.version_id != reference.version_id
                or result.source_identity != detail.source_identity
            ):
                raise StrategyVersionConflict("固定日历未连续覆盖研究窗口，或来源已变化。")
            open_days.extend(day for day, row in sorted(rows.items()) if row.is_open)
            hashes.append(result.query_hash)
            expected = end
        if tuple(open_days) != plan.calendar:
            raise StrategyVersionConflict(
                "预注册交易日与实际固定日历不一致，当前方案不得正式认证。"
            )
        return CertificationCalendarEvidence(
            reference_id=reference_id, version_id=reference.version_id, query_hashes=tuple(hashes)
        )

    def export(self, version_id: UUID) -> CertificationExport:
        version = self.versions.owned(str(version_id))
        row = self._row(version)
        if row is None or row.finding is None or row.packet is None:
            raise ExecutionNotFoundError("该策略版本暂无可导出的认证回执。")
        return CertificationExport(
            registration=self._registration(row),
            finding=CertificationFinding.model_validate(row.finding),
            submission=CertificationSubmission.model_validate(row.packet),
        )

    def submit(
        self,
        version_id: UUID,
        packet: CertificationSubmission,
        gateway: QuantGateway,
    ) -> CertificationFinding:
        self._require_editor()
        version = self.versions.owned(str(version_id), lock=True)
        row = self._row(version)
        if row is None:
            raise StrategyVersionConflict("先冻结认证方案，再提交研究结果。")
        registration = self._registration(row)
        if registration.artifact_id != version.artifact_id:
            raise StrategyVersionConflict("策略制品已变化，须使用绑定原制品的版本。")
        frozen = packet.model_dump(mode="json")
        digest = str(stable_hash({"plan": registration.plan_hash, "submission": frozen}))
        if row.finding is not None:
            if row.finding_hash == digest:
                return CertificationFinding.model_validate(row.finding)
            raise StrategyVersionConflict("该方案已有验证回执。最终保留窗口不得重复提交调参。")
        now = certification_now()
        if registration.study.validation_type == "prospective":
            if now.astimezone(CHINA).date() < registration.study.forward.end:
                raise StrategyVersionConflict("前向窗口尚未结束，届时提交完整试验账本。")
            if packet.origin != "managed":
                raise StrategyVersionConflict("正式方案只接收带原生归档引用的验证材料。")
        self.research.projects.require_project(registration.study.project_id, lock=True)
        calendar_evidence = None
        if packet.origin == "managed":
            calendar_evidence = self._confirm_calendar(
                registration.study, packet.calendar_reference_id, gateway, cutoff=now
            )
            reasons = self._managed_blockers(row, registration, packet)
            if reasons:
                raise StrategyVersionConflict(reasons[0])
        report, source = gateway.evaluate_certification(registration.study, packet)
        finding = CertificationFinding(
            origin=packet.origin,
            recorded_at=now,
            input_hash=digest,
            source_identity=source,
            report=report,
            calendar_evidence=calendar_evidence,
        )
        row.finding_hash = digest
        row.finding = finding.model_dump(mode="json")
        row.packet = frozen
        row.recorded_at = now
        write_audit(
            self.db,
            "strategy_certification.evaluated",
            "StrategyVersion",
            "已保存策略验证结果及八项研究审查。",
            self.versions.owner,
            version.id,
            {"plan_hash": registration.plan_hash, "input_hash": digest, "source_identity": source},
        )
        self.db.commit()
        return finding

    @staticmethod
    def _receipt_matches(
        receipt: CertificationReceipt,
        trace: ResearchBacktestTrace | None,
        inputs: tuple[CertificationDay, ...],
        expected: list[str],
        registered: CertificationRegistration,
    ) -> bool:
        if (
            trace is None
            or trace.market_policy != REAL_MARKET_POLICY
            or trace.strategy_run_created_at < registered.registered_at
            or str(trace.strategy_version_id) != str(registered.version_ids[receipt.trial])
            or trace.strategy_artifact_id != registered.artifact_ids[receipt.trial]
            or trace.parameters_hash != registered.parameter_hashes[receipt.trial]
            or list(sorted(day.isoformat() for day in trace.daily_certification)) != expected
        ):
            return False
        if receipt.segment in {"holdout", "forward"} and not (
            registered.registered_at
            <= trace.signal_generated_at
            <= trace.strategy_run_finished_at
            < trace.first_session_open_at
        ):
            return False
        selected = {item.day: item for item in inputs if item.day in trace.daily_certification}
        if set(selected) != set(trace.daily_certification):
            return False
        for day, item in selected.items():
            supplied = (
                item.net,
                item.turnover,
                item.cost_rate,
                item.cash_weight,
                item.requested,
                item.filled,
            )
            targets: tuple[Decimal | int, ...] = trace.daily_certification[day]
            if any(
                value is None or abs(Decimal(str(value)) - Decimal(target)) > SOURCE_TOLERANCE
                for value, target in zip(supplied, targets, strict=True)
            ):
                return False
        return True

    def _managed_blockers(
        self,
        row: StrategyCertification,
        registration: CertificationRegistration,
        packet: CertificationSubmission,
    ) -> tuple[str, ...]:
        expected = {
            (code, segment) for code in registration.parameter_hashes for segment in row.windows
        }
        actual = {(link.trial, link.segment) for link in packet.receipts}
        if expected != actual or len({link.evidence_id for link in packet.receipts}) != len(
            expected
        ):
            return ("每个冻结比较组和验证窗口须分别关联一份完整归档。",)
        if set(packet.support) != set(CRITERIA):
            return ("八项硬性审查均须绑定同研究项目的独立复核结论。",)
        if any(stamp.evidence_id is None for stamp in packet.stamps):
            return ("每项可知时点记录须关联原始研究证据。",)
        identifiers = tuple(
            {link.evidence_id for link in packet.receipts}
            | {stamp.evidence_id for stamp in packet.stamps if stamp.evidence_id}
        )
        try:
            evidence = self.research.projects.evidence_sources(
                row.project_id, identifiers, verify=True
            )
            for kind, conclusion_id in packet.support.items():
                conclusion = self.research.get_conclusion(
                    registration.study.project_id,
                    conclusion_id,
                    verify_results=True,
                )
                if (
                    conclusion.status != "approved"
                    or conclusion.review_blockers
                    or conclusion.created_at < registration.registered_at
                ):
                    return (f"{kind} 所关联的独立结论尚未通过冻结后的人工复核。",)
        except ExecutionNotFoundError:
            return ("未找到该研究项目的原始证据或结论。",)
        traces = set()
        matched_funding: dict[str, set[Decimal]] = {}
        realized: Counter[tuple[date, date, Decimal, Decimal]] = Counter()
        focal = next(trial.code for trial in registration.study.trials if trial.role == "primary")
        for link in packet.receipts:
            _, ref = evidence[link.evidence_id]
            if ref.state != "available" or not ref.run_id or ref.run_id in traces:
                return ("原生归档当前不可用，或同一运行被重复用于不同比较窗口。",)
            traces.add(ref.run_id)
            trace = ref.backtest
            expected_days = row.windows[link.segment]
            if trace and 0 < len(trace.daily_certification) < len(expected_days):
                return (
                    f"{link.trial}/{link.segment} 的归档只覆盖 "
                    f"{len(trace.daily_certification)}/{len(expected_days)} 个冻结交易会话。",
                )
            if not self._receipt_matches(
                link,
                ref.backtest,
                packet.trials.get(link.trial, ()),
                row.windows[link.segment],
                registration,
            ):
                return (f"{link.trial}/{link.segment} 与归档参数、收益、成交或信号时点不一致。",)
            if trace is not None:
                if trace.initial_cash is None:
                    return ("正式比较组缺少归档的初始资金。",)
                matched_funding.setdefault(link.segment, set()).add(Decimal(trace.initial_cash))
                if link.trial == focal:
                    realized.update(_trade_key(*lot) for lot in trace.closed_trades)
        if any(len(values) != 1 for values in matched_funding.values()):
            return ("同一比较窗口内的研究组和基准须使用相同的初始资金。",)
        if any(item.net_pnl is None for item in packet.trades) or realized != Counter(
            _trade_key(item.entry_day, item.exit_day, item.net, item.net_pnl)
            for item in packet.trades
        ):
            return ("主策略平仓日期、净收益率和损益金额须与原生批次逐笔一致。",)
        for stamp in packet.stamps:
            if stamp.evidence_id is not None:
                fact, ref = evidence[stamp.evidence_id]
                if (
                    ref.state != "available"
                    or utc(ref.known_at) > stamp.available_at
                    or fact.effective_on is not None
                    and fact.effective_on > stamp.decision_at.astimezone(CHINA).date()
                ):
                    return ("可知时点记录所引用的事实晚于声明的可用时间，或来源已失效。",)
        return ()

    def view(
        self,
        version: StrategyVersion,
        stages: Mapping[str, bool],
        *,
        project_id: UUID | None,
        sub_strategy: str | None,
        manual_decision: bool,
        manual_risk: UUID | None,
        candidate_evidence_ready: bool,
        validation_plans: Mapping[str, FrozenResearchValidation],
    ) -> StrategyCertificationRead:
        row = self._row(version)
        if row is None:
            return StrategyCertificationRead(
                can_manage=self.can_manage,
                level="L0",
                l6_ready=False,
                external_evidence_available=False,
                registration=None,
                finding=None,
                blockers=("待预注册认证方案。",),
            )
        registration = self._registration(row)
        finding = CertificationFinding.model_validate(row.finding) if row.finding else None
        plan = registration.study
        external_available = False
        if plan.external_evidence_id:
            try:
                _, ref = self.research.projects.evidence_source(
                    row.project_id, plan.external_evidence_id
                )
                external_available = ref.state == "available"
            except ExecutionNotFoundError:
                external_available = False
        index = int(external_available)
        bound = dict(stages)
        focal = next(item.code for item in plan.trials if item.role == "primary")
        for stage, expected in (
            ("out_of_sample", plan.holdout),
            ("forward_validation", plan.forward),
        ):
            check = validation_plans.get(stage)
            if check is None or (
                (check.start, check.end) != (expected.start, expected.end)
                or check.parameters_hash != registration.parameter_hashes[focal]
                or check.benchmark != plan.benchmark
            ):
                bound[stage] = False
        if index and registration.artifact_id == version.artifact_id:
            for stage in (
                "independent_replication",
                "execution_backtest",
                "out_of_sample",
                "forward_validation",
            ):
                if (
                    not bound.get(stage)
                    or project_id != plan.project_id
                    or sub_strategy != plan.sub_strategy
                ):
                    break
                index += 1
        blockers = []
        if index < 5:
            blockers.append("须依次核对外部证据、独立复现、成交约束、样本外和前向材料。")
        if not candidate_evidence_ready:
            blockers.append("四层优势须分别完成证据复核。")
        if plan.validation_type != "prospective" or row.prior_holdout_access:
            blockers.append("成熟候选须有事前冻结且隔离的最终保留及前向窗口。")
        if not finding or finding.origin != "managed":
            blockers.append("待登记可验真的正式验证报告。")
        elif not all(check.passed for check in finding.report.checks):
            blockers.append("八项硬性审查须全部通过。")
        elif finding.calendar_evidence is None or (
            (
                reference := visible_fixed_data_reference(
                    self.db,
                    f"user:{self.versions.owner}",
                    str(finding.calendar_evidence.reference_id),
                )
            )
            is None
            or reference.version_id != finding.calendar_evidence.version_id
        ):
            blockers.append("正式报告的固定交易日历已失效。")
        elif row.packet and not blockers:
            blockers.extend(
                self._managed_blockers(
                    row,
                    registration,
                    CertificationSubmission.model_validate(row.packet),
                )
            )
        if not manual_decision and manual_risk is None:
            blockers.append("需关联独立的人工风险复核结论。")
        elif manual_risk is None:
            blockers.append("当前人工候选记录缺少独立风险结论。")
        else:
            if row.packet and str(manual_risk) in row.packet.get("support", {}).values():
                blockers.append("人工风险审核须独立于八项研究结论。")
            try:
                risk = self.research.get_conclusion(
                    plan.project_id, manual_risk, verify_results=True
                )
                if (
                    risk.status != "approved"
                    or risk.review_blockers
                    or finding is None
                    or risk.review is None
                    or risk.review.reviewed_at < finding.recorded_at
                ):
                    blockers.append("人工风险结论须在正式验证后通过复核，且当前可用。")
            except ExecutionNotFoundError:
                blockers.append("未找到所属研究项目的人工风险结论。")
        if not blockers and not self.versions.is_available(version):
            blockers.append("当前策略制品已停用、不可读或来源身份已变化。")
        ready = not blockers
        return StrategyCertificationRead(
            can_manage=self.can_manage,
            level="L6" if ready and manual_decision else LEVELS[index],
            l6_ready=ready,
            external_evidence_available=external_available,
            registration=registration,
            finding=finding,
            blockers=tuple(blockers),
        )
