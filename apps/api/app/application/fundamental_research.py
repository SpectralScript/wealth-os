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
    Chain,
    FrozenFundamentalResearch,
    FundamentalPlan,
    FundamentalReview,
)
from app.domain.research_judgments import CHINA
from app.domain.research_projects import ResearchReferenceRead
from app.infrastructure.wealth_quant.fundamental_research import freeze_earnings_plan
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


def _ids(plan: FundamentalPlan) -> set[UUID]:
    if isinstance(plan, A1ResearchPlan):
        shared = (
            plan.market_evidence_id,
            plan.governance_evidence_id,
            plan.liquidity_evidence_id,
            plan.cohort.evidence_id if plan.cohort else None,
            plan.alternate_scale_evidence_id,
            plan.expected_quarter.evidence_id if plan.expected_quarter else None,
            plan.quality.evidence_id if plan.quality else None,
        )
        return {
            item.evidence_id
            for item in (*plan.disclosures, *plan.quarters, *(plan.annual_forecasts or ()))
        } | {
            identifier
            for identifier in (*shared, *(row.evidence_id for row in plan.sessions))
            if identifier is not None
        }
    return {
        identifier
        for row in plan.links.values()
        for identifier in (row.support_id, row.oppose_id)
        if identifier is not None
    } | {row.evidence_id for row in plan.confirmations}


@dataclass(frozen=True)
class EvidenceFact:
    row: ResearchEvidence
    source: ResearchReferenceRead

    @property
    def available(self) -> bool:
        return self.source.state == "available"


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
        facts = self._facts(project_id, _ids(plan))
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
                raise ValueError("A1 计算输入须关联来源可用的项目事实。")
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
                fact = facts[row.support_id].row
                if fact.direction != "support" or fact.category != "fact":
                    raise ValueError("产业传导链的支持材料须为支持方向的事实。")
            if row.oppose_id and facts[row.oppose_id].row.direction != "oppose":
                raise ValueError("反方材料须选择反对方向的研究证据。")
        for row in plan.confirmations:
            fact = facts[row.evidence_id]
            if (
                fact.row.direction != "support"
                or fact.row.category != "fact"
                or fact.source.kind != "quant"
            ):
                raise ValueError("量化确认须关联支持方向的固定量化事实。")
        return FrozenFundamentalResearch(plan=plan)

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
        facts = self._facts(project_id, _ids(plan), verify=verify)
        if isinstance(plan, A1ResearchPlan):
            result = frozen.earnings
            blockers = []
            if any(not fact.available for fact in facts.values()):
                blockers.append("有已冻结的来源当前不可用。")
            if result is None or result.disclosure_status != "selected":
                blockers.append("首次实质披露缺失或存在冲突。")
            if result is None or result.sue is None:
                blockers.append("单季度可比 EPS 或事前 SUE 历史不足。")
            if result is None or result.top_sue_quintile is None:
                blockers.append("尚缺同期可投股票池的 SUE 排名。")
            elif not result.top_sue_quintile:
                blockers.append("本事件的 SUE 未进入同期可投股票池前 20%。")
            if result is None or result.confirmation == "pending":
                blockers.append("尚缺公告后首个完整交易日的行业超额收益。")
            elif result.confirmation == "unconfirmed":
                blockers.append("公告后首个完整交易日的行业超额收益未转正。")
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
        if len(plan.dimensions) != 6:
            blockers.append("尚未覆盖需求、供给、价格、竞争、兑现与市场定价。")
        if plan.industry_phase is None:
            blockers.append("尚未记录产业生命周期阶段。")
        if len(plan.exit_rules) != 5:
            blockers.append("请同时补齐经营证据失效与中长期价格等退出规则。")
        if not plan.confirmations or not all(
            facts[item.evidence_id].available for item in plan.confirmations
        ):
            blockers.append("尚缺来源可用的右侧确认，维持研究候选。")
        return FundamentalReview.model_validate(
            {
                "mode": "A2",
                "method": A2_CONTROLS[plan.control],
                "method_code": plan.control,
                "state": "contested"
                if "contested" in links.values()
                else "collecting"
                if blockers
                else "research_review",
                "blockers": blockers,
                "links": links,
            }
        )
