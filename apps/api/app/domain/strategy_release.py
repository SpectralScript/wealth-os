"""WealthOS 只登记已上架版本。清单顺序决定展示顺序。"""

DIVIDEND_SERIES = "红利股债配置"
FORMAL_NAMES = {
    "DIV-P16-M": (DIVIDEND_SERIES, "月榜前16"),
    "DIV-P12-M": (DIVIDEND_SERIES, "月榜前12"),
    "DIV-G4-C": (DIVIDEND_SERIES, "五股核心复选"),
    "DIV-G4-HF": (DIVIDEND_SERIES, "常入榜股融资"),
    "DIV-G4-J40": (DIVIDEND_SERIES, "续持限仓融资"),
}

PUBLISHED_CODES = frozenset(FORMAL_NAMES)

if len(set(FORMAL_NAMES.values())) != len(FORMAL_NAMES) or any(
    not series.strip() or not title.strip() for series, title in FORMAL_NAMES.values()
):
    raise ValueError("同系列正式名称必须唯一，系列和名称均不能为空")
