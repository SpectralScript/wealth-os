"""冻结经确认的真实账本和固定日行情，保存估值回执。"""

from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import literal, select, tuple_
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.application.external_fact_ledger import position_quantities, read_ledger
from app.application.external_facts import ExternalFacts
from app.application.fixed_data import visible_fixed_data_reference
from app.application.portfolio_opening import OpeningConflict, OpeningNotFound
from app.application.quant_gateway import (
    QuantFixedDataQuery,
    QuantGateway,
    QuantPortfolioValuationRequest,
)
from app.core.canonical import stable_hash
from app.core.time import CHINA_TZ, ensure_china_timezone, now_china
from app.domain.external_facts import LedgerImage
from app.domain.portfolio_opening import OpeningFactRead
from app.domain.portfolio_valuation import (
    MAX_ASSETS,
    PAGE_SIZE,
    PRICE_ITEM,
    ValuationBusinessInput,
    ValuationCheckpoint,
    ValuationCreate,
    ValuationDetails,
    ValuationFXEvidence,
    ValuationHistory,
    ValuationPrice,
    ValuationPriceEvidence,
    ValuationSummary,
)
from app.models import Account, Exchange, Instrument, Market, PortfolioValuationRecord
from app.models.external_fact import ExternalLedgerPosting
from app.services.auth import write_audit
from app.services.position_lots import PositionLotError

PRICE_FIELDS = ("symbol", "exchange", "currency", "trade_date", "known_at", "close")
EXCHANGE_SUFFIX = {"SSE": ".SH", "SZSE": ".SZ", "BSE": ".BJ"}


