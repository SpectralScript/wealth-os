from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.services.market_seed import seed_reference_markets

router = APIRouter(prefix="/dev", tags=["dev"])


class SeedMarketReferenceResponse(BaseModel):
    seeded: bool
    message: str


@router.post(
    "/seed-market-reference",
    response_model=SeedMarketReferenceResponse,
    summary="Seed market reference data",
    description=(
        "Seed baseline market, exchange, session, and rule reference data in "
        "non-production environments."
    ),
)
def seed_market_reference(
    db: Annotated[Session, Depends(get_db)],
) -> SeedMarketReferenceResponse:
    if get_settings().environment == "production":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="未找到该资源。")

    seed_reference_markets(db)
    db.commit()
    return SeedMarketReferenceResponse(seeded=True, message="市场参考数据已写入。")
