import pytest
from import_cn_minute import PURPOSE, admitted
from replay_cn_minute import evaluate


def test_禁用来源或用途不匹配拒绝():
    with pytest.raises(PermissionError):
        admitted(PURPOSE, False)
    with pytest.raises(PermissionError):
        admitted("live")


def test_触发后跳过无量和跌停分钟():
    bars = [
        ("09:31", 10, 10.2, 10, 10.1, 100),
        ("09:32", 10, 10, 10, 10, 0),
        ("09:33", 9, 9, 9, 9, 200),
        ("09:34", 9.7, 10, 9.5, 9.9, 300),
    ]
    lot = {"tracking_start": True, "peak_gain_cents": 0}
    peak, hit, fill = evaluate(bars, lot, 1000, 5, False, 900)
    assert (
        peak == 20 and hit == ("09:31", 1014, "浮盈回吐30%") and fill == ("09:34", 970)
    )


def test_买入当天不能止盈回吐且成本止损顺延():
    bars = [("09:31", 10, 11, 9.5, 10, 100), ("09:32", 10, 10, 10, 10, 100)]
    lot = {"tracking_start": None, "peak_gain_cents": 0}
    assert evaluate(bars, lot, 1000, 5, True, 900) == (
        0,
        ("09:31", 950, "成本止损"),
        None,
    )


def test_同一分钟顺序不明不可默认为高点先出现():
    bars = [("09:31", 10, 11, 9.9, 10.9, 100), ("09:32", 10.9, 11, 10.8, 10.9, 100)]
    lot = {"tracking_start": True, "peak_gain_cents": 0}
    assert evaluate(bars, lot, 1000, 5, False, 900) == (100, None, None)
    assert evaluate(bars, lot, 1000, 5, True, 900)[2] == ("09:32", 1090)


def test_收盘分钟不能回填同一分钟成交价():
    bars = [("15:00", 10, 10, 10, 10, 100)]
    lot = {"tracking_start": True, "peak_gain_cents": 100}
    assert evaluate(bars, lot, 1000, 5, False, 900)[2] is None
