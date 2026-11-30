"""在私有研究项目内冻结 A1/A2 资料并复核当前证据。"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, select

from app.application.program_runs import ExecutionNotFoundError
from app.application.research_projects import ResearchProjects, utc
from app.domain.fundamental_research import (
    A1_EXPERIMENTS,
    A2_CONTROLS,
    A1ResearchPlan,
    A2AssessmentInput,
    Chain,
    FrozenFundamentalResearch,
    FundamentalPlan,
    FundamentalReview,
)
from app.domain.research_judgments import CHINA
from app.domain.research_projects import ResearchReferenceRead
from app.infrastructure.wealth_quant.fundamental_research import (
    freeze_earnings_plan,
    freeze_industrial_assessment,
)
from app.models.research_judgment import ResearchEvidence
from app.models.research_project import ResearchReference

CHAINS: dict[Chain, str] = {
    "driver": "产业驱动",
    "commercialization": "真实商业化",
    "supply_demand": "供需结构",
    "profit": "企业利润兑现",
    "expectations": "市场预期修正",
    "price_trend": "价格趋势",
}


def fundamental_evidence_ids(plan: FundamentalPlan) -> set[UUID]:
    if isinstance(plan, A1ResearchPlan):
        shared = (
            plan.market_evidence_id,
            plan.governance_evidence_id,
            plan.liquidity_evidence_id,
            plan.cohort.evidence_id if plan.cohort else None,
            plan.alternate_scale_evidence_id,
            plan.expected_quarter.evidence_id if plan.expected_quarter else None,
            plan.quality.evidence_id if plan.quality else None,
            plan.sustainability_evidence_id,
            plan.valuation_evidence_id,
            plan.market_regime_evidence_id,
            plan.revision_window.evidence_id if plan.revision_window else None,
        )
        return (
            {item.evidence_id for item in plan.disclosures}
            | {item.evidence_id for item in plan.quarters}
            | {item.evidence_id for item in (plan.annual_forecasts or ())}
            | {
                identifier
                for identifier in (*shared, *(row.evidence_id for row in plan.sessions))
                if identifier is not None
            }
        )
    ids = {
        identifier
        for row in plan.links.values()
        for identifier in (row.support_id, row.oppose_id)
        if identifier is not None
    } | {row.evidence_id for row in plan.confirmations}
    assessment = plan.assessment
    if assessment is not None:
        extra = (
            assessment.risk_evidence_id,
            assessment.veto_evidence_id,
            assessment.market_regime_evidence_id,
            assessment.valuation.evidence_id if assessment.valuation else None,
            *(row.evidence_id for row in assessment.industry.values()),
            *(row.evidence_id for row in assessment.company.values()),
            *(row.evidence_id for row in assessment.trend.values()),
        )
        ids.update(item for item in extra if item is not None)
    return ids


@dataclass(frozen=True)
class EvidenceFact:
    row: ResearchEvidence
    source: ResearchReferenceRead

    @property
    def available(self) -> bool:
        return self.source.state == "available"


def _supported(facts: dict[UUID, EvidenceFact], identifier: UUID | None) -> bool:
    fact = facts.get(identifier) if identifier else None
    return bool(
        fact and fact.available and fact.row.category == "fact" and fact.row.direction == "support"
    )


def _review_market(regime: str | None, supported: bool) -> str | None:
    if regime is None or not supported:
        return "尚缺可用的市场环境证据。"
    if regime in {"M5", "M6"}:
        return "当前市场环境暂停新增研究信号。"
    if regime in {"M3", "M4"}:
        return "当前市场环境维持观察，待独立性或修复证据。"
    return None


class FundamentalResearch:
    def __init__(self, projects: ResearchProjects):
        self.projects = projects

    def _facts(
        self, project_id: str, ids: set[UUID], *, verify: bool = False
    ) -> dict[UUID, EvidenceFact]:
        if not ids:
            return {}
        evidence, reference = ResearchEvidence, ResearchReference
        rows = self.projects.db.execute(
            select(evidence, reference)
            .join(
                reference,
                and_(
                    reference.project_id == evidence.project_id,
                    reference.id == evidence.reference_id,
                ),
            )
            .where(
                evidence.project_id == project_id,
                evidence.id.in_([str(identifier) for identifier in ids]),
            ),
        ).all()
        if len(rows) != len(ids):
            raise ExecutionNotFoundError("所选事实不属于该研究项目。")
        sources: dict[str, ResearchReferenceRead] = {}
        facts = {}
        for row, source in rows:
            if source.id not in sources:
                sources[source.id] = self.projects.read_reference(source, verify_result=verify)
            facts[UUID(row.id)] = EvidenceFact(row, sources[source.id])
        return facts

    def freeze(
        self, project_id: str, plan: FundamentalPlan, now: datetime
    ) -> FrozenFundamentalResearch:
        if plan.as_of > now:
            raise ValueError("基本面研究截止时间不能晚于当前时间。")
        facts = self._facts(project_id, fundamental_evidence_ids(plan))
        for fact in facts.values():
            if utc(fact.source.known_at) > plan.as_of or (
                fact.row.effective_on
                and fact.row.effective_on > plan.as_of.astimezone(CHINA).date()
            ):
                raise ValueError("所选材料在研究截止时间尚不可知。")
        if isinstance(plan, A1ResearchPlan):
            if (plan.alternate_scale is None) != (plan.alternate_scale_evidence_id is None):
                raise ValueError("替代标准化分母须同时关联口径事实。")
            if any(not fact.available or fact.row.category != "fact" for fact in facts.values()):
                raise ValueError("盈余超预期实验的计算输入须关联来源可用的项目事实。")
            if (
                plan.revision_window
                and facts[plan.revision_window.evidence_id].source.kind != "quant"
            ):
                raise ValueError("30 日预测修正须关联包含交易日历和样本的固定量化结果。")
            return freeze_earnings_plan(
                plan, {identifier: fact.source.known_at for identifier, fact in facts.items()}
            )

        supports = [item.support_id for item in plan.links.values() if item.support_id]
        if len(supports) != len(set(supports)):
            raise ValueError("请为产业传导链各环节关联独立的支持事实。")
        if len({row.metric for row in plan.confirmations}) != len(plan.confirmations):
            raise ValueError("每种量化确认指标只能关联一项证据。")
        for row in plan.links.values():
            if row.support_id:
                support = facts[row.support_id].row
                if support.direction != "support" or support.category != "fact":
                    raise ValueError("产业传导链的支持材料须为支持方向的事实。")
            if row.oppose_id and facts[row.oppose_id].row.direction != "oppose":
                raise ValueError("反方材料须选择反对方向的研究证据。")
        for confirmation in plan.confirmations:
            fact = facts[confirmation.evidence_id]
            if (
                fact.row.direction != "support"
                or fact.row.category != "fact"
                or fact.source.kind != "quant"
            ):
                raise ValueError("量化确认须关联支持方向的固定量化事实。")
        if plan.assessment is not None:
            self._validate_assessment(plan.assessment, facts)
            return FrozenFundamentalResearch(
                plan=plan, industrial=freeze_industrial_assessment(plan.assessment)
            )
        return FrozenFundamentalResearch(plan=plan)

    @staticmethod
    def _validate_assessment(
        assessment: A2AssessmentInput, facts: dict[UUID, EvidenceFact]
    ) -> None:
        for group in (assessment.industry, assessment.company):
            sources = [row.evidence_id for row in group.values() if row.level > 0]
            if len(sources) != len(set(sources)):
                raise ValueError("同一组评分的不同维度须关联不同的事实记录。")
            for rating in group.values():
                if rating.level > 0 and not _supported(facts, rating.evidence_id):
                    raise ValueError("初步或充分的评分须关联来源可用的支持事实。")
        for metric in assessment.trend.values():
            if (
                not _supported(facts, metric.evidence_id)
                or facts[metric.evidence_id].source.kind != "quant"
            ):
                raise ValueError("趋势读数须关联来源可用的固定量化事实。")
        if assessment.valuation and not _supported(facts, assessment.valuation.evidence_id):
            raise ValueError("情景估值须关联可用的盈利与定价依据。")
        if (
            assessment.veto_evidence_id
            and facts[assessment.veto_evidence_id].row.direction != "oppose"
        ):
            raise ValueError("重大反方证据须选择反对方向。")

    def review(
        self,
        project_id: str,
        frozen: FrozenFundamentalResearch | None,
        *,
        verify: bool = False,
    ) -> FundamentalReview | None:
        if not frozen:
            return None
        plan = frozen.plan
        # 在资格复核时重读原生数据，普通列表沿用来源权限投影。
        facts = self._facts(project_id, fundamental_evidence_ids(plan), verify=verify)
        if isinstance(plan, A1ResearchPlan):
            result = frozen.earnings
            blockers = []
            modern = plan.confirmation_rule == "post_earnings_v2"
            if any(not fact.available for fact in facts.values()):
                blockers.append("有已冻结的来源当前不可用。")
            if result is None or result.disclosure_status != "selected":
                blockers.append("首次实质披露缺失或存在冲突。")
            if modern:
                if result is None or not (result.surprise_signal or result.sue_signal):
                    blockers.append("尚缺达到初始研究阈值的可比 ES 或独立 SUE。")
                market_block = _review_market(
                    plan.market_regime, _supported(facts, plan.market_regime_evidence_id)
                )
                if market_block:
                    blockers.append(market_block)
                if not _supported(facts, plan.sustainability_evidence_id):
                    blockers.append("尚缺盈利改善持续性的经营依据。")
                if not _supported(facts, plan.valuation_evidence_id):
                    blockers.append("尚缺估值及预期透支的复核。")
                if plan.experiment == "A1-EXP01" and not (result and result.surprise_signal):
                    blockers.append("ES 对照缺少达标的同口径、公告前一致预期。")
                if plan.experiment == "A1-EXP02" and not (result and result.sue_signal):
                    blockers.append("SUE 对照缺少达标的历史盈余惊喜。")
                if plan.experiment == "A1-EXP03":
                    blockers.append("单独隔夜反应仅用于对照研究。")
                if plan.experiment == "A1-EXP05" and not (
                    result and result.forecast_revision_30 is not None
                ):
                    blockers.append("预期修正实验尚缺同财年的 30 交易日预测窗口。")
            else:
                if result is None or result.sue is None:
                    blockers.append("单季度可比 EPS 或事前 SUE 历史不足。")
                if result is None or result.top_sue_quintile is None:
                    blockers.append("尚缺同期可投股票池的 SUE 排名。")
                elif not result.top_sue_quintile:
                    blockers.append("本事件的 SUE 未进入同期可投股票池前 20%。")
            if result is None or result.confirmation == "pending":
                blockers.append(
                    "等待公告后右侧确认或补齐会话行情。"
                    if modern
                    else "尚缺公告后首个完整交易日的行业超额收益。"
                )
            elif result.confirmation == "unconfirmed":
                blockers.append(
                    "公告确认窗口内未出现合格的价格反应。"
                    if modern
                    else "公告后首个完整交易日的行业超额收益未转正。"
                )
            elif result.next_session_open_at is None:
                blockers.append("尚缺确认及资料可知后的下一交易会话。")
            governance = (
                facts.get(plan.governance_evidence_id) if plan.governance_evidence_id else None
            )
            contested = (
                governance is not None
                and governance.available
                and governance.row.direction == "oppose"
            )
            if modern:
                contested = contested or any(
                    facts[identifier].available and facts[identifier].row.direction == "oppose"
                    for identifier in (
                        plan.sustainability_evidence_id,
                        plan.valuation_evidence_id,
                        plan.quality.evidence_id if plan.quality else None,
                    )
                    if identifier is not None
                )
            if (
                governance is None
                or not governance.available
                or governance.row.direction != "support"
            ):
                blockers.append("治理与重大财务异常尚待核对。")
            liquidity = (
                facts.get(plan.liquidity_evidence_id) if plan.liquidity_evidence_id else None
            )
            if liquidity is None or not liquidity.available or liquidity.row.direction != "support":
                blockers.append("普通 A 股及流动性准入尚待核对。")
            if (
                plan.quality is None
                or plan.quality.sector_specific
                or frozen.quality is None
                or not any(value is not None for value in frozen.quality.model_dump().values())
            ):
                blockers.append("尚需提供可用的盈利质量口径。")
            return FundamentalReview(
                mode="A1",
                method=A1_EXPERIMENTS[plan.experiment],
                method_code=plan.experiment,
                blockers=blockers,
                state="contested" if contested else "collecting" if blockers else "paper_tracking",
            )

        links: dict[Chain, str] = {}
        blockers = []
        for stage, title in CHAINS.items():
            row = plan.links.get(stage)
            support = facts.get(row.support_id) if row and row.support_id else None
            oppose = facts.get(row.oppose_id) if row and row.oppose_id else None
            if oppose and oppose.available:
                links[stage] = "contested"
                blockers.append(f"{title}存在待处置的反方证据。")
            elif support and support.available and (oppose is None or oppose.available):
                links[stage] = "supported"
            else:
                links[stage] = "pending"
                blockers.append(f"{title}尚缺可用证据。")
        if plan.assessment is None and len(plan.dimensions) != 6:
            blockers.append("尚未覆盖需求、供给、价格、竞争、兑现与市场定价。")
        if plan.assessment is None and plan.industry_phase is None:
            blockers.append("尚未记录产业生命周期阶段。")
        if len(plan.exit_rules) != 5:
            blockers.append("请同时补齐经营证据失效与中长期价格等退出规则。")
        if plan.assessment is None and (
            not plan.confirmations
            or not all(facts[item.evidence_id].available for item in plan.confirmations)
        ):
            blockers.append("尚缺来源可用的右侧确认，维持研究候选。")
        veto = (
            self._review_industry(plan.assessment, frozen, facts, blockers)
            if plan.assessment
            else False
        )
        return FundamentalReview.model_validate(
            {
                "mode": "A2",
                "method": A2_CONTROLS[plan.control],
                "method_code": plan.control,
                "state": "contested"
                if veto or "contested" in links.values()
                else "exit_review"
                if plan.assessment and plan.assessment.stage == "S6"
                else "risk_warning"
                if plan.assessment and plan.assessment.stage == "S5"
                else "collecting"
                if blockers
                else "research_review",
                "blockers": blockers,
                "links": links,
            }
        )

    @staticmethod
    def _review_industry(
        assessment: A2AssessmentInput,
        frozen: FrozenFundamentalResearch,
        facts: dict[UUID, EvidenceFact],
        blockers: list[str],
    ) -> bool:
        findings = frozen.industrial
        if assessment.stage not in {"S3", "S4"} or assessment.driver is None:
            blockers.append("仅在重估或兑现阶段且产业驱动明确时进入人工复核。")
        for title, group in (("产业", assessment.industry), ("公司", assessment.company)):
            if len(group) != 6 or any(
                not row.level or not _supported(facts, row.evidence_id) for row in group.values()
            ):
                blockers.append(f"{title}六维证据仍有缺口或来源不可用。")
        valuation = findings.valuation if findings else None
        if (
            not assessment.valuation
            or not _supported(facts, assessment.valuation.evidence_id)
            or not valuation
        ):
            blockers.append("尚缺可追溯的三情景估值。")
        elif not valuation.base_passes or not valuation.asymmetry_passes:
            blockers.append("基准空间或悲观下行比尚未通过初始研究条件。")
        elif valuation.valuation_expansion_dominates:
            blockers.append("基准情景空间主要依赖估值扩张，须复核盈利支撑。")
        if (
            not findings
            or len(findings.trend_checks) != 6
            or not all(findings.trend_checks.values())
            or not all(_supported(facts, row.evidence_id) for row in assessment.trend.values())
        ):
            blockers.append("行业、周线或个股相对趋势未通过，或固定来源不可用。")
        market_block = _review_market(
            assessment.market_regime, _supported(facts, assessment.market_regime_evidence_id)
        )
        if market_block:
            blockers.append(market_block)
        if not _supported(facts, assessment.risk_evidence_id):
            blockers.append("尚缺风险预算和初始失效距离的复核。")
        if assessment.veto_evidence_id:
            blockers.append("存在重大反方证据，须先人工处置。")
            return True
        return False
