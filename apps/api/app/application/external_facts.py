"""离线外部事实版本、真实账本复核与原子确认或冲销。"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Literal
from uuid import uuid4

from sqlalchemy import Select, select, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.application.external_fact_ledger import (
    SOURCE,
    LedgerPlan,
    apply_confirmed_shares,
    plan_bookkeeping,
    position_quantities,
    project_ledger,
    read_ledger,
    sellable_on,
)
from app.application.financing_revision import Data, apply_change, correct_financing, principal
from app.application.manual_fact_source import (
    activity_cash_delta,
    manual_activity_csv,
    manual_trade_availability,
)
from app.application.portfolio_opening import (
    ORIGIN,
    OpeningConflict,
    OpeningLedger,
    OpeningNotFound,
)
from app.core.time import CHINA_TZ, ensure_china_timezone, now_china
from app.domain.execution_identity import content_hash
from app.domain.external_facts import (
    MAX_STATEMENT_ROWS,
    PAGE_SIZE,
    FactDecision,
    FactFinding,
    FactImportDetail,
    FactImportPage,
    FactImportRead,
    FactPostingRead,
    FactRow,
    FactSource,
    LedgerImage,
    LedgerLot,
    LedgerPosition,
    ManualBalances,
    ManualFactBatch,
    StatementUpload,
)
from app.domain.strategy_kernel import dividend_fees
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    record_standard_data_import,
    require_standard_data_admission,
)
from app.models import Account, CashMovement, CorporateActionEntitlement, Trade
from app.models.external_fact import ExternalFactImport, ExternalLedgerPosting
from app.services.auth import write_audit
from app.services.broker_statement_imports import (
    BrokerStatementImportError,
    parse_manual_activity,
    parse_statement_for_reconciliation,
)
from app.services.portfolio import record_cash_movement
from app.services.position_lots import PositionLotError

ZERO = Decimal(0)


@dataclass
class StatementReview:
    period_start: date | None = None
    period_end: date | None = None
    baseline_id: str | None = None
    baseline_kind: Literal["opening", "external"] | None = None
    rows: list[FactRow] = field(default_factory=list)
    findings: list[FactFinding] = field(default_factory=list)
    before: LedgerImage | None = None
    plan: LedgerPlan | None = None

    def finding(
        self, code: str, message: str, row: int | None = None, *, warning: bool = False
    ) -> None:
        self.findings.append(
            FactFinding(
                code=code,
                severity="warning" if warning else "blocking",
                message=message,
                row_number=row,
            )
        )

    @property
    def is_blocked(self) -> bool:
        return any(finding.severity == "blocking" for finding in self.findings)

    def fingerprint(self) -> str:
        return content_hash(
            {
                "period": [
                    self.period_start.isoformat() if self.period_start else None,
                    self.period_end.isoformat() if self.period_end else None,
                ],
                "baseline_id": self.baseline_id,
                "before": self.before.model_dump(mode="json") if self.before else None,
                "rows": [row.model_dump(mode="json") for row in self.rows],
                "findings": [item.model_dump(mode="json") for item in self.findings],
            }
        )


def _normalized(row: dict[str, object]) -> dict[str, object]:
    data = row["normalized_data"]
    if not isinstance(data, dict):
        raise PositionLotError("已确认记录的标准化数据格式异常。")
    return data


def confirmed_batches(account_id: str) -> Select[tuple[ExternalFactImport]]:
    return (
        select(ExternalFactImport)
        .join(ExternalLedgerPosting, ExternalLedgerPosting.import_id == ExternalFactImport.id)
        .where(
            ExternalFactImport.account_id == account_id,
            ExternalFactImport.status == "confirmed",
            ExternalLedgerPosting.action == "confirm",
        )
        .order_by(
            ExternalFactImport.period_end.desc(),
            ExternalLedgerPosting.recorded_at.desc(),
            ExternalFactImport.id.desc(),
        )
    )


class ExternalFacts:
    def __init__(self, db: Session, owner: str, roles: frozenset[str]) -> None:
        self.db = db
        self.owner = owner
        self.opening = OpeningLedger(db, owner, roles)

    def latest_confirmed(self, account: Account) -> ExternalFactImport | None:
        return self.db.scalar(confirmed_batches(account.id).limit(1))

    def _item(self, account: Account, identity: str) -> ExternalFactImport:
        row = self.db.scalar(
            select(ExternalFactImport).where(
                ExternalFactImport.account_id == account.id, ExternalFactImport.id == identity
            )
        )
        if row is None:
            raise OpeningNotFound("未找到该账户的外部事实批次。")
        return row

    def _account(self, portfolio: str, account: str, *, write: bool = False) -> Account:
        if write:
            self.opening.require_editor()
        return self.opening.require_account(portfolio, account, lock=write)

    def list_imports(self, portfolio: str, account: str, cursor: str | None) -> FactImportPage:
        ledger = self._account(portfolio, account)
        rows = list(
            self.db.scalars(
                select(ExternalFactImport)
                .where(
                    ExternalFactImport.account_id == ledger.id,
                    ExternalFactImport.id > (cursor or ""),
                )
                .order_by(ExternalFactImport.id)
                .limit(PAGE_SIZE + 1)
            )
        )
        items = [self._summary(ledger, row) for row in rows[:PAGE_SIZE]]
        return FactImportPage(
            items=items, next_cursor=items[-1].id if len(rows) > PAGE_SIZE else None
        )

    def get(self, portfolio: str, account: str, identity: str) -> FactImportDetail:
        ledger = self._account(portfolio, account)
        return self._detail(ledger, self._item(ledger, identity))

    def _summary(self, ledger: Account, row: ExternalFactImport) -> FactImportRead:
        return FactImportRead.model_validate(
            {
                "id": row.id,
                "portfolio_id": ledger.portfolio_id,
                "account_id": ledger.id,
                "currency": row.currency,
                "source_file_name": row.source_file_name,
                "source_kind": row.source_kind,
                "source_sha256": row.source_sha256,
                "status": row.status,
                "review_version": row.review_version,
                "period_start": row.period_start,
                "period_end": row.period_end,
                "created_at": ensure_china_timezone(row.created_at),
                "row_count": len(row.rows),
                "blocking_count": sum(item["severity"] == "blocking" for item in row.findings),
                "warning_count": sum(item["severity"] == "warning" for item in row.findings),
            }
        )

    def _detail(self, ledger: Account, row: ExternalFactImport) -> FactImportDetail:
        postings = self.db.scalars(
            select(ExternalLedgerPosting)
            .where(ExternalLedgerPosting.import_id == row.id)
            .order_by(ExternalLedgerPosting.recorded_at)
        ).all()
        command = (
            ManualFactBatch.model_validate_json(row.source_text, context={"archived_source": True})
            if row.source_kind == "manual"
            else None
        )
        return FactImportDetail.model_validate(
            {
                **self._summary(ledger, row).model_dump(),
                "baseline_id": row.baseline_id,
                "baseline_kind": row.baseline_kind,
                "findings": row.findings,
                "rows": row.rows,
                "manual_balances": ManualBalances(
                    cash_balance=command.cash_balance, available_cash=command.available_cash
                )
                if command
                else None,
                "postings": [
                    FactPostingRead.model_validate(item, from_attributes=True) for item in postings
                ],
            }
        )

    def upload(self, command: StatementUpload, key: str) -> FactImportDetail:
        account = self._account(command.portfolio_id, command.account_id, write=True)
        name = PurePosixPath(command.source_file_name.replace("\\", "/")).name or "账单.csv"
        return self._record(account, key, "statement", name, command.csv_content)

    def manual(self, command: ManualFactBatch, key: str) -> FactImportDetail:
        account = self._account(command.portfolio_id, command.account_id, write=True)
        return self._record(
            account,
            key,
            "manual",
            f"手工录入 · {command.record_date}",
            command.model_dump_json(
                exclude={"broker"}
                if command.broker is None
                else {
                    "broker": {
                        k
                        for k in ("financing_limit", "contracts", "unpaid_interest")
                        if getattr(command.broker, k) is None
                    }
                }
            ),
        )

    def _record(
        self, account: Account, key: str, kind: FactSource, name: str, source: str
    ) -> FactImportDetail:
        digest = sha256(source.encode("utf-8")).hexdigest()
        lookup_key = select(ExternalFactImport).where(
            ExternalFactImport.account_id == account.id, ExternalFactImport.request_key == key
        )
        existing = self.db.scalar(lookup_key)
        if existing is not None:
            if existing.source_sha256 != digest or existing.source_kind != kind:
                raise OpeningConflict("该请求编号已用于另一份账户记录。")
            return self._detail(account, existing)
        lookup_source = select(ExternalFactImport).where(
            ExternalFactImport.account_id == account.id, ExternalFactImport.source_sha256 == digest
        )
        existing = self.db.scalar(lookup_source)
        if existing is not None:
            if existing.source_kind != kind:
                raise OpeningConflict("同一原文已登记为其他来源。")
            if existing.status == "blocked" and any(
                f.get("code") == "withdrawn" for f in existing.findings
            ):
                return self.recheck(
                    account.portfolio_id, account.id, existing.id, existing.review_version
                )
            return self._detail(account, existing)
        try:
            admission = (
                require_standard_data_admission("broker_statement_facts", db=self.db)
                if kind == "statement"
                else None
            )
        except DataSourceNotAdmittedError as error:
            raise OpeningConflict(str(error)) from error
        identity = str(uuid4())
        review = self._review(account, identity, source, manual=kind == "manual")
        insert = sqlite_insert if self.db.get_bind().dialect.name == "sqlite" else postgres_insert
        created = self.db.scalar(
            insert(ExternalFactImport)
            .values(
                id=identity,
                account_id=account.id,
                request_key=key,
                currency=account.currency,
                source_file_name=name,
                source_kind=kind,
                source_sha256=digest,
                source_text=source,
                created_at=now_china(),
                review_version=0,
                **self._review_values(review),
            )
            .on_conflict_do_nothing()
            .returning(ExternalFactImport.id)
        )
        row = self.db.scalar(lookup_key) or self.db.scalar(lookup_source)
        if row is None or row.source_sha256 != digest or row.source_kind != kind:
            raise OpeningConflict("该请求编号已用于另一份账户记录。")
        if created:
            if admission is not None:
                record_standard_data_import(self.db, admission, digest)
            self._audit(row, "imported", "已登记账户记录及其复核结果。")
        result = self._detail(account, row)
        self.db.commit()
        return result

    def withdraw(
        self, portfolio: str, account_id: str, identity: str, expected: int
    ) -> FactImportDetail:
        account = self._account(portfolio, account_id, write=True)
        row = self._item(account, identity)
        self._require_pending(row, expected)
        if row.status != "review":
            raise OpeningConflict("仅待确认的批次可撤回。")
        finding = FactFinding(
            code="withdrawn",
            severity="blocking",
            message="已撤回，未入账。需要恢复时可重新核对原始记录。",
        )
        self._claim(row, status="blocked", findings=[*row.findings, finding.model_dump()])
        self._audit(row, "withdrawn", "用户撤回待确认批次，保留原始凭据。")
        self.db.commit()
        return self._detail(account, row)

    def recheck(
        self, portfolio: str, account_id: str, identity: str, expected: int
    ) -> FactImportDetail:
        account = self._account(portfolio, account_id, write=True)
        row = self._item(account, identity)
        self._require_pending(row, expected)
        review = self._review(account, row.id, row.source_text, manual=row.source_kind == "manual")
        previous = row.findings
        self._claim(row, **self._review_values(review))
        self._audit(
            row, "rechecked", "已重核原始账单，保留上次差异。", {"previous_findings": previous}
        )
        self.db.commit()
        return self._detail(account, row)

    def confirm(
        self, portfolio: str, account_id: str, identity: str, command: FactDecision
    ) -> FactImportDetail:
        account = self._account(portfolio, account_id, write=True)
        row = self._item(account, identity)
        if row.status == "confirmed":
            return self._replay(account, row, "confirm", command)
        self._require_pending(row, command.expected_version)
        if row.status != "review":
            raise OpeningConflict("请先处理全部阻断差异，再确认入账。")
        review = self._review(account, row.id, row.source_text, manual=row.source_kind == "manual")
        if review.fingerprint() != row.review_hash:
            raise OpeningConflict("账本或复核依据已变化，请重新核对同一账单。")
        if review.is_blocked or review.before is None or review.plan is None:
            raise OpeningConflict("当前批次不能确认。")
        if review.findings and not command.acknowledge_differences:
            raise OpeningConflict("请核对差异并明确确认采用账单实际金额。")
        self._claim(row, status="confirmed")
        self._post(
            account, row, "confirm", command.reason, review.before, review.plan.after, review.plan
        )
        self._audit(row, "confirmed", "已按经复核的外部事实写入真实账本。")
        self.db.commit()
        return self._detail(account, row)

    def reverse(
        self, portfolio: str, account_id: str, identity: str, command: FactDecision
    ) -> FactImportDetail:
        account = self._account(portfolio, account_id, write=True)
        row = self._item(account, identity)
        if row.status == "reversed":
            return self._replay(account, row, "reverse", command)
        latest = self.latest_confirmed(account)
        if row.status != "confirmed" or latest is None or latest.id != row.id:
            raise OpeningConflict("只能冲销仍生效的最新确认批次。")
        if command.expected_version != row.review_version:
            raise OpeningConflict("复核版本已变化，请刷新该批次。")
        prior = self.posting(row, "confirm")
        before = read_ledger(self.db, account)
        if before != LedgerImage.model_validate(prior.after) or self.has_untracked_movements(
            account
        ):
            raise OpeningConflict("确认后的账本已发生变化，须先核对后续事实。")
        self._claim(row, status="reversed")
        self._post(
            account,
            row,
            "reverse",
            command.reason,
            before,
            LedgerImage.model_validate(prior.before),
            reverses_id=prior.id,
        )
        self._audit(row, "reversed", "已追加冲销回执，保留原账单和确认记录。")
        self.db.commit()
        return self._detail(account, row)

    def _claim(self, row: ExternalFactImport, **values: object) -> None:
        claimed = self.db.scalar(
            update(ExternalFactImport)
            .where(
                ExternalFactImport.id == row.id,
                ExternalFactImport.review_version == row.review_version,
                ExternalFactImport.status == row.status,
            )
            .values(**values, review_version=row.review_version + 1)
            .returning(ExternalFactImport.id)
        )
        if claimed is None:
            raise OpeningConflict("复核版本已变化，请刷新该批次。")
        self.db.refresh(row)

    def _require_pending(self, row: ExternalFactImport, expected: int) -> None:
        if row.status not in {"blocked", "review"}:
            raise OpeningConflict("该批次已处置。")
        if row.review_version != expected:
            raise OpeningConflict("复核版本已变化，请刷新该批次。")

    def posting(self, row: ExternalFactImport, action: str) -> ExternalLedgerPosting:
        return self.db.scalars(
            select(ExternalLedgerPosting).where(
                ExternalLedgerPosting.import_id == row.id, ExternalLedgerPosting.action == action
            )
        ).one()

    def _replay(
        self, account: Account, row: ExternalFactImport, action: str, command: FactDecision
    ) -> FactImportDetail:
        if self.posting(row, action).reason != command.reason:
            raise OpeningConflict("该批次已按另一处置理由保存。")
        return self._detail(account, row)

    def _post(
        self,
        account: Account,
        row: ExternalFactImport,
        action: Literal["confirm", "reverse"],
        reason: str,
        before: LedgerImage,
        after: LedgerImage,
        plan: LedgerPlan | None = None,
        *,
        reverses_id: str | None = None,
    ) -> None:
        if row.period_end is None:
            raise OpeningConflict("缺少经过核对的账单日期。")
        at = now_china()
        identity = str(uuid4())
        cash_delta = after.cash_balance - before.cash_balance
        available_delta = after.available_cash - before.available_cash
        self.db.add(
            ExternalLedgerPosting(
                id=identity,
                import_id=row.id,
                action=action,
                reverses_id=reverses_id,
                reason=reason,
                recorded_at=at,
                recorded_by=self.owner,
                currency=account.currency,
                cash_delta=cash_delta,
                available_cash_delta=available_delta,
                before=before.model_dump(mode="json"),
                after=after.model_dump(mode="json"),
                allocations=plan.allocations if plan else [],
            )
        )
        record_cash_movement(
            self.db,
            account=account,
            currency=account.currency,
            movement_date=row.period_end,
            occurred_at=datetime.combine(row.period_end, time.max, CHINA_TZ),
            amount=cash_delta,
            available_delta=available_delta,
            movement_type="external_statement"
            if action == "confirm"
            else "external_statement_reversal",
            reference_type=SOURCE,
            reference_id=identity,
        )
        project_ledger(
            self.db,
            account,
            before,
            after,
            origin_id=row.id,
            bought=plan.bought if plan else [],
            reverse=action == "reverse",
        )

    def _audit(
        self,
        row: ExternalFactImport,
        action: str,
        message: str,
        extra: dict[str, object] | None = None,
    ) -> None:
        write_audit(
            self.db,
            f"external_fact.{action}",
            "external_fact_import",
            message,
            self.owner,
            row.id,
            {
                **(extra or {}),
                "account_id": row.account_id,
                "review_version": row.review_version,
            },
        )

    @staticmethod
    def _review_values(review: StatementReview) -> dict[str, object]:
        return {
            "status": "blocked" if review.is_blocked else "review",
            "period_start": review.period_start,
            "period_end": review.period_end,
            "baseline_id": review.baseline_id,
            "baseline_kind": review.baseline_kind,
            "review_hash": review.fingerprint(),
            "rows": [item.model_dump(mode="json") for item in review.rows],
            "findings": [item.model_dump(mode="json") for item in review.findings],
        }

    def has_untracked_movements(self, account: Account) -> bool:
        outside = self.db.scalar(
            select(CashMovement.id)
            .where(
                CashMovement.account_id == account.id,
                CashMovement.reference_type.is_distinct_from(SOURCE),
                CashMovement.reference_type.is_distinct_from(ORIGIN),
            )
            .limit(1)
        )
        trade = self.db.scalar(select(Trade.id).where(Trade.account_id == account.id).limit(1))
        return outside is not None or trade is not None

    def _review(
        self, account: Account, identity: str, text: str, *, manual: bool = False
    ) -> StatementReview:
        review = StatementReview()
        portfolio = account.portfolio
        if account.currency != portfolio.base_currency:
            review.finding("currency_scope", "本轮对账支持账户原币与组合基准币种一致的账单。")
            return review
        if manual:
            try:
                command = ManualFactBatch.model_validate_json(text)
            except ValueError:
                review.finding(
                    "manual_contract", "旧流水不符合当前录入规则，请按实际成交逐笔重新录入。"
                )
                return review
            return self._review_manual(account, identity, command, review)
        try:
            parsed = parse_statement_for_reconciliation(
                self.db,
                account=account,
                portfolio=portfolio,
                csv_content=text.lstrip("\ufeff"),
                max_rows=MAX_STATEMENT_ROWS,
            )
        except BrokerStatementImportError as error:
            review.finding("statement_structure", str(error))
            return review
        except ArithmeticError:
            review.finding("statement_number", "账单含超出支持范围的数值，请核对金额及数量。")
            return review
        review.period_start, review.period_end = parsed["period_start"], parsed["period_end"]
        review.rows = [
            FactRow.model_validate(
                {k: v for k, v in row.items() if k not in {"raw_data", "findings"}}
            )
            for row in parsed["entries"]
        ]
        review.findings = [FactFinding.model_validate(item) for item in parsed["findings"]]
        if review.is_blocked:
            return review
        if (
            len({row.record_date for row in review.rows}) != 2
            or review.period_end > now_china().date()
        ):
            review.finding("statement_period", "请提供已结束的首尾两个账本时点。")
            return review
        if portfolio.status != "active" or self.has_untracked_movements(account):
            review.finding(
                "ledger_outside_scope", "账户存在其他来源的后续事实或组合未生效，请先核对账本。"
            )
            return review
        try:
            self._match_and_plan(account, identity, review)
        except PositionLotError as error:
            review.finding("lot_or_cost_mismatch", str(error))
        return review

    def _baseline(self, account: Account, review: StatementReview) -> date | None:
        latest = self.latest_confirmed(account)
        if latest:
            review.baseline_id, review.baseline_kind, baseline_date = (
                latest.id,
                "external",
                latest.period_end,
            )
        else:
            opening = self.opening.latest_fact(account.id)
            if opening is None:
                review.finding("opening_missing", "请先确认该账户的期初事实。")
                return None
            review.baseline_id, review.baseline_kind, baseline_date = (
                opening.id,
                "opening",
                opening.effective_on,
            )
        return baseline_date

    def _review_manual(
        self, account: Account, identity: str, command: ManualFactBatch, review: StatementReview
    ) -> StatementReview:
        review.period_start = self._baseline(account, review)
        review.period_end = command.record_date
        if review.period_start is None:
            return review
        check = command.broker
        if check and (
            account.currency != "CNY"
            or check.baseline
            != (review.baseline_id if review.baseline_kind == "external" else None)
        ):
            review.finding("broker_baseline", "仅支持人民币账户，账本变动后请刷新再核对。")
        prior = (
            list(self.db.scalars(confirmed_batches(account.id))) if command.replaces_trade else []
        )
        loan_fix = bool(
            command.replaces_trade
            and (
                any(getattr(e, "financing_amount", None) for e in command.entries)
                or any(
                    principal(_normalized(r))
                    for b in prior
                    for r in b.rows
                    if r["record_type"] == "trade"
                    and f"{b.id}:{r['row_number']}" == command.replaces_trade
                )
            )
        )
        if check and not review.is_blocked and not loan_fix:
            previous_check = next(
                (
                    _normalized(r)
                    for b in self.db.scalars(confirmed_batches(account.id))
                    for r in b.rows
                    if r["record_type"] == "broker_check"
                ),
                {},
            )
            contracts = previous_check.get("contracts") or []
            if not isinstance(contracts, list):
                review.finding("loan_revision", "已确认的融资合约格式异常，请先核对原账单。")
                return review
            old = {v["contract_id"]: v for v in contracts}
            for contract in check.contracts or []:
                if contract.opened > command.record_date and (
                    contract.opened > review.period_start
                    or old.get(contract.contract_id, {}).get("opened") != str(contract.opened)
                ):
                    review.finding("loan_revision", "补录只能沿用账本中已经确认的后续融资合约。")
                    return review
            if old or (
                previous_check
                and not Decimal(str(previous_check["debt"]))
                and check.contracts is not None
            ):
                current = check.contracts or []
                new = {v.contract_id: v for v in current}
                previous = sum(Decimal(str(v["principal"])) for v in old.values())
                remaining = sum(v.principal for v in current)
                additions = sum(v.principal for v in current if v.contract_id not in old)
                if (
                    remaining != previous + check.borrowed - check.repaid
                    or additions > check.borrowed
                ):
                    review.finding(
                        "loan_balance", "合约本金变动与本批借还不符，请逐笔核对未清合约。"
                    )
                for key, v in new.items():
                    if key not in old:
                        continue
                    prev = old[key]
                    if (
                        str(v.opened) != prev["opened"]
                        or v.symbol != prev["symbol"]
                        or v.principal > Decimal(str(prev["principal"]))
                        or str(v.maturity) != prev["maturity"]
                        and (v.status != "extended" or str(v.maturity) < prev["maturity"])
                    ):
                        review.finding(
                            "loan_revision",
                            "合约不能修改买入信息或增加本金，延后到期须已获券商确认。",
                        )
                        break
        # 补录按真实成交日校验，追加至当前账本，不能让最新确认日期倒退。
        append = bool(check and command.record_date <= review.period_start)
        if command.record_date > now_china().date() or (
            not append and command.record_date <= review.period_start
        ):
            review.finding(
                "manual_date",
                "录入日期须晚于当前账本日期且不晚于今天。往期成交请通过实盘跟踪补录。",
            )
        if append and command.record_date < review.period_start:
            if not command.entries or any(
                entry.kind not in {"trade", "cash_flow"} for entry in command.entries
            ):
                review.finding(
                    "broker_period",
                    "往期只支持补录买卖成交和出入金，其他流水请按确认顺序冲销后重录。",
                )
            review.period_end = review.period_start
        if append and command.entries:
            opening = self.opening.latest_fact(account.id)
            if not opening or command.record_date <= opening.effective_on:
                review.finding("broker_period", "期初已覆盖该日，请核对原始持仓。")
        if account.portfolio.status != "active" or self.has_untracked_movements(account):
            review.finding(
                "ledger_outside_scope", "账户存在其他来源的后续事实或组合未生效，请先核对账本。"
            )
        if review.is_blocked:
            return review
        try:
            replaced = None
            if command.entries:
                parsed = parse_manual_activity(
                    self.db,
                    account=account,
                    csv_content=manual_activity_csv(command, account.currency),
                    max_rows=MAX_STATEMENT_ROWS,
                )
                review.rows = [
                    FactRow.model_validate(
                        {k: v for k, v in row.items() if k not in {"raw_data", "findings"}}
                    )
                    for row in parsed["entries"]
                ]
                review.findings = [FactFinding.model_validate(item) for item in parsed["findings"]]
                if review.is_blocked:
                    return review
                if any(
                    r.record_type == "trade"
                    and datetime.fromisoformat(str(r.normalized_data["traded_at"])) > now_china()
                    for r in review.rows
                ):
                    review.finding("broker_time", "成交时间不能晚于当前北京时间。")
                    return review
                if any(
                    entry.kind == "cash_flow"
                    and (
                        entry.occurred_at > now_china()
                        or entry.occurred_at.astimezone(CHINA_TZ).date() != command.record_date
                    )
                    for entry in command.entries
                ):
                    review.finding("broker_time", "到账时间须在记账当日，且不能晚于当前北京时间。")
                    return review
                manual_trade_availability(command, review.rows)
                if append or command.replaces_trade:
                    prior = prior or list(self.db.scalars(confirmed_batches(account.id)))
                    replaced = self._check_late_trades(prior, command, review)
                if review.is_blocked:
                    return review
                self._match_events(account, review.rows, review, allow_unmatched_dividend=True)
                if review.is_blocked:
                    return review
            before = read_ledger(self.db, account)
            expected = before.cash_balance + activity_cash_delta(review.rows)
            if replaced:
                expected -= activity_cash_delta([replaced])
            revised = None
            checks: list[tuple[date, Data]] = []
            if check and (
                loan_fix
                or (command.record_date < review.period_end and (check.borrowed or check.repaid))
            ):
                checks = [
                    (
                        b.period_end,
                        {
                            **_normalized(r),
                            "batch_id": b.id,
                            "late_principal": [
                                (str(t["record_date"]), principal(_normalized(t)))
                                for t in b.rows
                                if t["record_type"] == "trade"
                                and str(t["record_date"]) < str(b.period_end)
                                and not _normalized(t).get("replaces_trade")
                                and not _normalized(t).get("projected_loan")
                            ],
                        },
                    )
                    for b in reversed(prior)
                    for r in b.rows
                    if r["record_type"] == "broker_check" and b.period_end
                ]
            if loan_fix and replaced and check:
                original = replaced.normalized_data
                updated = review.rows[0].normalized_data
                if updated.get("financing_amount") is None:
                    raise PositionLotError("请明确更正后的借还本金，现金成交请填写零。")
                expected -= principal(original)
                if check.interest_paid or check.financing_limit is not None or check.sellable:
                    raise PositionLotError("更正成交时不能同时更改利息支付、融资上限或可卖数量。")
                revised = correct_financing(
                    checks,
                    original,
                    updated,
                    replaced.record_date,
                    command.record_date,
                    review.period_end,
                )
                review.finding(
                    "loan_revision",
                    f"更正后融资负债 {revised['debt']} 元，"
                    f"未付利息估算 {revised['unpaid_interest']} 元，"
                    f"券商剩余可融额度 {revised['credit']} 元。已付利息保持不变。",
                    warning=True,
                )
            if (
                check
                and not replaced
                and command.record_date < review.period_end
                and check.contracts is not None
                and bool(check.borrowed) != bool(check.repaid)
                and not check.interest_paid
                and checks
                and checks[-1][1].get("contracts") is not None
            ):
                added = [v for v in check.contracts if v.contract_id not in old]
                if not check.borrowed or (
                    len(added) == 1
                    and added[0].opened == command.record_date
                    and added[0].principal == check.borrowed
                ):
                    loan = added[0].model_dump(mode="json") if added else None
                    change = dict(
                        old="0",
                        new=str(check.borrowed - check.repaid),
                        start=str(command.record_date),
                        end=str(command.record_date),
                        loan=loan,
                        rate=str(dividend_fees.BUDGET_ANNUAL_RATE),
                    )
                    revised = apply_change(checks, change, review.period_end)
                    if {
                        v["contract_id"]: Decimal(v["principal"]) for v in revised["contracts"]
                    } != {v.contract_id: v.principal for v in check.contracts}:
                        raise PositionLotError(
                            "补录还款与历史合约的本金分配不一致，请核对还款合约。"
                        )
                    review.finding(
                        "loan_revision",
                        f"补录后融资负债 {revised['debt']} 元，"
                        f"未付利息估算 {revised['unpaid_interest']} 元，"
                        f"剩余可融额度 {revised['credit']} 元。",
                        warning=True,
                    )
                    for row in review.rows:
                        if row.record_type == "trade" and principal(row.normalized_data):
                            row.normalized_data["projected_loan"] = True
            if check:
                expected += check.borrowed - check.repaid - check.interest_paid
                if check.cash_adjustment:
                    if expected < 0:
                        review.finding(
                            "manual_cash_mismatch", "流水导致现金不足，请先核对资金来源及成交费用。"
                        )
                        return review
                    review.finding(
                        "cash_adjustment",
                        f"流水余额 {expected} 元，券商余额 {command.cash_balance} 元，"
                        f"现金对账差额 {check.cash_adjustment:+} 元将计入账户损益。"
                        f"差额原因是{check.adjustment_reason}。",
                        warning=True,
                    )
                    expected += check.cash_adjustment
            if command.cash_balance != expected or command.available_cash > command.cash_balance:
                review.finding(
                    "manual_cash_mismatch",
                    f"按逐笔流水计算的现金余额为 {expected} {account.currency}。"
                    "请核对实际现金余额、可用现金、融资收支及费用。",
                )
                return review
            review.before = before
            working = before.model_copy(deep=True)
            changes = apply_confirmed_shares(self.db, working, review.rows)
            trades = [row for row in review.rows if row.record_type == "trade"]
            origins = self._replay_trades(working, prior, trades, replaced)
            review.plan = plan_bookkeeping(
                working,
                identity=identity,
                cash_balance=command.cash_balance,
                available_cash=command.available_cash,
                trades=trades,
                origins=origins,
            )
            review.plan.allocations.extend(changes)
            automatic = [
                t for t in trades if id(t) not in origins and t.normalized_data.get("auto_sellable")
            ]
            if automatic:
                available = sellable_on(review.plan.after, review.period_end)
                holdings_by_id = {p.instrument_id: p for p in review.plan.after.positions}
                for trade in automatic:
                    data = trade.normalized_data
                    instrument = str(data["instrument_id"])
                    sellable = available.get(instrument, Decimal(0))
                    data["available_quantity"] = str(sellable)
                    if instrument in holdings_by_id:
                        holdings_by_id[instrument].available_quantity = sellable
            if check:
                holdings = {p.symbol: p for p in review.plan.after.positions}
                for symbol, qty in check.sellable.items():
                    if symbol not in holdings or qty > holdings[symbol].quantity:
                        review.finding(
                            "broker_quantity",
                            f"{symbol} 可卖数量超过实际持仓或持仓不存在，请核对成交。",
                        )
                        return review
                    holdings[symbol].available_quantity = Decimal(qty)
                data = {
                    **check.model_dump(mode="json", exclude_none=True),
                    "currency": account.currency,
                }
                if revised is not None and replaced:
                    for key in ("contracts", "unpaid_interest", "debt", "credit"):
                        data.pop(key, None)
                if revised is not None:
                    data.update(revised)
                review.rows.append(
                    FactRow(
                        row_number=len(review.rows) + 2,
                        record_type="broker_check",
                        record_date=command.record_date,
                        source_row_hash=content_hash(data),
                        normalized_data=data,
                    )
                )
        except (BrokerStatementImportError, PositionLotError) as error:
            review.finding("manual_activity", str(error))
        except ArithmeticError:
            review.finding("manual_number", "录入含超出支持范围的数值，请核对金额及数量。")
        return review

    def _check_late_trades(
        self, prior: list[ExternalFactImport], command: ManualFactBatch, review: StatementReview
    ) -> FactRow | None:
        ref = command.replaces_trade
        replaced = None
        boundary = command.record_date
        if ref:
            replaced = next(
                (
                    FactRow.model_validate(r)
                    for b in prior
                    if b.source_kind == "manual"
                    for r in b.rows
                    if r["record_type"] == "trade" and f"{b.id}:{r['row_number']}" == ref
                ),
                None,
            )
            if not replaced or any(
                _normalized(r).get("replaces_trade") == ref for b in prior for r in b.rows
            ):
                review.finding("broker_revision", "原成交不存在或已被更正，请刷新后选择当前记录。")
                return None
            old = replaced.normalized_data
            new = review.rows[0].normalized_data
            if old["instrument_id"] != new["instrument_id"]:
                review.finding("broker_revision", "更正不能变更成交证券。")
                return None
            boundary = min(boundary, replaced.record_date)
            new["replaces_trade"] = ref
            review.finding(
                "broker_revision",
                f"将替换 {replaced.record_date} 成交 {old['external_id']}"
                f"（{old['quantity']} 股 / 份，单价 {old['price']}，费用 {old['fee']}）"
                "，并重算后续成本。",
                warning=True,
            )
        if review.period_start is None or any(
            b.source_kind != "manual" and b.period_end is None for b in prior
        ):
            review.finding("broker_period", "账单日期不完整，请先核对账单期间。")
            return None
        if any(
            b.source_kind != "manual" and b.period_end is not None and b.period_end >= boundary
            for b in prior
        ):
            review.finding("broker_period", "已有整日券商账单覆盖该日或后续日期，请先复核原账单。")
        if boundary < review.period_start:
            review.finding(
                "late_trade",
                "已按实际发生时间补录。请按当前券商账户核对余额及负债，确认后按最新账本重算。",
                warning=True,
            )
        return replaced

    def _replay_trades(
        self,
        working: LedgerImage,
        prior: list[ExternalFactImport],
        trades: list[FactRow],
        replaced: FactRow | None,
    ) -> dict[int, str]:
        if not prior or not trades:
            return {}
        history = []
        for batch in prior:
            if batch.source_kind != "manual":
                break
            history.append(batch)
        superseded = {_normalized(r).get("replaces_trade") for b in history for r in b.rows}
        superseded.update(t.normalized_data.get("replaces_trade") for t in trades)
        past = [
            (b, FactRow.model_validate(r))
            for b in reversed(history)
            for r in b.rows
            if r["record_type"] == "trade" and f"{b.id}:{r['row_number']}" not in superseded
        ]
        # 仅重建成交顺序发生变化的证券，沿用原买入批次标识与原始凭据。
        affected = {
            t.normalized_data["instrument_id"]
            for t in trades
            if replaced
            or any(
                r.normalized_data["instrument_id"] == t.normalized_data["instrument_id"]
                and datetime.fromisoformat(str(r.normalized_data["traded_at"]))
                > datetime.fromisoformat(str(t.normalized_data["traded_at"]))
                for _, r in past
            )
        }
        if not affected:
            return {}
        if any(
            r["record_type"] == "corporate_action"
            and _normalized(r).get("instrument_id") in affected
            and Decimal(str(_normalized(r).get("actual_share_quantity") or 0))
            for b in history
            for r in b.rows
        ):
            raise PositionLotError("该证券涉及送转股，请核对权益后按批次冲销重录。")
        if not replaced and any(
            t.normalized_data["instrument_id"] in affected
            and not t.normalized_data.get("projected_loan")
            and Decimal(str(t.normalized_data.get("financing_amount") or 0))
            for t in trades
        ):
            raise PositionLotError("融资借还涉及更晚成交，请按合约顺序冲销后重录。")
        original = LedgerImage.model_validate(self.posting(history[-1], "confirm").before)

        def restore[T: (LedgerPosition, LedgerLot)](current: list[T], start: list[T]) -> None:
            current[:] = [p for p in current if p.instrument_id not in affected] + [
                p for p in start if p.instrument_id in affected
            ]

        restore(working.positions, original.positions)
        restore(working.lots, original.lots)
        available = {
            t.normalized_data["instrument_id"]: t.normalized_data["available_quantity"]
            for t in trades
        }
        origins = {}
        replay = []
        for batch, row in past:
            instrument = row.normalized_data["instrument_id"]
            if instrument in affected:
                row.normalized_data["available_quantity"] = available[instrument]
                origins[id(row)] = batch.id
                replay.append(row)
        trades[:0] = replay
        return origins

    def _match_and_plan(self, account: Account, identity: str, review: StatementReview) -> None:
        baseline_date = self._baseline(account, review)
        if baseline_date is None:
            return
        first = [row for row in review.rows if row.record_date == review.period_start]
        last = [row for row in review.rows if row.record_date == review.period_end]
        self._match_events(account, last, review)
        if review.period_start != baseline_date or any(
            row.record_type not in {"balance", "position"} for row in first
        ):
            review.finding(
                "baseline_date_mismatch", "首日须与当前已确认账本时点一致，并仅提供余额与完整持仓。"
            )
        if review.is_blocked:
            return
        before = read_ledger(self.db, account)
        initial_cash, initial_available, initial_positions = self._snapshot(first, before)
        first_quantities = {
            row.instrument_id: (row.quantity, row.available_quantity) for row in initial_positions
        }
        if (initial_cash, initial_available) != (
            before.cash_balance,
            before.available_cash,
        ) or first_quantities != position_quantities(before):
            review.finding(
                "baseline_values_mismatch", "首日现金、可用量或持仓数量与当前已确认账本不一致。"
            )
            return
        cash, available, closing = self._snapshot(last, before)
        review.before = before
        review.plan = plan_bookkeeping(
            before,
            identity=identity,
            cash_balance=cash,
            available_cash=available,
            closing=closing,
            trades=[row for row in last if row.record_type == "trade"],
        )

    @staticmethod
    def _snapshot(
        rows: list[FactRow], current: LedgerImage
    ) -> tuple[Decimal, Decimal, list[LedgerPosition]]:
        cash = next(item.normalized_data for item in rows if item.record_type == "balance")
        balance = Decimal(str(cash["cash_balance"]))
        available = Decimal(str(cash["available_cash"]))
        if balance > 10**12 or available > 10**12:
            raise PositionLotError("账单现金金额超出支持范围。")
        industry = {item.instrument_id: item.industry for item in current.positions}
        positions = []
        for entry in rows:
            if (
                entry.record_type != "position"
                or Decimal(str(entry.normalized_data["quantity"])) == ZERO
            ):
                continue
            required = {
                key: value
                for key, value in entry.normalized_data.items()
                if key in LedgerPosition.model_fields
            }
            row = LedgerPosition.model_validate(
                {**required, "industry": industry.get(str(required["instrument_id"]))}
            )
            if row.quantity > 10**8 or row.average_cost > 10**12 or row.last_price > 10**10:
                raise PositionLotError("账单持仓数量、成本或参考价超出支持范围。")
            positions.append(row)
        return balance, available, positions

    def _match_events(
        self,
        account: Account,
        rows: list[FactRow],
        review: StatementReview,
        *,
        allow_unmatched_dividend: bool = False,
    ) -> None:
        past = self.db.execute(
            confirmed_batches(account.id).with_only_columns(
                ExternalFactImport.id, ExternalFactImport.rows, maintain_column_froms=True
            )
        ).all()
        excluded = {
            row["normalized_data"].get("replaces_trade") for batch in past for row in batch.rows
        }
        excluded.update(row.normalized_data.get("replaces_trade") for row in rows)
        used = {
            key
            for batch in past
            for row in batch.rows
            if f"{batch.id}:{row['row_number']}" not in excluded
            for key in self._event_keys(FactRow.model_validate(row))
        }
        in_batch: set[tuple[str, str]] = set()
        for row in rows:
            keys = set(self._event_keys(row))
            duplicates = keys & used
            if duplicates:
                review.finding(
                    "event_duplicate", "外部流水或公司行动已在有效批次确认。", row.row_number
                )
            if keys & in_batch:
                review.finding(
                    "event_duplicate_in_statement", "同一结算事实在账单重复出现。", row.row_number
                )
            in_batch.update(keys)
            if row.record_type == "corporate_action" and (
                not allow_unmatched_dividend or row.normalized_data.get("matched_entitlement_id")
            ):
                self._match_dividend(account, row, review, manual=allow_unmatched_dividend)

    @staticmethod
    def _event_keys(row: FactRow) -> Iterable[tuple[str, str]]:
        data = row.normalized_data
        if data.get("external_id"):
            yield row.record_type, str(data["external_id"])
        if data.get("matched_entitlement_id"):
            yield "entitlement", str(data["matched_entitlement_id"])

    def _match_dividend(
        self, account: Account, row: FactRow, review: StatementReview, *, manual: bool
    ) -> None:
        data = row.normalized_data
        entitlement = self.db.get(
            CorporateActionEntitlement, str(data.get("matched_entitlement_id"))
        )
        if manual and data["corporate_action_type"] == "cash_and_stock_dividend":
            if (
                not entitlement
                or entitlement.account_id != account.id
                or entitlement.instrument_id != data["instrument_id"]
                or entitlement.execution_mode != "broker_expected"
                or entitlement.currency != account.currency
                or entitlement.action_type != "cash_and_stock_dividend"
                or entitlement.payable_date != row.record_date
                or entitlement.share_delivery_date != row.record_date
                or entitlement.gross_cash_amount != Decimal(str(data["actual_gross_cash"]))
                or entitlement.estimated_tax_amount != Decimal(str(data["actual_tax"]))
                or entitlement.share_quantity != Decimal(str(data["actual_share_quantity"]))
                or not entitlement.evidence.get("ledger_snapshot_id")
            ):
                review.finding(
                    "share_difference",
                    "送转权益、金额、股数或日期不一致，暂停入账。",
                    row.row_number,
                )
                return
            data.update(
                share_snapshot=entitlement.evidence["ledger_snapshot_id"],
                share_account=account.id,
                share_basis=str(entitlement.quantity_basis),
            )
            return
        if (
            entitlement is None
            or entitlement.account_id != account.id
            or entitlement.currency != account.currency
            or data["corporate_action_type"] != "cash_dividend"
            or entitlement.action_type != "cash_dividend"
            or Decimal(str(data["actual_share_quantity"])) != ZERO
            or Decimal(str(data["actual_cash_in_lieu"])) != ZERO
        ):
            review.finding(
                "corporate_action_scope", "确认仅支持已匹配账户权益的纯现金股息。", row.row_number
            )
            return
        expected = {
            "gross": str(entitlement.gross_cash_amount),
            "tax": str(entitlement.estimated_tax_amount),
            "payable_date": entitlement.payable_date.isoformat()
            if entitlement.payable_date
            else None,
        }
        data["expected_entitlement"] = expected
        if (
            entitlement.gross_cash_amount != Decimal(str(data["actual_gross_cash"]))
            or entitlement.estimated_tax_amount != Decimal(str(data["actual_tax"]))
            or (
                entitlement.payable_date is not None and entitlement.payable_date != row.record_date
            )
        ):
            review.finding(
                "corporate_action_difference",
                "账单股息金额、税额或日期与匹配权益有差异，请核对实际凭据后说明理由。",
                row.row_number,
                warning=True,
            )
