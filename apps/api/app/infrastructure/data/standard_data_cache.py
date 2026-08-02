"""标准数据数据库缓存模型与存储实现。"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import sqlalchemy as sa
from sqlalchemy import JSON, DateTime, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.application.data.standard_data_cache import (
    StandardDataCacheEntry,
    StandardDataCacheRecord,
)
from app.infrastructure.data.database import DataPlatformBase
from app.infrastructure.data.unit_of_work import DataPlatformSessionFactory


class StandardDataCacheEntryModel(DataPlatformBase):
    __tablename__ = "standard_data_cache_entries"
    __table_args__ = (
        UniqueConstraint(
            "item_code",
            "scope_kind",
            "scope_identity",
            "range_start",
            "range_end",
            "converter_ref",
        ),
        Index(
            "ix_standard_data_cache_lookup",
            "item_code",
            "scope_kind",
            "scope_identity",
            "fresh_until",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    item_code: Mapped[str] = mapped_column(String(128), nullable=False)
    scope_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    scope_identity: Mapped[str] = mapped_column(String(256), nullable=False)
    range_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    range_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fresh_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    connector_code: Mapped[str] = mapped_column(String(96), nullable=False)
    api_names: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    converter_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    rows: Mapped[list[dict[str, object]]] = mapped_column(JSON, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)


class SqlAlchemyStandardDataCacheStore:
    def __init__(self, session_factory: DataPlatformSessionFactory) -> None:
        self._sessions = session_factory

    def get_fresh(
        self,
        *,
        item_code: str,
        scope_kind: str,
        scope_identity: str,
        range_start: datetime,
        range_end: datetime,
        converter_ref: str,
        now: datetime,
    ) -> StandardDataCacheEntry | None:
        with self._sessions() as session:
            model = session.scalars(
                sa.select(StandardDataCacheEntryModel)
                .where(
                    StandardDataCacheEntryModel.item_code == item_code,
                    StandardDataCacheEntryModel.scope_kind == scope_kind,
                    StandardDataCacheEntryModel.scope_identity == scope_identity,
                    StandardDataCacheEntryModel.range_start <= range_start,
                    StandardDataCacheEntryModel.range_end >= range_end,
                    StandardDataCacheEntryModel.converter_ref == converter_ref,
                    StandardDataCacheEntryModel.fresh_until > now,
                )
                .order_by(StandardDataCacheEntryModel.fetched_at.desc())
                .limit(1)
            ).one_or_none()
            return None if model is None else _entry(model)

    def get(self, *, item_code: str, cache_id: str) -> StandardDataCacheEntry | None:
        with self._sessions() as session:
            model = session.scalar(
                sa.select(StandardDataCacheEntryModel).where(
                    StandardDataCacheEntryModel.id == cache_id,
                    StandardDataCacheEntryModel.item_code == item_code,
                )
            )
            return None if model is None else _entry(model)

    def list(
        self,
        *,
        item_code: str,
        now: datetime,
    ) -> tuple[StandardDataCacheRecord, ...]:
        with self._sessions() as session:
            models = session.scalars(
                sa.select(StandardDataCacheEntryModel)
                .where(StandardDataCacheEntryModel.item_code == item_code)
                .order_by(
                    StandardDataCacheEntryModel.fresh_until.desc(),
                    StandardDataCacheEntryModel.fetched_at.desc(),
                )
            ).all()
            return tuple(_record(model, now=now) for model in models)

    def delete(self, *, item_code: str, cache_id: str) -> bool:
        with self._sessions.begin() as session:
            model = session.scalar(
                sa.select(StandardDataCacheEntryModel).where(
                    StandardDataCacheEntryModel.id == cache_id,
                    StandardDataCacheEntryModel.item_code == item_code,
                )
            )
            if model is None:
                return False
            session.delete(model)
            return True

    def delete_expired(self, *, item_code: str, now: datetime) -> int:
        with self._sessions.begin() as session:
            models = session.scalars(
                sa.select(StandardDataCacheEntryModel).where(
                    StandardDataCacheEntryModel.item_code == item_code,
                    StandardDataCacheEntryModel.fresh_until <= now,
                )
            ).all()
            for model in models:
                session.delete(model)
            return len(models)

    def put(self, entry: StandardDataCacheEntry) -> None:
        with self._sessions.begin() as session:
            model = session.scalars(
                sa.select(StandardDataCacheEntryModel).where(
                    StandardDataCacheEntryModel.item_code == entry.item_code,
                    StandardDataCacheEntryModel.scope_kind == entry.scope_kind,
                    StandardDataCacheEntryModel.scope_identity == entry.scope_identity,
                    StandardDataCacheEntryModel.range_start == entry.range_start,
                    StandardDataCacheEntryModel.range_end == entry.range_end,
                    StandardDataCacheEntryModel.converter_ref == entry.converter_ref,
                )
            ).one_or_none()
            values = {
                "fetched_at": entry.fetched_at,
                "fresh_until": entry.fresh_until,
                "source_id": entry.source_id,
                "connector_code": entry.connector_code,
                "api_names": list(entry.api_names),
                "rows": list(entry.rows),
                "row_count": len(entry.rows),
            }
            if model is None:
                session.add(
                    StandardDataCacheEntryModel(
                        item_code=entry.item_code,
                        scope_kind=entry.scope_kind,
                        scope_identity=entry.scope_identity,
                        range_start=entry.range_start,
                        range_end=entry.range_end,
                        converter_ref=entry.converter_ref,
                        **values,
                    )
                )
            else:
                for name, value in values.items():
                    setattr(model, name, value)


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _entry(model: StandardDataCacheEntryModel) -> StandardDataCacheEntry:
    return StandardDataCacheEntry(
        item_code=model.item_code,
        scope_kind=model.scope_kind,
        scope_identity=model.scope_identity,
        range_start=_aware(model.range_start),
        range_end=_aware(model.range_end),
        fetched_at=_aware(model.fetched_at),
        fresh_until=_aware(model.fresh_until),
        source_id=model.source_id,
        connector_code=model.connector_code,
        api_names=tuple(model.api_names),
        converter_ref=model.converter_ref,
        rows=tuple(dict(row) for row in model.rows),
    )


def _record(
    model: StandardDataCacheEntryModel,
    *,
    now: datetime,
) -> StandardDataCacheRecord:
    fresh_until = _aware(model.fresh_until)
    return StandardDataCacheRecord(
        cache_id=model.id,
        item_code=model.item_code,
        scope_kind=model.scope_kind,
        scope_identity=model.scope_identity,
        range_start=_aware(model.range_start),
        range_end=_aware(model.range_end),
        fetched_at=_aware(model.fetched_at),
        fresh_until=fresh_until,
        source_id=model.source_id,
        connector_code=model.connector_code,
        api_names=tuple(model.api_names),
        converter_ref=model.converter_ref,
        row_count=model.row_count,
        is_fresh=fresh_until > now,
    )


__all__ = ("SqlAlchemyStandardDataCacheStore", "StandardDataCacheEntryModel")
