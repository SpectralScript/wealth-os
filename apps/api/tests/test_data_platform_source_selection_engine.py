from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import cast

import pytest

from app.application.data import (
    SourceCandidateOutcome,
    SourceCandidateStatus,
    SourceCrossCheckBlockedError,
    SourceSelectionDecisionEngine,
    SourceSelectionOutcomeError,
    SourceSelectionUnavailableError,
)
from app.application.data.asset_definitions.cn_a_daily_bars import (
    DailyBarsSourceBinding,
    build_cn_a_daily_bars_source_selection_policy,
)
from app.domain.data import ContentHash, SourceSelectionRole, stable_hash

BINDING = DailyBarsSourceBinding(
    tushare_source_id="f8000000-0000-0000-0000-000000000001",
    tushare_stream_id="f8000000-0000-0000-0000-000000000002",
    akshare_source_id="f8000000-0000-0000-0000-000000000003",
    akshare_stream_id="f8000000-0000-0000-0000-000000000004",
)
POLICY = build_cn_a_daily_bars_source_selection_policy(BINDING)
OUTPUT_HASH = stable_hash({"rows": [{"instrument_id": "permanent-id"}]})
SCHEMA_HASH = stable_hash({"schema": "cn_a_daily_bars/v1"})


def _outcome(
    priority: int,
    status: SourceCandidateStatus,
    *,
    output_hash: ContentHash = OUTPUT_HASH,
) -> SourceCandidateOutcome:
    entry = POLICY.entries[priority - 1]
    if status is SourceCandidateStatus.SUCCEEDED:
        return SourceCandidateOutcome(
            policy_entry_priority=entry.priority,
            role=entry.role,
            materialization_definition_id=entry.materialization_definition_id,
            source_id=entry.source_id,
            source_stream_id=entry.source_stream_id,
            status=status,
            canonical_output_hash=output_hash,
            canonical_schema_hash=SCHEMA_HASH,
            row_count=1,
        )
    code = "primary_unavailable" if entry.role is SourceSelectionRole.PRIMARY else "not_run"
    return SourceCandidateOutcome(
        policy_entry_priority=entry.priority,
        role=entry.role,
        materialization_definition_id=entry.materialization_definition_id,
        source_id=entry.source_id,
        source_stream_id=entry.source_stream_id,
        status=status,
        failure_code=code,
        failure_evidence={"reason": "fixture-controlled"},
    )


def test_primary_and_matching_cross_check_produce_non_degraded_decision() -> None:
    decision = SourceSelectionDecisionEngine().evaluate(
        policy=POLICY,
        outcomes=(
            _outcome(1, SourceCandidateStatus.SUCCEEDED),
            _outcome(2, SourceCandidateStatus.SKIPPED),
            _outcome(3, SourceCandidateStatus.SUCCEEDED),
        ),
    )

    assert decision.selected.policy_entry_priority == 1
    assert decision.degraded is False
    assert decision.degradation_reasons == ()
    assert decision.fallback_details == {}
    assert len(decision.cross_checks) == 1
    assert decision.cross_checks[0].matched is True
    assert decision.decision_hash == stable_hash(decision.decision_payload())


def test_primary_failure_selects_fallback_and_freezes_degraded_evidence() -> None:
    decision = SourceSelectionDecisionEngine().evaluate(
        policy=POLICY,
        outcomes=(
            _outcome(1, SourceCandidateStatus.FAILED),
            _outcome(2, SourceCandidateStatus.SUCCEEDED),
            _outcome(3, SourceCandidateStatus.SUCCEEDED),
        ),
    )

    assert decision.selected.policy_entry_priority == 2
    assert decision.degraded is True
    assert decision.degradation_reasons == (
        "primary_unavailable_fallback_selected",
    )
    primary = cast(Mapping[str, object], decision.fallback_details["primary_candidate"])
    selected = cast(Mapping[str, object], decision.fallback_details["selected_candidate"])
    assert primary["status"] == "failed"
    assert selected["status"] == "succeeded"
    assert decision.cross_checks[0].matched is True


def test_cross_check_mismatch_is_quality_blocked_not_silently_degraded() -> None:
    with pytest.raises(SourceCrossCheckBlockedError) as captured:
        SourceSelectionDecisionEngine().evaluate(
            policy=POLICY,
            outcomes=(
                _outcome(1, SourceCandidateStatus.SUCCEEDED),
                _outcome(2, SourceCandidateStatus.SKIPPED),
                _outcome(
                    3,
                    SourceCandidateStatus.SUCCEEDED,
                    output_hash=stable_hash({"rows": ["different"]}),
                ),
            ),
        )

    assert captured.value.comparison.matched is False
    assert captured.value.comparison.differences == ("canonical_output_hash",)


def test_cross_check_unavailable_is_explicitly_degraded() -> None:
    decision = SourceSelectionDecisionEngine().evaluate(
        policy=POLICY,
        outcomes=(
            _outcome(1, SourceCandidateStatus.SUCCEEDED),
            _outcome(2, SourceCandidateStatus.SKIPPED),
            _outcome(3, SourceCandidateStatus.FAILED),
        ),
    )

    assert decision.degraded is True
    assert decision.degradation_reasons == ("cross_check_unavailable",)
    checks = cast(tuple[Mapping[str, object], ...], decision.fallback_details["cross_checks"])
    assert checks[0]["matched"] is None


def test_missing_or_policy_mismatched_outcome_is_rejected() -> None:
    engine = SourceSelectionDecisionEngine()
    with pytest.raises(SourceSelectionOutcomeError, match="完整对应"):
        engine.evaluate(
            policy=POLICY,
            outcomes=(
                _outcome(1, SourceCandidateStatus.SUCCEEDED),
                _outcome(2, SourceCandidateStatus.SKIPPED),
            ),
        )

    mismatched = replace(
        _outcome(1, SourceCandidateStatus.SUCCEEDED),
        source_id=BINDING.akshare_source_id,
    )
    with pytest.raises(SourceSelectionOutcomeError, match="冻结政策"):
        engine.evaluate(
            policy=POLICY,
            outcomes=(
                mismatched,
                _outcome(2, SourceCandidateStatus.SKIPPED),
                _outcome(3, SourceCandidateStatus.SUCCEEDED),
            ),
        )


def test_no_successful_primary_or_fallback_is_unavailable() -> None:
    with pytest.raises(SourceSelectionUnavailableError):
        SourceSelectionDecisionEngine().evaluate(
            policy=POLICY,
            outcomes=(
                _outcome(1, SourceCandidateStatus.FAILED),
                _outcome(2, SourceCandidateStatus.FAILED),
                _outcome(3, SourceCandidateStatus.SKIPPED),
            ),
        )


def test_fallback_cannot_hide_a_skipped_primary() -> None:
    with pytest.raises(SourceSelectionOutcomeError, match="failed 终态"):
        SourceSelectionDecisionEngine().evaluate(
            policy=POLICY,
            outcomes=(
                _outcome(1, SourceCandidateStatus.SKIPPED),
                _outcome(2, SourceCandidateStatus.SUCCEEDED),
                _outcome(3, SourceCandidateStatus.SUCCEEDED),
            ),
        )
