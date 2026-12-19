"""将人工确认的期初事实投影至现有账户、现金、持仓和成本批次。"""

from collections import Counter
from datetime import datetime, time
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.time import CHINA_TZ, ensure_china_timezone, now_china
from app.domain.execution_identity import content_hash
from app.domain.portfolio_opening import (
    MONEY_STEP,
    UNIT_COST_STEP,
    ExternalAccountCreate,
    ExternalPortfolioCreate,
    OpeningFactCreate,
    OpeningFactRead,
    OpeningHistory,
    OpeningHoldingRead,
)
from app.models import Account, CashMovement, Order, Portfolio, Position, PositionLot, Trade
from app.models.portfolio import EXTERNAL_FACT_ACCOUNT_TYPE
from app.models.portfolio_opening import PortfolioOpeningFact
from app.services.auth import write_audit
from app.services.market import get_instrument_by_market_symbol
from app.services.portfolio import create_portfolio, get_portfolio, record_cash_movement

ORIGIN = "opening_fact"
ZERO = Decimal("0")
PAGE_SIZE = 10


class OpeningNotFound(LookupError):
    """组合、账户或期初事实没有当前用户的访问权限。"""


class OpeningForbidden(PermissionError):
    """当前角色只能查看真实账本。"""


class OpeningConflict(ValueError):
    """当前版本或现有账本无法接受该写入。"""


