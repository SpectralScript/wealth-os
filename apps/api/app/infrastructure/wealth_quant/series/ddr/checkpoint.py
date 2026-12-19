"""R1 日终续算。仅保存下一次撮合及决策需要的状态，交易流水由调用端单独保存。"""

import json
from dataclasses import asdict
from hashlib import sha256
from typing import Any

import numpy as np

from app.domain.strategy_kernel import ddr
from app.infrastructure.wealth_quant.series.ddr.r1_replay import R1Replay

SCALARS = (
    "cash",
    "nav",
    "peak",
    "inventory",
    "receivable",
    "weight",
    "seq",
    "trend",
    "fund_value",
    "fees",
    "dropped",
    "starts",
    "factors",
)


def scalar(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    raise TypeError("不支持的日终字段")


def mapping(account: R1Replay) -> list[list[Any]]:
    ids = {p.symbol for p in account.stock.values()} | {
        o.symbol for o in account.pending if o.slot >= 0
    }
    return [[i, account.d["names"][i]] for i in sorted(ids)]


def freeze(account: R1Replay, t: int) -> bytes:
    days = account.state["days"]
    if not days or days[-1]["day"] != account.d["dates"][t]:
        raise ValueError("必须先生成当日计划")
    # 保留完整的最后一天以及 60 日风险窗口，五日轮换不能随进程重启归零。
    length = 60 + len(days) % 5
    history = [dict(ddr=dict(returns=x["ddr"]["returns"]), signals=[]) for x in days[-length:-1]]
    state = dict(account.state, days=[*history, days[-1]])
    snapshot = dict(
        version=2,
        symbols=mapping(account),
        code=account.strategy,
        limit=account.limit,
        day=days[-1]["day"],
        next=account.d["dates"][t + 1],
        step=t,
        source=account.d["version"],
        state=state,
        stock=[(k, asdict(v)) for k, v in account.stock.items()],
        pay=list(account.pay.items()),
        pending=[asdict(o) for o in account.pending],
        legs=account.legs[-length:],
        values={k: getattr(account, k) for k in SCALARS},
    )
    raw = json.dumps(snapshot, default=scalar, allow_nan=False, separators=(",", ":")).encode()
    return sha256(raw).digest() + raw


def restore(data: ddr.Row, code: str, t: int, payload: bytes) -> R1Replay:
    raw = payload[32:]
    if sha256(raw).digest() != payload[:32]:
        raise ValueError("日终快照校验失败")
    x = json.loads(raw)
    if (
        t < 1
        or x["version"] != 2
        or x["code"] != code
        or x["step"] != t - 1
        or x["source"] != data["version"]
        or [x["day"], x["next"]] != data["dates"][t - 1 : t + 1]
    ):
        raise ValueError("接续日期、版本或策略不匹配")
    a = R1Replay(data, code, 1, x.get("limit", 0))
    for k in SCALARS:
        setattr(a, k, x["values"][k])
    a.stock = {k: ddr.Position(**v) for k, v in x["stock"]}
    a.pay = dict(x["pay"])
    a.pending = [ddr.Order(**v) for v in x["pending"]]
    if mapping(a) != x["symbols"]:
        raise ValueError("持仓或待成交标的编号已变更")
    a.legs = x["legs"]
    a.state = x["state"]
    if abs(sum(a.pay.values()) - a.receivable) > 1e-5 or a.cash < -1e-5:
        raise ValueError("日终资金与应收不符")
    return a
