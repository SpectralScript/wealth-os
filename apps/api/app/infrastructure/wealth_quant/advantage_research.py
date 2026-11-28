"""通过 WealthQuant 的公开 Python 入口装配因子卡片及固定研究。"""

from dataclasses import asdict

from app.domain.advantage_research import (
    AdvantagePlan,
    AdvantageReportRead,
    AdvantageStudyRunInput,
    AtlasFactorCardRead,
)


def factor_cards() -> list[AtlasFactorCardRead]:
    from wealth_quant.features.catalog.atlas_cards import atlas_factor_cards

    return [
        AtlasFactorCardRead.model_validate({**asdict(card), "evidence": dict(card.evidence)})
        for card in atlas_factor_cards()
    ]


def native_plan(command: AdvantagePlan):
    from wealth_quant.research.studies.opportunities.edge_engine.contracts import (
        FactorRange,
        ResearchPlan,
    )

    return ResearchPlan(
        **command.model_dump(
            exclude={"conditions", "universe", "execution", "costs", "parameters"}
        ),
        conditions=tuple(FactorRange(**item.model_dump()) for item in command.conditions),
    )


def analyze_advantage(plan: AdvantagePlan, packet: AdvantageStudyRunInput) -> AdvantageReportRead:
    from wealth_quant.research.studies.opportunities.edge_engine import analyze_research
    from wealth_quant.research.studies.opportunities.edge_engine.contracts import (
        EdgeSample,
        FactorSample,
        HealthSession,
        PortfolioSession,
        ResearchPacket,
    )

    result = analyze_research(
        native_plan(plan),
        ResearchPacket(
            packet.as_of,
            packet.calendar,
            tuple(FactorSample(**row.model_dump()) for row in packet.factors),
            tuple(EdgeSample(**row.model_dump()) for row in packet.events),
            tuple(HealthSession(**row.model_dump()) for row in packet.health),
            tuple(PortfolioSession(**row.model_dump()) for row in packet.portfolio),
        ),
    )
    return AdvantageReportRead.model_validate(asdict(result))
