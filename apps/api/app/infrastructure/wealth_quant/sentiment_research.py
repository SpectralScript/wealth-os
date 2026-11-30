"""装配短线情绪的历史分组和独立盘口回放。"""

from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from app.domain.sentiment_replay import SentimentReplayInput, SentimentReplayRead
from app.domain.sentiment_research import (
    FrozenSentimentStudy,
    SentimentAssessmentRead,
    SentimentDayInput,
    SentimentPlan,
    SentimentPolicyInput,
    SentimentSnapshotInput,
    ThemeEventInput,
    ThemeLinkInput,
)

if TYPE_CHECKING:
    from wealth_quant.strategy.sentiment_research.contracts import (
        SentimentDay,
        SentimentSnapshot,
        ThemeEvent,
        ThemeLink,
    )


def _days(rows: tuple[SentimentDayInput, ...]) -> tuple[SentimentDay, ...]:
    from wealth_quant.strategy.sentiment_research.contracts import SentimentBar, SentimentDay

    return tuple(
        SentimentDay(
            **row.model_dump(exclude={"bars"}),
            bars=tuple(SentimentBar(**bar.model_dump()) for bar in row.bars),
        )
        for row in rows
    )


def _events(rows: tuple[ThemeEventInput, ...]) -> tuple[ThemeEvent, ...]:
    from wealth_quant.strategy.sentiment_research.contracts import EventScore, ThemeEvent

    return tuple(
        ThemeEvent(
            **row.model_dump(exclude={"evidence_id", "score"}),
            evidence_id=str(row.evidence_id),
            score=EventScore(**row.score.model_dump()) if row.score else None,
        )
        for row in rows
    )


def _themes(rows: tuple[ThemeLinkInput, ...]) -> tuple[ThemeLink, ...]:
    from wealth_quant.strategy.sentiment_research.contracts import ThemeLink

    return tuple(
        ThemeLink(
            **row.model_dump(exclude={"evidence_id"}),
            evidence_id=str(row.evidence_id) if row.evidence_id else None,
        )
        for row in rows
    )


def _snapshot(snapshot: SentimentSnapshotInput) -> SentimentSnapshot:
    from wealth_quant.strategy.sentiment_research.contracts import (
        SentimentSegment,
        SentimentSnapshot,
    )

    return SentimentSnapshot(
        **snapshot.model_dump(exclude={"segment", "observations", "themes", "events"}),
        segment=SentimentSegment(**snapshot.segment.model_dump()),
        observations=_days(snapshot.observations),
        themes=_themes(snapshot.themes),
        events=_events(snapshot.events),
    )


def evaluate_sentiment(plan: SentimentPlan) -> FrozenSentimentStudy:
    from wealth_quant.strategy.sentiment_research import assess_sentiment
    from wealth_quant.strategy.sentiment_research.contracts import SentimentPolicy

    policy = SentimentPolicy(**plan.policy.model_dump(exclude_none=True))
    result = assess_sentiment(_snapshot(plan.snapshot), policy)
    return FrozenSentimentStudy(
        plan=plan.model_copy(
            update={"policy": SentimentPolicyInput.model_validate(asdict(policy))}
        ),
        result=SentimentAssessmentRead.model_validate(asdict(result)),
    )


def replay_sentiment(
    study: FrozenSentimentStudy, packet: SentimentReplayInput, fingerprint: str
) -> SentimentReplayRead:
    from wealth_quant.research.studies.execution.sentiment_order_replay import (
        DailyMark,
        MinuteQuote,
        QueueObservation,
    )
    from wealth_quant.research.studies.themes.sentiment_confirmation import IntradayConfirmation
    from wealth_quant.research.studies.themes.sentiment_events import (
        SentimentReplayInput as NativeSentimentReplay,
    )
    from wealth_quant.research.studies.themes.sentiment_events import run_sentiment_replay
    from wealth_quant.research.studies.trend.stock_event_execution import (
        ExecutionCost,
        ExecutionStock,
    )
    from wealth_quant.strategy.sentiment_research.contracts import SentimentPolicy

    result = run_sentiment_replay(
        _snapshot(study.plan.snapshot),
        SentimentPolicy(**study.plan.policy.model_dump(exclude_none=True)),
        study.result.engine_version,
        NativeSentimentReplay(
            as_of=packet.as_of,
            sessions=packet.sessions,
            observations=_days(packet.observations),
            events=_events(packet.events),
            quotes=tuple(MinuteQuote(**row.model_dump()) for row in packet.quotes),
            marks=tuple(DailyMark(**row.model_dump()) for row in packet.marks),
            queues=tuple(QueueObservation(**row.model_dump()) for row in packet.queues),
            instruments=tuple(ExecutionStock(**row.model_dump()) for row in packet.instruments),
            cost=ExecutionCost(**packet.cost.model_dump()),
            themes=_themes(packet.themes),
            confirmations=tuple(
                IntradayConfirmation(**row.model_dump()) for row in packet.confirmations
            ),
        ),
    )
    return SentimentReplayRead.model_validate(
        {
            **asdict(result),
            "input_fingerprint": fingerprint,
            "events": (*study.plan.snapshot.events, *packet.events),
        }
    )
