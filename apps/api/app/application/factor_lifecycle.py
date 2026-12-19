"""按持有人管理固定因子研究范围、审阅步骤及后续监控记录。"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.application.source_control_contracts import (
    CatalogNotFoundError,
    CatalogPermissionDeniedError,
    CatalogPrincipal,
    CatalogValidationError,
)
from app.domain.execution_identity import content_hash
from app.domain.factor_lifecycle import (
    Action,
    EvidenceKind,
    Stage,
    advance_stage,
    monitor_identity,
    required_evidence,
)
from app.models.factor_lifecycle import (
    FactorLifecycleEvent,
    FactorLifecycleRecord,
    FactorStudyEvidence,
)
from app.models.fixed_data import FixedDataAccessReference

_WRITERS = {"admin", "operator", "researcher"}
_READERS = _WRITERS | {"viewer", "trader"}
Monitor = Callable[[dict[str, float | None], dict[str, float | None]], dict[str, float | None]]


class FactorLifecycles:
    def __init__(self, sessions: Callable[[], Session], monitor: Monitor) -> None:
        self.sessions = sessions
        self.monitor = monitor

    def list_for_factor(self, principal: CatalogPrincipal, definition_id: str) -> dict[str, Any]:
        self._require(principal)
        with self.sessions() as db:
            records = db.scalars(
                select(FactorLifecycleRecord)
                .where(
                    FactorLifecycleRecord.owner_subject == principal.subject,
                    FactorLifecycleRecord.definition_id == definition_id,
                )
                .order_by(FactorLifecycleRecord.updated_at.desc(), FactorLifecycleRecord.id)
            ).all()
            studies = db.scalars(
                select(FactorStudyEvidence)
                .where(
                    FactorStudyEvidence.owner_subject == principal.subject,
                    FactorStudyEvidence.definition_id == definition_id,
                )
                .order_by(FactorStudyEvidence.created_at.desc(), FactorStudyEvidence.id)
            ).all()
            return {
                "records": [self._view(db, principal, row) for row in records],
                "studies": [
                    self._study(row) for row in studies if self._accessible(db, principal, row)
                ],
                "can_edit": bool(principal.roles & _WRITERS),
            }

    def create(self, principal: CatalogPrincipal, study_id: str, reason: str) -> dict[str, Any]:
        self._require(principal, write=True)
        with self.sessions() as db, db.begin():
            study = self._get_study(db, principal, study_id)
            scope_hash = content_hash(study.payload["scope"])
            key = str(
                uuid5(NAMESPACE_URL, f"wealth-os:factor-lifecycle:{principal.subject}:{scope_hash}")
            )
            record = db.get(FactorLifecycleRecord, key)
            if record is None:
                now = datetime.now(UTC)
                try:
                    with db.begin_nested():
                        record = FactorLifecycleRecord(
                            id=key,
                            owner_subject=principal.subject,
                            definition_id=study.definition_id,
                            scope_hash=scope_hash,
                            study_id=study.id,
                            stage="candidate",
                            revision=1,
                            updated_at=now,
                        )
                        db.add(record)
                        db.flush()
                        db.add(
                            FactorLifecycleEvent(
                                lifecycle_id=key,
                                revision=1,
                                actor_subject=principal.subject,
                                action="register",
                                previous_stage=None,
                                stage="candidate",
                                reason=reason,
                                context={},
                                created_at=now,
                            )
                        )
                except IntegrityError:
                    record = db.get(FactorLifecycleRecord, key)
                    if record is None:
                        raise
            return self._view(db, principal, record)

    def act(
        self,
        principal: CatalogPrincipal,
        lifecycle_id: str,
        action: Action,
        *,
        expected_revision: int,
        reason: str,
        evidence: dict[EvidenceKind, str],
        policy: dict[str, Any] | None,
        study_id: str | None,
    ) -> dict[str, Any]:
        self._require(principal, write=True)
        if (action != "advance" and (evidence or policy)) or (
            action not in {"observe", "advance"} and study_id
        ):
            raise CatalogValidationError("证据、监控计划或观察报告与当前操作不匹配。")
        with self.sessions() as db, db.begin():
            record = db.get(FactorLifecycleRecord, lifecycle_id)
            if record is None or record.owner_subject != principal.subject:
                raise CatalogNotFoundError("未找到当前账号的生命周期记录。")
            if record.revision != expected_revision:
                self._conflict()
            prior = cast(Stage, record.stage)
            events = self._events(db, record)
            target, context = self._decision(
                db,
                principal,
                record,
                prior,
                events,
                action,
                evidence,
                policy,
                study_id,
            )
            now = datetime.now(UTC)
            written = db.scalar(
                update(FactorLifecycleRecord)
                .where(
                    FactorLifecycleRecord.id == lifecycle_id,
                    FactorLifecycleRecord.revision == expected_revision,
                )
                .values(stage=target, revision=expected_revision + 1, updated_at=now)
                .returning(FactorLifecycleRecord.id)
            )
            if written is None:
                self._conflict()
            db.add(
                FactorLifecycleEvent(
                    lifecycle_id=lifecycle_id,
                    revision=expected_revision + 1,
                    actor_subject=principal.subject,
                    action=action,
                    previous_stage=prior,
                    stage=target,
                    reason=reason,
                    context=context,
                    created_at=now,
                )
            )
            db.flush()
            return self._view(db, principal, record)

    def _decision(
        self,
        db: Session,
        principal: CatalogPrincipal,
        record: FactorLifecycleRecord,
        prior: Stage,
        events: list[FactorLifecycleEvent],
        action: Action,
        evidence: dict[EvidenceKind, str],
        policy: dict[str, Any] | None,
        study_id: str | None,
    ) -> tuple[Stage, dict[str, Any]]:
        if prior == "deprecated":
            raise CatalogValidationError("已废弃的范围只能查看历史。")
        if action == "deprecate":
            return "deprecated", {}
        if action == "pause" and prior != "paused":
            return "paused", {}
        baseline = self._get_study(db, principal, record.study_id)
        if action == "resume" and prior == "paused":
            restored = next(
                event.previous_stage for event in reversed(events) if event.action == "pause"
            )
            return cast(Stage, restored), {}
        if action == "advance":
            validation = self._get_study(db, principal, study_id) if study_id else baseline
            if study_id and prior != "implemented":
                raise CatalogValidationError("只有初步验证阶段可关联其他留出评估。")
            original, submitted = baseline.payload["scope"], validation.payload["scope"]
            if monitor_identity(original) != monitor_identity(submitted) or any(
                original[key] != submitted[key] for key in ("start", "end", "standard_versions")
            ):
                raise CatalogValidationError("留出报告须使用同一声明区间、标准数据版本和研究口径。")
            try:
                target = advance_stage(
                    prior, validation.payload, evidence, has_policy=policy is not None
                )
            except ValueError as error:
                raise CatalogValidationError(str(error)) from error
            if policy and target != "monitoring":
                raise CatalogValidationError("监控计划只能在进入监控时登记。")
            context: dict[str, Any] = {"evidence": evidence}
            if policy:
                context["policy"] = policy
            if target == "validated":
                context.update(
                    validation_study_id=validation.id,
                    evaluation_id=validation.evaluation_id,
                    sample_start=submitted["sample_start"],
                    sample_end=submitted["sample_end"],
                    metrics=validation.payload["metrics"],
                )
            return target, context
        if action == "observe" and prior == "monitoring" and study_id:
            observation = self._get_study(db, principal, study_id)
            validation_id = next(
                (
                    event.context["validation_study_id"]
                    for event in reversed(events)
                    if "validation_study_id" in event.context
                ),
                baseline.id,
            )
            validation = self._get_study(db, principal, validation_id)
            return prior, self._observe(validation, observation, events)
        raise CatalogValidationError("当前阶段不允许此操作，或缺少监控报告。")

    def _observe(
        self,
        baseline: FactorStudyEvidence,
        observed: FactorStudyEvidence,
        events: list[FactorLifecycleEvent],
    ) -> dict[str, Any]:
        before, after = baseline.payload["scope"], observed.payload["scope"]
        if monitor_identity(before) != monitor_identity(after):
            raise CatalogValidationError(
                "监控报告的因子定义、对象、预测周期或市场环境与原范围不同。"
            )
        last = max(
            [
                before["sample_end"],
                *(event.context["sample_end"] for event in events if event.action == "observe"),
            ]
        )
        if after["sample_start"] < last or after["sample_end"] <= last:
            raise CatalogValidationError("监控报告必须使用上一观察期之后未重叠的样本。")
        policy = self._policy(events)
        assert policy is not None
        changes = self.monitor(baseline.payload["metrics"], observed.payload["metrics"])
        alerts = []
        for field, limit, code in (
            ("rank_ic_change", policy["max_rank_ic_drop"], "rank_ic_decay"),
            ("coverage_change", policy["max_coverage_drop"], "coverage_drop"),
        ):
            value = changes[field]
            if value is None:
                alerts.append(f"missing_{field}")
            elif value < -limit:
                alerts.append(code)
        shift = changes["median_shift_in_baseline_iqr"]
        if shift is None:
            alerts.append("unscaled_distribution")
        elif abs(shift) > policy["max_iqr_shift"]:
            alerts.append("distribution_shift")
        return {
            "study_id": observed.id,
            "evaluation_id": observed.evaluation_id,
            "sample_start": after["sample_start"],
            "sample_end": after["sample_end"],
            "standard_versions": after["standard_versions"],
            "versions_changed": before["standard_versions"] != after["standard_versions"],
            "metrics": observed.payload["metrics"],
            "changes": changes,
            "alerts": alerts,
        }

    def _view(
        self, db: Session, principal: CatalogPrincipal, row: FactorLifecycleRecord
    ) -> dict[str, Any]:
        study = db.get(FactorStudyEvidence, row.study_id)
        assert study is not None
        available = self._accessible(db, principal, study)
        events = self._events(db, row)
        stage = cast(Stage, row.stage)
        policy = self._policy(events)
        can_edit = bool(principal.roles & _WRITERS)
        actions: list[Action] = []
        if can_edit and stage != "deprecated":
            actions.append("deprecate")
            if stage != "paused":
                actions.append("pause")
            if available:
                if stage == "paused":
                    actions.append("resume")
                elif stage == "monitoring":
                    actions.append("observe")
                else:
                    actions.append("advance")
        last = next(
            (
                item.created_at
                for item in reversed(events)
                if item.stage == "monitoring" and item.action in {"advance", "observe", "resume"}
            ),
            None,
        )
        timeline = []
        for event in events:
            context = event.context if available else {}
            related_id = context.get("study_id") or context.get("validation_study_id")
            if related_id and related_id != row.study_id:
                related = db.get(FactorStudyEvidence, related_id)
                if related is None or not self._accessible(db, principal, related):
                    context = {}
            timeline.append(
                {
                    "revision": event.revision,
                    "action": event.action,
                    "stage": event.stage,
                    "previous_stage": event.previous_stage,
                    "reason": event.reason,
                    "actor_subject": event.actor_subject,
                    "created_at": event.created_at,
                    "context": context,
                }
            )
        return {
            "id": row.id,
            "stage": row.stage,
            "revision": row.revision,
            "definition_id": row.definition_id,
            "scope_hash": row.scope_hash,
            "study": self._study(study) if available else None,
            "actions": actions,
            "required_evidence": required_evidence(stage),
            "events": timeline,
            "policy": policy if available else None,
            "next_review_at": last + timedelta(days=policy["interval_days"])
            if available and stage == "monitoring" and policy and last
            else None,
        }

    @staticmethod
    def _events(db: Session, row: FactorLifecycleRecord) -> list[FactorLifecycleEvent]:
        return list(
            db.scalars(
                select(FactorLifecycleEvent)
                .where(FactorLifecycleEvent.lifecycle_id == row.id)
                .order_by(FactorLifecycleEvent.revision)
            )
        )

    @staticmethod
    def _policy(events: list[FactorLifecycleEvent]) -> dict[str, Any] | None:
        return next(
            (event.context["policy"] for event in events if "policy" in event.context), None
        )

    def _get_study(
        self, db: Session, principal: CatalogPrincipal, study_id: str
    ) -> FactorStudyEvidence:
        row = db.get(FactorStudyEvidence, study_id)
        if row is None or row.owner_subject != principal.subject:
            raise CatalogNotFoundError("未找到当前账号的因子研究证据。")
        if not self._accessible(db, principal, row):
            raise CatalogPermissionDeniedError("研究报告的标准数据授权已变化。")
        return row

    @staticmethod
    def _accessible(db: Session, principal: CatalogPrincipal, row: FactorStudyEvidence) -> bool:
        import json

        from app.application.input_configuration import (
            InputConfigurationConflictError,
            InputConfigurations,
        )

        allowed = set()
        refs = db.scalars(
            select(FixedDataAccessReference).where(
                FixedDataAccessReference.workspace_key == row.workspace_key,
                or_(
                    FixedDataAccessReference.shared.is_(True),
                    FixedDataAccessReference.owner_subject == principal.subject,
                ),
            )
        )
        for ref in refs:
            if not row.workspace_key:
                allowed.add(ref.version_id)
            elif ref.input_versions_json:
                try:
                    InputConfigurations._source_binding(db, ref)
                except InputConfigurationConflictError:
                    continue
                allowed.update(
                    item["version_id"] for item in json.loads(ref.input_versions_json).values()
                )
        return set(row.payload["scope"]["standard_versions"].values()) <= allowed

    @staticmethod
    def _study(row: FactorStudyEvidence) -> dict[str, Any]:
        return {
            "id": row.id,
            "evaluation_id": row.evaluation_id,
            "created_at": row.created_at,
            **row.payload,
        }

    @staticmethod
    def _require(principal: CatalogPrincipal, *, write: bool = False) -> None:
        if not principal.roles & (_WRITERS if write else _READERS):
            raise CatalogPermissionDeniedError("当前账号没有对应的因子生命周期权限。")

    @staticmethod
    def _conflict() -> None:
        from app.application.input_configuration import InputConfigurationConflictError

        raise InputConfigurationConflictError("生命周期已更新，请重新读取后再操作。")
