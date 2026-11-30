from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.domain.market_recovery import RecoveryAssessmentRead


class RecoveryMonitorRead(BaseModel):
    status: Literal["ok", "partial", "unconfigured", "unavailable"]
    symbol: str
    name: str
    target_date: date | None = None
    coverage: Literal["all_a", "industry_members", "index_snapshots", "index_members_pending"]
    membership_as_of: date | None = None
    price_sessions: int = 0
    result: RecoveryAssessmentRead | None = None
