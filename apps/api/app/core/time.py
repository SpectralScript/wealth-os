from datetime import date, datetime
from zoneinfo import ZoneInfo

CHINA_TZ = ZoneInfo("Asia/Shanghai")


def now_china() -> datetime:
    return datetime.now(CHINA_TZ)


def today_china() -> date:
    return now_china().date()


def ensure_china_timezone(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=CHINA_TZ)
    return value.astimezone(CHINA_TZ)
