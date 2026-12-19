"""按实际交易日修订借还本金。保留券商原始对账、已付利息和后续逐笔还款。"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.domain.strategy_kernel import dividend_fees
from app.services.position_lots import PositionLotError

Data = dict[str, Any]


def principal(data: Data) -> Decimal:
    amount = Decimal(str(data.get("financing_amount") or 0))
    return amount if data["side"] == "buy" else -amount


def revision(old: Data, new: Data, start: date, end: date, history: list[Data]) -> Data:
    # 原借款已结清时仍需从历史合约恢复编号和到期信息，不能虚构合约。
    batch = new["replaces_trade"].rsplit(":", 1)[0]
    index = next((i for i, c in enumerate(history) if c["batch_id"] == batch), None)
    if index is None:
        raise PositionLotError("原成交缺少对应的融资对账记录。")
    source = history[index]
    prior = history[index - 1] if index else {}
    before = {v["contract_id"]: v for v in prior.get("contracts") or []}
    after = {v["contract_id"]: v for v in source.get("contracts") or []}
    loan = source.get("loan_revision", {}).get("loan")
    if not loan:
        if old["side"] == "buy":
            symbol = str(old["symbol"]).split(".")[0]
            loans = [
                v
                for k, v in after.items()
                if k not in before
                and v["opened"] == str(start)
                and v["symbol"].split(".")[0] == symbol
            ]
        else:
            # 以原还款所在批次的合约变动为准，不能把后续其他合约的还款挪给本笔。
            loans = [
                v
                for k, v in before.items()
                if Decimal(v["principal"]) > Decimal(after.get(k, {}).get("principal", "0"))
            ]
        loan = loans[0] if len(loans) == 1 else None
    return dict(
        old=str(principal(old)),
        new=str(principal(new)),
        start=str(start),
        end=str(end),
        rate=str(dividend_fees.BUDGET_ANNUAL_RATE),
        loan=loan,
    )


def revised_check(check: Data, change: Data, day: date, known: list[Data]) -> Data:
    """仅将新旧本金的差额作用于该日已有的券商快照。"""
    start, end = date.fromisoformat(change["start"]), date.fromisoformat(change["end"])
    old = Decimal(change["old"]) if day >= start else Decimal(0)
    new = Decimal(change["new"]) if day >= end else Decimal(0)
    delta = new - old
    rate = Decimal(change["rate"])

    def fee(value: Decimal, since: date) -> Decimal:
        return (value * (day - since).days * rate / 365).quantize(Decimal("0.01"), ROUND_HALF_UP)

    unpaid = Decimal(str(check.get("unpaid_interest") or 0))
    # 降低本金时利息差可能大于未付额。保留未抵扣差值供再次更正，不冲减已付现金。
    adjustment = change.get("interest_by_day", {}).get(str(day))
    difference = Decimal(adjustment) if adjustment is not None else fee(new, end) - fee(old, start)
    accrued = unpaid + Decimal(str(check.get("interest_offset", 0))) + difference
    interest = max(Decimal(0), accrued)
    balance = Decimal(str(check["debt"])) - unpaid + delta
    credit = Decimal(str(check["credit"])) - delta
    if balance < 0:
        raise PositionLotError(f"{day} 更正后还本超过未清本金，请核对还款金额。")
    if credit < 0:
        raise PositionLotError(f"{day} 更正后借款超过可融额度，请核对本金。")
    result = dict(
        check,
        debt=str(balance + interest),
        credit=str(credit),
        unpaid_interest=str(interest),
        interest_offset=str(accrued - interest),
    )
    if check.get("contracts") is None:
        return result
    items = {v["contract_id"]: dict(v) for v in check["contracts"]}
    loan = change["loan"]
    if loan and loan["opened"] > str(day):
        loan = None
    if delta > 0:
        if old < 0 and new <= 0 and not loan:
            # 少还本金时，优先恢复最近被减记的合约。
            loan = next(
                (
                    v
                    for v in reversed(known)
                    if v["opened"] <= str(day)
                    and Decimal(v["principal"])
                    > Decimal(items.get(v["contract_id"], {}).get("principal", "0"))
                ),
                None,
            )
        if loan is None:
            if len(items) == 1 and old != 0:
                loan = next(iter(items.values()))
            else:
                raise PositionLotError("无法唯一确定受影响的融资合约，请核对原成交的合约编号。")
        # 按当日已知的合约状态恢复，不让后续展期提前生效。
        loan = next((v for v in reversed(known) if v["contract_id"] == loan["contract_id"]), loan)
        item = items.setdefault(loan["contract_id"], dict(loan, principal="0"))
        item["principal"] = str(Decimal(item["principal"]) + delta)
    elif delta < 0:
        left = -delta
        for item in sorted(
            items.values(),
            key=lambda v: (
                not (loan and v["contract_id"] == loan["contract_id"]),
                v["opened"],
                v["contract_id"],
            ),
        ):
            paid = min(left, Decimal(item["principal"]))
            item["principal"] = str(Decimal(item["principal"]) - paid)
            left -= paid
            if not left:
                break
    result["contracts"] = [v for v in items.values() if Decimal(v["principal"])]
    if sum(Decimal(v["principal"]) for v in result["contracts"]) != balance:
        raise PositionLotError("更正后融资合约与未清本金不一致，请核对合约。")
    return result


def project_check(
    check: Data, day: date, changes: list[tuple[date, Data]], known: list[Data]
) -> Data:
    # 对账日已包含当次修订，只需补上之后才确认的更正。
    for until, change in changes:
        if day < until and min(change["start"], change["end"]) <= str(day):
            check = revised_check(check, change, day, known)
    return check


def correct_financing(
    checks: list[tuple[date, Data]], old: Data, new: Data, start: date, end: date, as_of: date
) -> Data:
    if not checks:
        raise PositionLotError("缺少融资对账记录，无法计算借还本金。")
    change = revision(old, new, start, end, [c for _, c in checks])
    return apply_change(checks, change, as_of)


def interest_differences(
    checks: list[tuple[date, Data]], change: Data, as_of: date
) -> dict[str, str]:
    """按相邻对账日的实际天数，对比新旧账户总本金利息，逐段取分。"""
    start, end = date.fromisoformat(change["start"]), date.fromisoformat(change["end"])
    rate = Decimal(change["rate"])
    first = min(start, end)
    points = {d: c for d, c in checks}
    revisions = [(d, c["loan_revision"]) for d, c in checks if "loan_revision" in c]
    # 旧补录在对账日前已产生借还本金，不能等到对账日才计入计息基数。
    late = [
        (date.fromisoformat(when), until, amount)
        for until, c in checks
        for when, amount in c.get("late_principal", [])
        if amount
    ]
    dates = sorted(
        {
            start,
            end,
            as_of,
            *[d for d in points if first <= d <= as_of],
            *[d for d, _, _ in late if first <= d <= as_of],
        }
    )
    total = Decimal(0)
    result = {str(first): "0"}

    def shift(c: Data, day: date) -> Decimal:
        return (Decimal(c["new"]) if c["end"] <= str(day) else Decimal(0)) - (
            Decimal(c["old"]) if c["start"] <= str(day) else Decimal(0)
        )

    base = Decimal(0)
    for d, c in points.items():
        if d < first:
            base = Decimal(str(c["debt"])) - Decimal(str(c.get("unpaid_interest", 0)))
    for d, nxt in zip(dates[:-1], dates[1:], strict=True):
        if d in points:
            c = points[d]
            base = Decimal(str(c["debt"])) - Decimal(str(c.get("unpaid_interest", 0)))
        before = base + sum(shift(c, d) for until, c in revisions if d < until)
        before += sum(amount for when, until, amount in late if when <= d < until)
        after = before + shift(change, d)
        span = (nxt - d).days
        total += (after * span * rate / 365).quantize(Decimal(".01"), ROUND_HALF_UP) - (
            before * span * rate / 365
        ).quantize(Decimal(".01"), ROUND_HALF_UP)
        result[str(nxt)] = str(total)
    return result


def apply_change(checks: list[tuple[date, Data]], change: Data, as_of: date) -> Data:
    start, end = date.fromisoformat(change["start"]), date.fromisoformat(change["end"])
    change["interest_by_day"] = interest_differences(checks, change, as_of)
    changes = [(d, c["loan_revision"]) for d, c in checks if "loan_revision" in c]
    changes.append((as_of, change))
    known: list[Data] = []
    # 后来又融资可能掩盖中途超额还款。确认前逐日核对，禁止产生无法回放的负债路径。
    for index, (day, check) in enumerate(checks):
        known.extend(check.get("contracts") or [])
        if day < min(start, end) or day >= as_of:
            continue
        if index + 1 < len(checks) and checks[index + 1][0] == day:
            continue
        project_check(check, day, changes, known)
    latest = checks[-1][1]
    base = {
        k: latest[k]
        for k in ("debt", "credit", "contracts", "unpaid_interest", "interest_offset")
        if k in latest
    }
    return dict(revised_check(base, change, as_of, known), loan_revision=change)
