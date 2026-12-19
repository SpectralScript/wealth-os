"""年包字段映射、分钟去重和尾盘成交边界。"""

from datetime import date

import import_cn_minute_years as annual
import pytest
from replay_cn_minute_years import check_bars


def test_按表头确定收盘高低并去重():
    line = b"2023-01-03 09:31:00,sh600000,x,7.28,7.23,7.29,7.22,100,72500,0,0\n"
    raw = annual.src.HEADER + b"\n" + line * 2
    bars = annual.normalize(annual.parse(raw, "sh600000", 2023), {date(2023, 1, 3)})
    assert bars.select("open", "high", "low", "close", "volume").rows() == [
        (7.28, 7.29, 7.22, 7.23, 10000)
    ]
    with pytest.raises(ValueError, match="同分钟存在冲突"):
        annual.parse(raw + line.replace(b"7.23", b"7.24"), "sh600000", 2023)


def test_尾盘无量仅使用收盘估值():
    q = {
        "symbol": "600000.SH",
        "date": date(2025, 10, 13),
        "open": 10,
        "high": 10,
        "low": 10,
        "close": 10,
        "volume": 24500,
    }
    seq = [
        (f"{i // 60:02}:{i % 60:02}", 10, 10, 10, 10, 100)
        for i in sorted(annual.src.SESSION_MINUTES)
    ]
    seq[-1] = ("15:00", 9.99, 9.99, 9.99, 9.99, 0)
    qc = check_bars(q, seq)
    assert (
        qc["zero_close"] == 1 and qc["close_diff"] == -1 and qc["volume_diff"] == -500
    )
    assert seq[-1][-2:] == (10, 0)


def test_月包重复无量尾盘仅取日线收盘估值():
    q = {
        "symbol": "603798.SH",
        "date": date(2026, 1, 5),
        "open": 16.33,
        "high": 16.36,
        "low": 16.33,
        "close": 16.36,
        "volume": 24500,
    }
    seq = [
        (
            f"{i // 60:02}:{i % 60:02}",
            16.33,
            16.33,
            16.33,
            16.33,
            100 if i <= 897 else 0,
        )
        for i in sorted(annual.src.SESSION_MINUTES)
    ]
    with pytest.raises(ValueError):
        check_bars(q, seq[:-1] + [("15:00", 16.34, 16.34, 16.34, 16.34, 0)])
    assert check_bars(q, seq)["close_diff"] == -3
    assert seq[-1][-2:] == (16.36, 0)


def test_年包用途与禁用限制():
    with pytest.raises(PermissionError):
        annual.archive(2021, "live")
    with pytest.raises(PermissionError):
        annual.archive(2021, annual.src.PURPOSE, False)


def test_无量收盘标记仅在日量与日收盘吻合时采用():
    q = {
        "symbol": "600936.SH",
        "date": date(2021, 12, 7),
        "open": 2.61,
        "high": 2.61,
        "low": 2.60,
        "close": 2.60,
        "volume": 23800,
    }
    seq = [
        (f"{i // 60:02}:{i % 60:02}", 2.61, 2.61, 2.60, 2.61, 100 if i <= 897 else 0)
        for i in sorted(annual.src.SESSION_MINUTES)
    ]
    seq[-1] = ("15:00", 2.60, 2.60, 2.60, 2.60, 0)
    with pytest.raises(ValueError):
        check_bars(dict(q, volume=25000), seq)
    assert check_bars(q, seq)["zero_close"] == 1
    assert seq[-1][-2:] == (2.60, 0)


def test_卖出量不足跨分钟同价成交():
    from replay_cn_minute_years import finish_fill

    seq = [
        ("09:54", 1.81, 1.81, 1.81, 1.81, 5000),
        ("09:55", 1.81, 1.81, 1.81, 1.81, 27200),
    ]
    lot = {"shares": 13000, "symbol": "600653.SH"}
    assert finish_fill(seq, lot, ("09:54", 181)) == ("09:55", 181)
    assert lot["partial_shares"] == 5000
    with pytest.raises(ValueError):
        finish_fill(seq[:1], lot, ("09:54", 181))