class ValuationRejected(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _opening_matches(image: LedgerImage, opening: OpeningFactRead) -> bool:
    return (
        (image.cash_balance, image.available_cash) == (opening.cash_balance, opening.available_cash)
        and position_quantities(image)
        == {
            holding.instrument_id: (holding.quantity, holding.available_quantity)
            for holding in opening.holdings
        }
        and Counter(
            (
                lot.instrument_id,
                lot.opened_at.date(),
                lot.remaining_quantity,
                lot.remaining_cost_basis,
            )
            for lot in image.lots
        )
        == Counter(
            (holding.instrument_id, lot.opened_on, lot.quantity, lot.cost_basis)
            for holding in opening.holdings
            for lot in holding.lots
        )
    )


def _price_symbol(symbol: str, exchange: str) -> str:
    suffix = EXCHANGE_SUFFIX.get(exchange, "")
    if suffix and len(symbol) == 6 and symbol.isascii() and symbol.isdecimal():
        return symbol + suffix
    if exchange == "SSE" and symbol.endswith(".SS"):
        return symbol[:-3] + ".SH"
    return symbol


def _ledger_hash(image: LedgerImage) -> str:
    return str(
        stable_hash(
            image.model_dump(
                exclude={
                    "positions": {"__all__": {"last_price", "market_value", "industry"}},
                }
            )
        )
    )


class PortfolioValuations:
    def __init__(
        self, db: Session, owner: str, roles: frozenset[str], gateway: QuantGateway
    ) -> None:
        self.db = db
        self.owner = owner
        self.gateway = gateway
        self.facts = ExternalFacts(db, owner, roles)
        self.opening = self.facts.opening

    def checkpoint(
        self,
        account: Account,
    ) -> tuple[ValuationCheckpoint, OpeningFactRead | LedgerImage] | None:
        record = self.opening.latest_fact(account.id)
        if record is None:
            return None
        opening = self.opening.read(account.portfolio_id, account.id, record.version)
        batch = self.facts.latest_confirmed(account)
        if batch is None:
            return ValuationCheckpoint(
                id=opening.id,
                effective_on=opening.effective_on,
                recorded_at=ensure_china_timezone(opening.recorded_at),
                opening_id=opening.id,
                opening_version=opening.version,
            ), opening
        if batch.period_end is None:
            raise OpeningConflict("已确认账单缺少日终时点，请核对确认回执。")
        posting = self.facts.posting(batch, "confirm")
        return ValuationCheckpoint(
            id=posting.id,
            effective_on=batch.period_end,
            external_import_id=batch.id,
            statement_sha256=batch.source_sha256,
            recorded_at=ensure_china_timezone(posting.recorded_at),
            opening_id=opening.id,
            opening_version=opening.version,
        ), LedgerImage.model_validate(posting.after)

    def list(self, portfolio: str, identity: str, cursor: str | None) -> ValuationHistory:
        account = self.opening.require_account(portfolio, identity)
        checkpoint = self.checkpoint(account)
        query = select(PortfolioValuationRecord).where(
            PortfolioValuationRecord.account_id == account.id
        )
        if cursor is not None:
            previous = self._owned_record(account, cursor)
            query = query.where(
                tuple_(PortfolioValuationRecord.recorded_at, PortfolioValuationRecord.id)
                < tuple_(literal(previous.recorded_at), literal(previous.id))
            )
        rows = self.db.scalars(
            query.order_by(
                PortfolioValuationRecord.recorded_at.desc(), PortfolioValuationRecord.id.desc()
            ).limit(PAGE_SIZE + 1)
        ).all()
        return ValuationHistory(
            checkpoint=checkpoint[0] if checkpoint else None,
            items=[self._summary(row) for row in rows[:PAGE_SIZE]],
            next_cursor=rows[PAGE_SIZE - 1].id if len(rows) > PAGE_SIZE else None,
        )

    def get(self, portfolio: str, account_id: str, identity: str) -> ValuationDetails:
        account = self.opening.require_account(portfolio, account_id)
        return self._details(account, self._owned_record(account, identity))

    def confirmed_available_cash(self, valuation: ValuationDetails) -> Decimal:
        checkpoint = valuation.business_input.checkpoint
        if checkpoint.external_import_id:
            posted = self.db.scalar(
                select(ExternalLedgerPosting).where(
                    ExternalLedgerPosting.id == checkpoint.id,
                    ExternalLedgerPosting.import_id == checkpoint.external_import_id,
                    ExternalLedgerPosting.action == "confirm",
                )
            )
            if posted is None:
                raise OpeningConflict("固定估值缺少已确认的现金证据。")
            image = LedgerImage.model_validate(posted.after)
            if _ledger_hash(image) != valuation.business_input.ledger_hash:
                raise OpeningConflict("现金证据与固定估值账本摘要不一致。")
            return image.available_cash
        opening = self.opening.read(
            valuation.portfolio_id, valuation.account_id, checkpoint.opening_version
        )
        if opening.id != checkpoint.id:
            raise OpeningConflict("期初现金证据与固定估值账本不一致。")
        return opening.available_cash

    def _owned_record(self, account: Account, identity: str) -> PortfolioValuationRecord:
        row = self.db.scalar(
            select(PortfolioValuationRecord).where(
                PortfolioValuationRecord.id == identity,
                PortfolioValuationRecord.account_id == account.id,
            )
        )
        if row is None:
            raise OpeningNotFound("未找到该账户的估值回执。")
        return row

    def freeze(self, command: ValuationCreate) -> ValuationDetails:
        self.opening.require_editor()
        account = self.opening.require_account(command.portfolio_id, command.account_id, lock=True)
        if account.currency != "CNY" or account.portfolio.base_currency != "CNY":
            raise ValuationRejected(
                "valuation_fx_required",
                "本轮支持 CNY 本币估值。该账户需要经核验的固定汇率和跨币种估值契约。",
            )
        if account.portfolio.status != "active" or self.facts.has_untracked_movements(account):
            raise OpeningConflict("真实账本含其他来源的后续事实或组合未生效，请先完成账本核对。")
        latest = self.checkpoint(account)
        if latest is None:
            raise OpeningConflict("请先确认账户期初，再冻结估值输入。")
        checkpoint, expected = latest
        if checkpoint.id != command.checkpoint_id:
            raise OpeningConflict("账本版本已变化，请刷新并核对新的已确认时点。")
        try:
            image = read_ledger(self.db, account, max_positions=MAX_ASSETS, max_lots=400)
        except PositionLotError as error:
            raise OpeningConflict(str(error)) from error
        matches = (
            _opening_matches(image, expected)
            if isinstance(expected, OpeningFactRead)
            else _ledger_hash(image) == _ledger_hash(expected)
        )
        if not matches:
            raise OpeningConflict("当前现金、持仓或成本批次与已确认账本不一致，请先对账。")
        valued_at = datetime.combine(checkpoint.effective_on, time.max, CHINA_TZ)
        price, source_identity = self._read_prices(command.price_reference_id, image, valued_at)
        inputs = ValuationBusinessInput(
            checkpoint=checkpoint,
            ledger_hash=_ledger_hash(image),
            valued_at=valued_at,
            price=price,
            fx=ValuationFXEvidence(as_of=valued_at),
        )
        digest = str(
            stable_hash({"inputs": inputs.model_dump(), "source_identity": source_identity})
        )
        existing = select(PortfolioValuationRecord).where(
            PortfolioValuationRecord.account_id == account.id,
            PortfolioValuationRecord.input_hash == digest,
        )
        row = self.db.scalar(existing)
        if row is None:
            row = self._store(account, image, inputs, source_identity, digest, existing)
        result = self._details(account, row)
        self.db.commit()
        return result

    def _store(
        self,
        account: Account,
        image: LedgerImage,
        inputs: ValuationBusinessInput,
        source_identity: str,
        digest: str,
        existing: Select[tuple[PortfolioValuationRecord]],
    ) -> PortfolioValuationRecord:
        native = self.gateway.value_portfolio(
            QuantPortfolioValuationRequest(
                account_id=account.id,
                valued_at=inputs.valued_at,
                base_currency=account.portfolio.base_currency,
                price_version_id=inputs.price.version_id,
                positions={item.instrument_id: item.quantity for item in image.positions},
                cash={account.currency: image.cash_balance},
                prices={item.instrument_id: item.close for item in inputs.price.prices},
                business_input_hash=digest,
                source_identity=source_identity,
            )
        )
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        identity = self.db.scalar(
            insert(PortfolioValuationRecord)
            .values(
                id=str(uuid4()),
                account_id=account.id,
                input_hash=digest,
                recorded_by=self.owner,
                recorded_at=now_china(),
                business_input=inputs.model_dump(mode="json"),
                source_identity=source_identity,
                state=native.state,
                valuation=native.valuation,
            )
            .on_conflict_do_nothing(index_elements=["account_id", "input_hash"])
            .returning(PortfolioValuationRecord.id)
        )
        row = self.db.scalars(existing).one()
        if identity is not None:
            write_audit(
                self.db,
                "portfolio.valuation_frozen",
                "portfolio_valuation",
                "已冻结真实账本输入并保存固定估值。",
                self.owner,
                row.id,
                {
                    "account_id": account.id,
                    "checkpoint_id": inputs.checkpoint.id,
                    "price_version_id": inputs.price.version_id,
                },
            )
        return row

    def _read_prices(
        self, reference_id: str, image: LedgerImage, valued_at: datetime
    ) -> tuple[ValuationPriceEvidence, str]:
        reference = visible_fixed_data_reference(self.db, f"user:{self.owner}", reference_id)
        if reference is None or reference.item_code != PRICE_ITEM:
            raise OpeningNotFound("未找到可用的固定日收盘价引用。")
        detail = self.gateway.describe_data_version(
            reference.version_id, workspace_key=reference.workspace_key
        )
        if (
            detail.version_id != reference.version_id
            or detail.data_name != "daily_prices"
            or detail.kind != "standard"
            or not set(PRICE_FIELDS).issubset({field.name for field in detail.fields})
            or detail.known_at_field != "known_at"
        ):
            raise ValuationRejected("valuation_price_contract", "请选择已授权的标准日收盘价版本。")
        instruments = self._instruments(image, valued_at.date())
        result = self.gateway.query_data_version(
            QuantFixedDataQuery(
                version_id=reference.version_id,
                range_field="trade_date",
                range_start=valued_at.date(),
                range_end=valued_at.date() + timedelta(days=1),
                columns=PRICE_FIELDS,
                revision_view="point_in_time"
                if detail.history_mode == "complete"
                else "latest_within_version",
                as_of=valued_at if detail.history_mode == "complete" else None,
                symbol_field="symbol" if instruments else None,
                symbols=tuple(sorted(instruments)),
                workspace_key=reference.workspace_key,
            )
        )
        if (
            result.version_id != detail.version_id
            or result.source_identity != detail.source_identity
        ):
            raise OpeningConflict("行情版本或运行环境已变化，请刷新固定版本后重试。")
        prices: dict[str, ValuationPrice] = {}
        for row in result.rows:
            symbol = str(row["symbol"])
            if not instruments:
                break
            if symbol not in instruments or symbol in prices:
                raise ValuationRejected(
                    "valuation_price_ambiguous", "日行情包含重复或未请求的证券。"
                )
            instrument_id, exchange = instruments[symbol]
            if row["exchange"] != exchange:
                raise ValuationRejected(
                    "valuation_price_ambiguous", f"{symbol} 的行情交易所与账本不一致。"
                )
            if row["currency"] != "CNY":
                raise ValuationRejected(
                    "valuation_fx_required",
                    f"{symbol} 的报价需要固定汇率，请核对行情币种。",
                )
            try:
                price = ValuationPrice.model_validate({"instrument_id": instrument_id, **row})
            except ValidationError as error:
                raise ValuationRejected(
                    "valuation_price_invalid", f"{symbol} 缺少有效时点或正的收盘价。"
                ) from error
            if price.trade_date != valued_at.date() or price.known_at > valued_at:
                raise ValuationRejected(
                    "valuation_price_time",
                    f"{symbol} 的收盘价或可得时点超出估值日终，请选择对应的固定版本。",
                )
            prices[symbol] = price
        missing = sorted(instruments.keys() - prices.keys())
        if missing:
            raise ValuationRejected(
                "valuation_price_missing",
                f"缺少 {'、'.join(missing)} 的当日收盘价，请补齐并选择完整固定版本。",
            )
        return ValuationPriceEvidence(
            reference_id=reference.id,
            version_id=result.version_id,
            query_hash=result.query_hash,
            history_mode=detail.history_mode,
            prices=list(prices.values()),
        ), result.source_identity

    def _instruments(self, image: LedgerImage, day: date) -> dict[str, tuple[str, str]]:
        found: dict[str, tuple[str, str]] = {}
        query = (
            select(Instrument, Exchange.code, Market.code, Market.currency)
            .join(Exchange, Instrument.exchange_id == Exchange.id)
            .join(Market, Instrument.market_id == Market.id)
            .where(Instrument.id.in_([row.instrument_id for row in image.positions]))
        )
        for instrument, exchange, market, currency in self.db.execute(query):
            if currency != "CNY":
                raise ValuationRejected(
                    "valuation_fx_required", "持仓含非 CNY 证券，需要固定汇率和跨币种估值契约。"
                )
            if (
                market not in {"CN", "CN_A"}
                or (instrument.listed_on is not None and instrument.listed_on > day)
                or (instrument.delisted_on is not None and instrument.delisted_on < day)
            ):
                raise ValuationRejected(
                    "valuation_instrument_scope", "持仓证券不在估值当日支持的中国市场范围内。"
                )
            symbol = _price_symbol(instrument.symbol, exchange)
            if symbol in found:
                raise ValuationRejected(
                    "valuation_price_ambiguous", "持仓证券对应同一行情代码，请核对证券映射。"
                )
            found[symbol] = (instrument.id, exchange)
        if len(found) != len(image.positions):
            raise OpeningConflict("持仓证券身份不完整，请先核对真实账本。")
        return found

    @staticmethod
    def _summary(row: PortfolioValuationRecord) -> ValuationSummary:
        inputs = ValuationBusinessInput.model_validate(row.business_input)
        return ValuationSummary(
            id=row.id,
            recorded_at=ensure_china_timezone(row.recorded_at),
            valued_at=inputs.valued_at,
            checkpoint_id=inputs.checkpoint.id,
            price_version_id=inputs.price.version_id,
            valuation_hash=str(row.valuation["valuation_hash"]),
            total_equity=Decimal(str(row.valuation["total_equity"])),
        )

    def _details(self, account: Account, row: PortfolioValuationRecord) -> ValuationDetails:
        return ValuationDetails.model_validate(
            {
                **self._summary(row).model_dump(),
                "portfolio_id": account.portfolio_id,
                "account_id": account.id,
                "business_input": row.business_input,
                "source_identity": row.source_identity,
                "state": row.state,
                "valuation": row.valuation,
            }
        )
