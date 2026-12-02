"""装配受管盘后数据，保存和读取按交易日生成的股票聚类。"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict
from datetime import date, datetime, timedelta
from functools import lru_cache
from operator import itemgetter
from zlib import compress, decompress

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from wealth_quant.data.market.equity_session import EquityMarketSession
from wealth_quant.features.stock_clustering import (
    EXTENDED_LOOKBACK,
    LOOKBACK,
    StockClassification,
    StockClusters,
    cluster_stocks,
    stock_cluster_links,
    stock_theme_aliases,
)
from wealth_quant.features.stock_clustering import (
    VERSION as QUANT_VERSION,
)
from wealth_quant.providers.tushare import TushareProviderError

from app.core.time import now_china
from app.db.session import SessionLocal
from app.domain.financial_objects import is_sh_sz_a_stock
from app.infrastructure.managed_tushare import ManagedTushareSource, enabled_tushare_source
from app.infrastructure.wealth_quant.market_cache import refresh_lock
from app.infrastructure.wealth_quant.market_industry_directory import read_industry_directory
from app.infrastructure.wealth_quant.market_monitor import (
    _SERIES_CACHE,
    read_cached_equity_sessions,
    read_equity_session,
    read_market_calendar,
    read_market_listings,
)
from app.infrastructure.wealth_quant.market_stock_themes import read_stock_theme_directory
from app.models.stock_clustering import StockClusterSnapshot
from app.schemas.market_industry_directory import MarketIndustryDirectoryRead
from app.schemas.market_stock_themes import MarketStockThemeDirectoryRead, StockThemeRead
from app.schemas.stock_clustering import (
    ClusterMemberSort,
    ClusterSort,
    ClusterSortDirection,
    ClusterStrength,
    StockClusterCoverage,
    StockClusterDetail,
    StockClusterLinkMember,
    StockClusterLinkRead,
    StockClusterList,
    StockClusterMapPoint,
    StockClusterMatch,
    StockClusterMemberRead,
    StockClusterRelationships,
    StockClusterSummary,
    StockClusterTag,
)

_HISTORY_DAYS = 90
_MAX_THEME_AGE = timedelta(days=45)
_MAX_THEME_DIRECTORY_AGE = timedelta(days=7)
VERSION = 6

type _SortKey = str | int | float | tuple[str, str]
_STRENGTH_ORDER: dict[ClusterStrength, int] = {
    "weak": 0,
    "cooling": 1,
    "mixed": 2,
    "rebound": 3,
    "strong": 4,
}
_CLUSTER_SORT_KEYS: dict[ClusterSort, Callable[[StockClusterSummary], _SortKey | None]] = {
    "name": lambda row: row.name.casefold(),
    "member_count": lambda row: row.member_count,
    "correlation": lambda row: row.correlation,
    "excess1": lambda row: row.excess1,
    "excess5": lambda row: row.excess5,
    "excess20": lambda row: row.excess20,
    "strength": lambda row: _STRENGTH_ORDER[row.strength],
    "member_change": lambda row: row.added_count + row.removed_count if row.previous_id else None,
}
_MEMBER_SORT_KEYS: dict[ClusterMemberSort, Callable[[StockClusterMemberRead], _SortKey | None]] = {
    "name": lambda row: row.name.casefold(),
    "excess1": lambda row: row.excess1,
    "industry": lambda row: (
        (row.level_one or "", row.level_two or "") if row.level_one or row.level_two else None
    ),
    "theme_count": lambda row: len(row.themes),
    "similarity": lambda row: row.similarity,
    "price_similarity": lambda row: row.price_similarity,
    "theme_similarity": lambda row: row.theme_similarity,
    "industry_similarity": lambda row: row.industry_similarity,
}


def _sort_rows[T](
    rows: list[T],
    key: Callable[[T], _SortKey | None],
    direction: ClusterSortDirection,
) -> list[T]:
    present: list[tuple[T, _SortKey]] = []
    missing: list[T] = []
    for row in rows:
        value = key(row)
        if value is None:
            missing.append(row)
        else:
            present.append((row, value))
    present.sort(key=itemgetter(1), reverse=direction == "desc")
    return [row for row, _ in present] + missing


class _Classifications(BaseModel):
    industry: MarketIndustryDirectoryRead
    themes: MarketStockThemeDirectoryRead
    valid_themes: dict[str, StockThemeRead]
    theme_complete: bool

    def for_symbol(self, symbol: str) -> StockClassification:
        row = self.industry.stocks.get(symbol)
        return StockClassification(
            row.level_one if row else None,
            row.level_two if row else None,
            tuple(sorted(set(self.themes.by_stock.get(symbol, ())) & self.valid_themes.keys())),
        )


class _Group(BaseModel):
    summary: StockClusterSummary
    members: list[StockClusterMemberRead]
    added: list[str]
    removed: list[str]
    theme_codes: list[str] = []


class _Snapshot(BaseModel):
    trade_date: date
    previous_trade_date: date | None
    generated_at: datetime
    algorithm_version: int
    input_hash: str
    coverage: StockClusterCoverage
    path_dates: list[date]
    groups: dict[str, _Group]
    stocks: dict[str, StockClusterMatch]
    industries: list[StockClusterTag]
    themes: list[StockClusterTag]


class _FrozenInputs(BaseModel):
    returns: dict[date, dict[str, float]]
    names: dict[str, str]
    classifications: dict[str, StockClassification]
    industry: MarketIndustryDirectoryRead
    themes: dict[str, StockThemeRead]
    theme_as_of: date | None
    theme_complete: bool


def _classifications(source: ManagedTushareSource, day: date) -> _Classifications:
    industry = read_industry_directory(source, day)
    if industry.as_of != day:
        industry = MarketIndustryDirectoryRead(status="partial")
    themes = read_stock_theme_directory(source)
    if (
        themes.as_of is None
        or not day - _MAX_THEME_DIRECTORY_AGE <= themes.as_of <= day
        or themes.directory_date is None
        or themes.directory_date > day
    ):
        themes = MarketStockThemeDirectoryRead(status="partial")
    valid = {
        code: row
        for code, row in themes.themes.items()
        if day - _MAX_THEME_AGE <= row.membership_date <= day and row.member_count > 0
    }
    complete = (
        themes.status == "ok"
        and themes.as_of == day
        and bool(valid)
        and len(valid) == themes.configured_themes
    )
    return _Classifications(
        industry=industry, themes=themes, valid_themes=valid, theme_complete=complete
    )


def _tags(counts: Counter[str], names: dict[str, str]) -> list[StockClusterTag]:
    return [
        StockClusterTag(code=code, name=names.get(code, code), count=count)
        for code, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]


def _project(
    result: StockClusters,
    names: dict[str, str],
    classifications: dict[str, StockClassification],
    directories: _Classifications,
    *,
    previous: _Snapshot | None,
    generated_at: datetime,
    input_hash: str,
) -> _Snapshot:
    one = directories.industry.level_one
    two = {code: row.name for code, row in directories.industry.level_two.items()}
    industry_names = one | two
    theme_names = {code: row.name for code, row in directories.valid_themes.items()}
    theme_aliases = stock_theme_aliases(classifications)
    groups: dict[str, _Group] = {}
    industry_counts = Counter[str]()
    theme_counts = Counter[str]()
    stocks = {
        symbol: StockClusterMatch(symbol=symbol, name=names[symbol], status="insufficient")
        for symbol in result.insufficient
    }
    stocks.update(
        {
            symbol: StockClusterMatch(symbol=symbol, name=names[symbol], status="unassigned")
            for symbol in result.unassigned
        }
    )
    for group in result.groups:
        members = []
        industry = Counter[str]()
        theme = Counter[str]()
        for member in group.members:
            symbol = member.symbol
            label = classifications[symbol]
            industry.update(code for code in (label.level_one, label.level_two) if code)
            theme.update(label.themes)
            members.append(
                StockClusterMemberRead.model_validate(
                    asdict(member)
                    | {
                        "name": names[symbol],
                        "level_one": one.get(label.level_one or ""),
                        "level_two": two.get(label.level_two or ""),
                        "themes": [theme_names[code] for code in label.themes],
                    }
                )
            )
        industry_tags, theme_tags = _tags(industry, industry_names), _tags(theme, theme_names)
        industry_counts.update(industry)
        theme_counts.update(theme)
        distinct_themes: dict[str, StockClusterTag] = {}
        for tag in sorted(theme_tags, key=lambda item: (-item.count, len(item.name), item.code)):
            distinct_themes.setdefault(theme_aliases[tag.code], tag)
        featured_themes = list(distinct_themes.values())
        representative_name = names[group.representative]
        common_theme = next(
            (
                tag.name
                for tag in featured_themes
                if tag.count * 2 > len(members)
                and directories.valid_themes[tag.code].member_count * 5 <= len(names)
            ),
            None,
        )
        common_industry = next(
            (tag.name for tag in industry_tags if tag.count * 2 > len(members) and tag.code in one),
            None,
        )
        name = f"{common_theme or common_industry or '跨行业联动'} · {representative_name}"
        groups[group.id] = _Group(
            summary=StockClusterSummary(
                id=group.id,
                name=name,
                representative=group.representative,
                representative_name=representative_name,
                member_count=len(members),
                correlation=group.correlation,
                excess1=group.excess1,
                excess5=group.excess5,
                excess20=group.excess20,
                strength=group.strength,
                industries=industry_tags,
                themes=featured_themes,
                previous_id=group.previous_id,
                added_count=len(group.added),
                removed_count=len(group.removed),
                stable_pair_ratio=group.stable_pair_ratio,
            ),
            members=members,
            theme_codes=list(theme),
            added=[f"{names[symbol]} {symbol}" for symbol in group.added],
            removed=[
                f"{previous.stocks[symbol].name} {symbol}"
                if previous and symbol in previous.stocks
                else symbol
                for symbol in group.removed
            ],
        )
        for member_read in members:
            stocks[member_read.symbol] = StockClusterMatch(
                symbol=member_read.symbol,
                name=member_read.name,
                status="clustered",
                cluster_id=group.id,
                cluster_name=name,
            )
    return _Snapshot(
        trade_date=result.trade_date,
        previous_trade_date=previous.trade_date if previous else None,
        generated_at=generated_at,
        algorithm_version=VERSION,
        input_hash=input_hash,
        coverage=StockClusterCoverage(
            eligible=len(names),
            clustered=len(names) - len(result.insufficient) - len(result.unassigned),
            insufficient=len(result.insufficient),
            unassigned=len(result.unassigned),
            industry_classified=sum(bool(item.level_one) for item in classifications.values()),
            theme_classified=sum(bool(item.themes) for item in classifications.values()),
            checked_themes=len(directories.valid_themes),
            configured_themes=directories.themes.configured_themes,
            theme_complete=directories.theme_complete,
            industry_as_of=directories.industry.as_of,
            theme_as_of=directories.themes.as_of,
        ),
        path_dates=list(result.path_dates),
        groups=groups,
        stocks=stocks,
        industries=_tags(industry_counts, industry_names),
        themes=_tags(theme_counts, theme_names),
    )


@lru_cache(maxsize=4)
def _read_saved(source_key: str, day: date, version: int) -> _Snapshot:
    with SessionLocal() as db:
        content = db.scalar(
            select(StockClusterSnapshot.results).where(
                StockClusterSnapshot.source_key == source_key,
                StockClusterSnapshot.trade_date == day,
                StockClusterSnapshot.algorithm_version == version,
            )
        )
    if content is None:
        raise KeyError(day)
    return _Snapshot.model_validate_json(decompress(content))


def _load(source_key: str, day: date) -> _Snapshot | None:
    try:
        return _read_saved(source_key, day, VERSION)
    except KeyError:
        return None


@lru_cache(maxsize=2)
def _read_frozen(source_key: str, day: date, version: int, input_hash: str) -> _FrozenInputs | None:
    with SessionLocal() as db:
        content = db.scalar(
            select(StockClusterSnapshot.inputs).where(
                StockClusterSnapshot.source_key == source_key,
                StockClusterSnapshot.trade_date == day,
                StockClusterSnapshot.algorithm_version == version,
                StockClusterSnapshot.input_hash == input_hash,
            )
        )
    return _FrozenInputs.model_validate_json(decompress(content)) if content is not None else None


def _saved_days(source_key: str, *, before: date | None = None) -> list[date]:
    query = select(StockClusterSnapshot.trade_date).where(
        StockClusterSnapshot.source_key == source_key,
        StockClusterSnapshot.algorithm_version == VERSION,
    )
    if before is not None:
        query = query.where(StockClusterSnapshot.trade_date < before)
    with SessionLocal() as db:
        return list(
            db.scalars(query.order_by(StockClusterSnapshot.trade_date.desc()).limit(_HISTORY_DAYS))
        )


def _frozen_inputs(
    sessions: list[EquityMarketSession],
    names: dict[str, str],
    classifications: dict[str, StockClassification],
    directories: _Classifications,
    previous_memberships: dict[str, frozenset[str]],
) -> bytes:
    return json.dumps(
        {
            "algorithm_version": VERSION,
            "quant_version": QUANT_VERSION,
            "stock_universe": "sh_sz_a",
            "configured_themes": directories.themes.configured_themes,
            "returns": {session.trade_date.isoformat(): session.returns for session in sessions},
            "names": names,
            "classifications": {key: asdict(row) for key, row in classifications.items()},
            "industry": directories.industry.model_dump(mode="json", exclude={"stocks"}),
            "themes": {
                key: row.model_dump(mode="json") for key, row in directories.valid_themes.items()
            },
            "theme_as_of": directories.themes.as_of.isoformat()
            if directories.themes.as_of
            else None,
            "theme_complete": directories.theme_complete,
            "previous": {key: sorted(members) for key, members in previous_memberships.items()},
        },
        sort_keys=True,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode()


def refresh_stock_clustering() -> None:
    now = now_china()
    if now.hour < 17 or (source := enabled_tushare_source()) is None:
        return
    with refresh_lock(
        f"wealth-os:stock-clustering:{source.key}:{now.date()}",
        timeout=900,
        wait=0,
        allow_uncached=False,
    ) as acquired:
        if acquired:
            _refresh(source, now)


def _refresh(source: ManagedTushareSource, now: datetime) -> None:
    day = now.date()
    if _replay_pending(source, day):
        return
    with SessionLocal() as db:
        if db.get(StockClusterSnapshot, (source.key, day, VERSION)) is not None:
            return
    try:
        days = read_market_calendar(source, day - timedelta(days=180), day)[-EXTENDED_LOOKBACK:]
        if len(days) < LOOKBACK or days[-1] != day:
            return
        listings = read_market_listings(source)
        sessions = read_cached_equity_sessions(source, days)
        missing = [stamp for stamp in reversed(days) if stamp not in sessions]
        # 分批补共用行情缓存，避免首次运行集中请求几十个交易日。
        for stamp in missing[:4]:
            sessions[stamp] = read_equity_session(
                f"{_SERIES_CACHE}:equal:{source.key}",
                stamp,
                source.provider(),
                listings,
            )
    except (TushareProviderError, ValueError):
        return
    ordered = _cached_suffix(days, sessions)
    if len(ordered) < LOOKBACK:
        return
    directories = _classifications(source, day)
    if now.hour < 20 and (not directories.valid_themes or not directories.industry.stocks):
        return
    names = {
        row.symbol: row.name or row.symbol
        for row in listings
        if is_sh_sz_a_stock(row.symbol)
        and row.listed_on <= day
        and (row.delisted_on is None or day < row.delisted_on)
    }
    if not names or not sessions[day].returns:
        return
    classes = {symbol: directories.for_symbol(symbol) for symbol in names}
    _save_clusters(source, ordered, names, classes, directories)


def _cached_suffix(
    days: tuple[date, ...], sessions: dict[date, EquityMarketSession]
) -> list[EquityMarketSession]:
    suffix = []
    for day in reversed(days):
        session = sessions.get(day)
        if session is None or not session.returns:
            break
        suffix.append(session)
    suffix.reverse()
    return suffix


def _earlier_cached_context(
    source: ManagedTushareSource, first: date, needed: int
) -> list[EquityMarketSession]:
    if needed <= 0:
        return []
    try:
        calendar = read_market_calendar(
            source, first - timedelta(days=180), first - timedelta(days=1)
        )
        days = tuple(day for day in calendar if day < first)[-needed:]
        return _cached_suffix(days, read_cached_equity_sessions(source, days))
    except (TushareProviderError, ValueError):
        return []


def _replay_pending(source: ManagedTushareSource, end: date) -> bool:
    # 历史快照保留冻结行情和分类，只在其日期之前追加已核验的统一行情缓存。
    completed = select(StockClusterSnapshot.trade_date).where(
        StockClusterSnapshot.source_key == source.key,
        StockClusterSnapshot.algorithm_version == VERSION,
    )
    with SessionLocal() as db:
        archived = (
            db.execute(
                select(
                    StockClusterSnapshot.trade_date,
                    StockClusterSnapshot.inputs,
                    StockClusterSnapshot.results,
                )
                .where(
                    StockClusterSnapshot.source_key == source.key,
                    StockClusterSnapshot.trade_date <= end,
                    StockClusterSnapshot.algorithm_version < VERSION,
                    StockClusterSnapshot.trade_date.not_in(completed),
                )
                .order_by(
                    StockClusterSnapshot.trade_date, StockClusterSnapshot.algorithm_version.desc()
                )
                .limit(1)
            )
            .tuples()
            .first()
        )
    if archived is None:
        return False
    day, inputs, results = archived
    old = _FrozenInputs.model_validate_json(decompress(inputs))
    coverage = _Snapshot.model_validate_json(decompress(results)).coverage
    names = {symbol: name for symbol, name in old.names.items() if is_sh_sz_a_stock(symbol)}
    classifications = {symbol: old.classifications[symbol] for symbol in names}
    sessions = [
        EquityMarketSession(stamp, returns, 0) for stamp, returns in sorted(old.returns.items())
    ]
    if sessions:
        sessions = [
            *_earlier_cached_context(
                source, sessions[0].trade_date, EXTENDED_LOOKBACK - len(sessions)
            ),
            *sessions,
        ]
    directories = _Classifications(
        industry=old.industry,
        themes=MarketStockThemeDirectoryRead(
            status="ok" if old.theme_complete else "partial",
            as_of=old.theme_as_of,
            configured_themes=coverage.configured_themes,
        ),
        valid_themes=old.themes,
        theme_complete=old.theme_complete,
    )
    _save_clusters(source, sessions, names, classifications, directories)
    return day == end


def _save_clusters(
    source: ManagedTushareSource,
    sessions: list[EquityMarketSession],
    names: dict[str, str],
    classes: dict[str, StockClassification],
    directories: _Classifications,
) -> None:
    day = sessions[-1].trade_date
    ordered = [
        EquityMarketSession(
            session.trade_date,
            {
                symbol: value
                for symbol, value in session.returns.items()
                if is_sh_sz_a_stock(symbol)
            },
            0,
        )
        for session in sessions
    ]
    if any(not session.returns for session in ordered):
        return
    history = _saved_days(source.key, before=day)
    previous = _load(source.key, history[0]) if history else None
    previous_memberships = (
        {
            key: frozenset(member.symbol for member in group.members)
            for key, group in previous.groups.items()
        }
        if previous
        else {}
    )
    result = cluster_stocks(
        ordered,
        tuple(names),
        classes,
        theme_complete=directories.theme_complete,
        previous=previous_memberships,
        model="extended",
    )
    inputs = _frozen_inputs(ordered, names, classes, directories, previous_memberships)
    input_hash = f"sha256:{hashlib.sha256(inputs).hexdigest()}"
    snapshot = _project(
        result,
        names,
        classes,
        directories,
        previous=previous,
        generated_at=now_china(),
        input_hash=input_hash,
    )
    if (current := enabled_tushare_source()) is None or current.key != source.key:
        return
    with SessionLocal() as db:
        db.add(
            StockClusterSnapshot(
                source_key=source.key,
                trade_date=day,
                algorithm_version=VERSION,
                generated_at=snapshot.generated_at,
                input_hash=input_hash,
                inputs=compress(inputs),
                results=compress(snapshot.model_dump_json().encode()),
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if db.get(StockClusterSnapshot, (source.key, day, VERSION)) is None:
                raise


def read_stock_clusters(
    day: date | None,
    *,
    industry: str | None,
    theme: str | None,
    strength: ClusterStrength | None,
    min_members: int,
    keyword: str | None,
    offset: int,
    limit: int,
    sort_by: ClusterSort | None = None,
    direction: ClusterSortDirection = "desc",
    include_overview: bool = False,
) -> StockClusterList:
    source = enabled_tushare_source()
    if source is None:
        return StockClusterList(status="unconfigured")
    days = _saved_days(source.key)
    target = day or (days[0] if days else None)
    snapshot = _load(source.key, target) if target else None
    if snapshot is None:
        return StockClusterList(
            status="unavailable" if day else "waiting",
            trade_date=target,
            trading_days=days,
        )
    rows = [
        group.summary
        for group in snapshot.groups.values()
        if group.summary.member_count >= min_members
        and (strength is None or group.summary.strength == strength)
        and (industry is None or any(item.code == industry for item in group.summary.industries))
        and (
            theme is None
            or theme in group.theme_codes
            or any(item.code == theme for item in group.summary.themes)
        )
    ]
    rows.sort(key=lambda row: (-row.member_count, -row.correlation, row.id))
    if sort_by is not None:
        rows = _sort_rows(rows, _CLUSTER_SORT_KEYS[sort_by], direction)
    q = (keyword or "").strip().casefold()
    matches = (
        [
            row
            for row in snapshot.stocks.values()
            if q in row.symbol.casefold() or q in row.name.casefold()
        ]
        if q
        else []
    )
    matches.sort(
        key=lambda row: (q not in {row.symbol.casefold(), row.name.casefold()}, row.symbol)
    )
    return StockClusterList(
        status="ok",
        trade_date=snapshot.trade_date,
        trading_days=days,
        previous_trade_date=snapshot.previous_trade_date,
        generated_at=snapshot.generated_at,
        algorithm_version=snapshot.algorithm_version,
        input_hash=snapshot.input_hash,
        coverage=snapshot.coverage,
        total=len(rows),
        items=[
            row.model_copy(update={"industries": row.industries[:2], "themes": row.themes[:2]})
            for row in rows[offset : offset + limit]
        ],
        industries=snapshot.industries,
        themes=snapshot.themes,
        matches=matches[:12],
        overview=(
            [StockClusterMapPoint.model_validate(row, from_attributes=True) for row in rows]
            if include_overview
            else []
        ),
    )


def read_stock_cluster(
    day: date,
    cluster_id: str,
    focus: str | None,
    offset: int,
    limit: int,
    *,
    sort_by: ClusterMemberSort | None = None,
    direction: ClusterSortDirection = "desc",
) -> StockClusterDetail | None:
    source = enabled_tushare_source()
    snapshot = _load(source.key, day) if source else None
    group = snapshot.groups.get(cluster_id) if snapshot else None
    if snapshot is None or group is None:
        return None
    focused = next((member for member in group.members if member.symbol == focus), None)
    ordered = (
        [focused, *(row for row in group.members if row.symbol != focus)]
        if focused
        else group.members
    )
    comparison = [member for member in ordered if member.excess_path][:4]
    if sort_by is not None:
        ordered = _sort_rows(
            sorted(group.members, key=lambda member: member.symbol),
            _MEMBER_SORT_KEYS[sort_by],
            direction,
        )
    return StockClusterDetail(
        summary=group.summary,
        trade_date=day,
        path_dates=snapshot.path_dates,
        total=len(ordered),
        members=ordered[offset : offset + limit],
        comparison=comparison,
        added=group.added,
        removed=group.removed,
    )


def read_stock_cluster_relationships(
    day: date,
    cluster_id: str,
    focus: str | None,
    offset: int,
    limit: int,
) -> StockClusterRelationships | None:
    source = enabled_tushare_source()
    snapshot = _load(source.key, day) if source else None
    group = snapshot.groups.get(cluster_id) if snapshot else None
    if source is None or snapshot is None or group is None:
        return None
    frozen = _read_frozen(source.key, day, snapshot.algorithm_version, snapshot.input_hash)
    if frozen is None:
        return None
    members = []
    aliases = stock_theme_aliases(frozen.classifications)
    themes: dict[str, str] = {}
    for row in group.members:
        codes = {
            aliases[code]
            for code in frozen.classifications[row.symbol].themes
            if aliases[code] in frozen.themes
        }
        theme_codes = sorted(codes, key=lambda code: (frozen.themes[code].member_count, code))
        themes.update((code, frozen.themes[code].name) for code in theme_codes)
        members.append(
            StockClusterLinkMember(
                symbol=row.symbol,
                name=row.name,
                level_one=row.level_one,
                level_two=row.level_two,
                theme_codes=theme_codes,
                excess_path=row.excess_path,
            )
        )
    symbols = [row.symbol for row in members]
    anchor = focus if focus is not None and focus in symbols else group.summary.representative
    matrix = symbols[offset : offset + limit]
    sessions = [
        EquityMarketSession(stamp, returns, 0) for stamp, returns in sorted(frozen.returns.items())
    ]
    links = stock_cluster_links(sessions, matrix, focus=anchor, members=symbols)
    return StockClusterRelationships(
        focus=anchor,
        members=members,
        matrix_symbols=matrix,
        themes=themes,
        links=[StockClusterLinkRead.model_validate(link) for link in links],
    )
