"""WealthQuant adapter 的平台组合根。"""

from functools import lru_cache

from app.application.quant_gateway import QuantGateway
from app.core.config import get_settings
from app.infrastructure.wealth_quant.gateway import WealthQuantGateway


@lru_cache(maxsize=1)
def get_quant_gateway() -> QuantGateway:
    settings = get_settings()
    return WealthQuantGateway(
        runtime_root=settings.wealth_quant_runtime_root,
        qlib_provider_uri=settings.wealth_quant_qlib_provider_uri,
        qlib_region=settings.wealth_quant_qlib_region,
    )