class OpeningLedger:
    def __init__(self, db: Session, owner: str, roles: frozenset[str]) -> None:
        self.db = db
        self.owner = owner
        self.can_write = not roles.isdisjoint({"admin", "trader"})

    def require_editor(self) -> None:
        if not self.can_write:
            raise OpeningForbidden("当前角色只有查看真实账本的权限。")

    def list_portfolios(self) -> list[Portfolio]:
        return list(
            self.db.scalars(
                select(Portfolio)
                .where(
                    Portfolio.user_id == self.owner,
                    Portfolio.accounts.any(Account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE),
                )
                .order_by(Portfolio.name, Portfolio.id)
            )
        )

    def list_accounts(self, portfolio_id: str) -> list[Account]:
        rows = list(
            self.db.scalars(
                select(Account)
                .join(Account.portfolio)
                .where(
                    Portfolio.user_id == self.owner,
                    Portfolio.id == portfolio_id,
                    Account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE,
                )
                .order_by(Account.name, Account.id)
            )
        )
        if not rows:
            raise OpeningNotFound("未找到该真实组合。")
        return rows

    def require_account(self, portfolio_id: str, account_id: str, *, lock: bool = False) -> Account:
        statement = (
            select(Account)
            .join(Account.portfolio)
            .where(
                Portfolio.user_id == self.owner,
                Portfolio.id == portfolio_id,
                Account.id == account_id,
                Account.account_type == EXTERNAL_FACT_ACCOUNT_TYPE,
            )
        )
        if lock:
            statement = statement.with_for_update(of=Account, key_share=True)
        account = self.db.scalar(statement)
        if account is None:
            raise OpeningNotFound("未找到该真实账户。")
        return account

    def create_portfolio(self, command: ExternalPortfolioCreate) -> tuple[Portfolio, Account]:
        self.require_editor()
        try:
            portfolio = create_portfolio(
                self.db,
                user_id=self.owner,
                name=command.name,
                base_currency=command.base_currency,
            )
        except IntegrityError as error:
            raise OpeningConflict("该投资组合名称已存在。") from error
        account = self._create_account(portfolio, command.account)
        self.db.commit()
        return portfolio, account

    def create_account(self, portfolio_id: str, command: ExternalAccountCreate) -> Account:
        self.require_editor()
        portfolio = get_portfolio(self.db, user_id=self.owner, portfolio_id=portfolio_id, lock=True)
        if portfolio is None:
            raise OpeningNotFound("未找到该真实组合。")
        if not portfolio.accounts or any(
            account.account_type != EXTERNAL_FACT_ACCOUNT_TYPE for account in portfolio.accounts
        ):
            raise OpeningConflict("请在真实组合下新增真实账户。")
        account = self._create_account(portfolio, command)
        self.db.commit()
        return account

    def _create_account(self, portfolio: Portfolio, command: ExternalAccountCreate) -> Account:
        if portfolio.status != "active":
            raise OpeningConflict("当前组合不能新增账户。")
        account = Account(
            portfolio=portfolio,
            name=command.name,
            currency=command.currency,
            account_type=EXTERNAL_FACT_ACCOUNT_TYPE,
            cash_balance=ZERO,
            available_cash=ZERO,
        )
        self.db.add(account)
        try:
            self.db.flush()
        except IntegrityError as error:
            raise OpeningConflict("该组合下已存在同名账户。") from error
        write_audit(
            self.db,
            "portfolio.external_account_created",
            "account",
            "已登记真实账户。",
            self.owner,
            account.id,
            {"portfolio_id": portfolio.id},
        )
        return account

    def history(self, portfolio_id: str, account_id: str, before: int | None) -> OpeningHistory:
        account = self.require_account(portfolio_id, account_id)
        query = select(PortfolioOpeningFact).where(PortfolioOpeningFact.account_id == account.id)
        if before is not None:
            query = query.where(PortfolioOpeningFact.version < before)
        rows = self.db.scalars(
            query.order_by(PortfolioOpeningFact.version.desc()).limit(PAGE_SIZE + 1)
        ).all()
        items = [self._read(row) for row in rows[:PAGE_SIZE]]
        return OpeningHistory(
            items=items, next_before=items[-1].version if len(rows) > PAGE_SIZE else None
        )

    def read(self, portfolio_id: str, account_id: str, version: int) -> OpeningFactRead:
        account = self.require_account(portfolio_id, account_id)
        row = self.db.scalar(
            select(PortfolioOpeningFact).where(
                PortfolioOpeningFact.account_id == account.id,
                PortfolioOpeningFact.version == version,
            )
        )
        if row is None:
            raise OpeningNotFound("未找到该期初版本。")
        return self._read(row)

    @staticmethod
    def _read(row: PortfolioOpeningFact) -> OpeningFactRead:
        return OpeningFactRead.model_validate(
            {
                **row.facts,
                "id": row.id,
                "account_id": row.account_id,
                "version": row.version,
                "previous_id": row.previous_id,
                "currency": row.currency,
                "effective_on": row.effective_on,
                "recorded_at": ensure_china_timezone(row.recorded_at),
            }
        )

    def latest_fact(self, account_id: str) -> PortfolioOpeningFact | None:
        return self.db.scalar(
            select(PortfolioOpeningFact)
            .where(PortfolioOpeningFact.account_id == account_id)
            .order_by(PortfolioOpeningFact.version.desc())
            .limit(1)
        )

    def confirm(
        self, portfolio_id: str, account_id: str, command: OpeningFactCreate, key: str
    ) -> OpeningFactRead:
        self.require_editor()
        account = self.require_account(portfolio_id, account_id, lock=True)
        fields = command.model_dump(
            mode="json", exclude={"expected_version", "effective_on", "holdings"}
        )
        digest = content_hash(command.model_dump(mode="json"))
        request = select(PortfolioOpeningFact).where(
            PortfolioOpeningFact.account_id == account.id,
            PortfolioOpeningFact.request_key == key,
        )
        existing = self.db.scalar(request)
        if existing is not None:
            return self._replay(existing, digest)

        previous = self.latest_fact(account.id)
        expected = previous.version if previous else 0
        if command.expected_version != expected:
            raise OpeningConflict("期初版本已变化，请刷新后重新核对。")
        now = now_china()
        if command.effective_on > now.date():
            raise ValueError("期初日期不能晚于当前日期。")
        if previous is not None and previous.effective_on != command.effective_on:
            raise OpeningConflict("修正沿用原期初日期。")
        if account.portfolio.status != "active":
            raise OpeningConflict("当前组合不能确认期初事实。")

        command.validate_statement()
        holdings = self._resolve_holdings(account, command)
        current = list(self.db.scalars(select(Position).where(Position.account_id == account.id)))
        lots = list(
            self.db.scalars(
                select(PositionLot).where(
                    PositionLot.account_id == account.id,
                    PositionLot.status != "superseded",
                )
            )
        )
        self._check_projection(account, previous, current, lots)
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        created = self.db.scalar(
            insert(PortfolioOpeningFact)
            .values(
                id=str(uuid4()),
                account_id=account.id,
                version=expected + 1,
                previous_id=previous.id if previous else None,
                request_key=key,
                request_hash=digest,
                currency=account.currency,
                effective_on=command.effective_on,
                recorded_at=now,
                recorded_by=self.owner,
                facts={**fields, "holdings": [item.model_dump(mode="json") for item in holdings]},
            )
            .on_conflict_do_nothing()
            .returning(PortfolioOpeningFact.id)
        )
        row = self.db.scalar(request)
        if row is None:
            raise OpeningConflict("期初版本已变化，请刷新后重新核对。")
        if created is None:
            return self._replay(row, digest)

        self._apply(account, row, command, holdings, current, lots)
        action = "corrected" if previous else "confirmed"
        write_audit(
            self.db,
            f"portfolio.opening_{action}",
            "portfolio_opening_fact",
            "已记录人工确认的期初事实。",
            self.owner,
            row.id,
            {"account_id": account.id, "version": row.version, "previous_id": row.previous_id},
        )
        result = self._read(row)
        self.db.commit()
        return result

    def _replay(self, row: PortfolioOpeningFact, digest: str) -> OpeningFactRead:
        if row.request_hash != digest:
            raise OpeningConflict("该请求编号已用于另一份期初记录。")
        result = self._read(row)
        self.db.commit()
        return result

    def _resolve_holdings(
        self, account: Account, command: OpeningFactCreate
    ) -> list[OpeningHoldingRead]:
        result = []
        for holding in command.holdings:
            instrument = get_instrument_by_market_symbol(self.db, holding.market, holding.symbol)
            if instrument is None:
                raise ValueError(f"未找到证券 {holding.market}:{holding.symbol}。")
            if instrument.market.currency != account.currency:
                raise ValueError(f"证券 {holding.symbol} 的市场币种与账户不一致。")
            if instrument.listed_on is not None and instrument.listed_on > command.effective_on:
                raise ValueError(f"证券 {holding.symbol} 在期初日期尚未上市。")
            if instrument.delisted_on is not None and instrument.delisted_on < command.effective_on:
                raise ValueError(f"证券 {holding.symbol} 已在期初日期前退市。")
            result.append(
                OpeningHoldingRead(
                    **{
                        **holding.model_dump(),
                        "market": instrument.market.code,
                        "symbol": instrument.symbol,
                        "instrument_id": instrument.id,
                        "instrument_name": instrument.name,
                    }
                )
            )
        if len({item.instrument_id for item in result}) != len(result):
            raise ValueError("同一证券只登记一条持仓，在其中填写各个成本批次。")
        return result

    def _check_projection(
        self,
        account: Account,
        previous: PortfolioOpeningFact | None,
        current: list[Position],
        lots: list[PositionLot],
    ) -> None:
        outside_movement = (
            select(CashMovement.id)
            .where(
                CashMovement.account_id == account.id,
                CashMovement.reference_type.is_distinct_from(ORIGIN),
            )
            .limit(1)
        )
        if (
            self.db.scalar(outside_movement) is not None
            or self.db.scalar(select(Trade.id).where(Trade.account_id == account.id).limit(1))
            is not None
            or self.db.scalar(select(Order.id).where(Order.account_id == account.id).limit(1))
            is not None
        ):
            raise OpeningConflict("账户已有后续事实，期初版本不能直接覆盖当前账本。")
        prior = self._read(previous) if previous else None
        expected_cash = (prior.cash_balance, prior.available_cash) if prior else (ZERO, ZERO)
        expected_positions = {
            item.instrument_id: self._position_values(item)
            for item in (prior.holdings if prior else [])
        }
        actual_positions = {
            row.instrument_id: (
                row.quantity,
                row.available_quantity,
                row.average_cost,
                row.last_price,
                row.market_value,
            )
            for row in current
        }
        expected_lots = Counter(
            (item.instrument_id, lot.opened_on, lot.quantity, lot.cost_basis)
            for item in (prior.holdings if prior else [])
            for lot in item.lots
        )
        actual_lots = Counter(
            (
                row.instrument_id,
                ensure_china_timezone(row.opened_at).date(),
                row.remaining_quantity,
                row.remaining_cost_basis,
            )
            for row in lots
        )
        if (
            (account.cash_balance, account.available_cash) != expected_cash
            or actual_positions != expected_positions
            or actual_lots != expected_lots
            or any(
                previous is None
                or row.source_type != ORIGIN
                or row.source_id != previous.id
                or row.status != "open"
                or row.original_quantity != row.remaining_quantity
                or row.original_cost_basis != row.remaining_cost_basis
                for row in lots
            )
        ):
            raise OpeningConflict("当前现金、持仓或成本批次已变化，须先核对后续事实。")

    @staticmethod
    def _position_values(
        item: OpeningHoldingRead,
    ) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
        total_cost = sum((lot.cost_basis for lot in item.lots), ZERO)
        return (
            item.quantity,
            item.available_quantity,
            (total_cost / item.quantity).quantize(MONEY_STEP),
            item.reference_price,
            (item.quantity * item.reference_price).quantize(MONEY_STEP),
        )

    def _apply(
        self,
        account: Account,
        fact: PortfolioOpeningFact,
        command: OpeningFactCreate,
        holdings: list[OpeningHoldingRead],
        current: list[Position],
        lots: list[PositionLot],
    ) -> None:
        record_cash_movement(
            self.db,
            account=account,
            movement_date=fact.effective_on,
            occurred_at=datetime.combine(fact.effective_on, time.min, CHINA_TZ),
            amount=command.cash_balance - account.cash_balance,
            available_delta=command.available_cash - account.available_cash,
            currency=account.currency,
            movement_type="opening_balance" if fact.version == 1 else "opening_correction",
            reference_type=ORIGIN,
            reference_id=fact.id,
        )
        for old_lot in lots:
            old_lot.remaining_quantity = ZERO
            old_lot.remaining_cost_basis = ZERO
            old_lot.status = "superseded"

        existing = {row.instrument_id: row for row in current}
        for holding in holdings:
            position = existing.pop(holding.instrument_id, None)
            if position is None:
                position = Position(
                    portfolio_id=account.portfolio_id,
                    account_id=account.id,
                    instrument_id=holding.instrument_id,
                    market=holding.market,
                    symbol=holding.symbol,
                )
                self.db.add(position)
            (
                position.quantity,
                position.available_quantity,
                position.average_cost,
                position.last_price,
                position.market_value,
            ) = self._position_values(holding)
            for lot in holding.lots:
                self.db.add(
                    PositionLot(
                        portfolio_id=account.portfolio_id,
                        account_id=account.id,
                        instrument_id=holding.instrument_id,
                        source_type=ORIGIN,
                        source_id=fact.id,
                        opened_at=datetime.combine(lot.opened_on, time.min, CHINA_TZ),
                        original_quantity=lot.quantity,
                        remaining_quantity=lot.quantity,
                        unit_cost=(lot.cost_basis / lot.quantity).quantize(UNIT_COST_STEP),
                        original_cost_basis=lot.cost_basis,
                        remaining_cost_basis=lot.cost_basis,
                        currency=account.currency,
                        status="open",
                        provenance={
                            "opening_version": fact.version,
                            "previous_fact_id": fact.previous_id,
                        },
                    )
                )
        for position in existing.values():
            self.db.delete(position)
