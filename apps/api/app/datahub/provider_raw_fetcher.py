from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.datahub.providers.akshare_provider import load_akshare_client
from app.datahub.providers.tushare_provider import TushareProvider
from app.datahub.raw_fetcher import (
    RawDataRequest,
    RawDataResult,
    TushareQueryClient,
    fetch_raw_data,
)
from app.datahub.registry import config_text, initialize_dynamic_provider_config
from app.models import DataProviderRecord


class ProviderRawFetcher:
    """根据控制面配置执行 provider raw 请求，不向调用方暴露凭证。"""

    def __init__(self, db: Session) -> None:
        self.db = db

    async def fetch(
        self,
        provider_code: str,
        api_name: str,
        params: dict[str, object],
        *,
        fields: list[str] | None = None,
    ) -> RawDataResult:
        provider = self.db.scalar(
            select(DataProviderRecord).where(DataProviderRecord.code == provider_code)
        )
        if provider is None:
            raise ValueError(f"数据源不存在：{provider_code}")
        if not provider.is_active:
            raise ValueError(f"数据源未启用：{provider_code}")
        request = RawDataRequest(
            provider_code=provider_code,
            api_name=api_name,
            params=params,
            fields=fields or [],
        )
        if provider_code == "tushare":
            return await fetch_raw_data(
                request,
                tushare_client=build_tushare_query_client(provider),
            )
        if provider_code == "akshare":
            return await fetch_raw_data(
                request,
                akshare_client=load_akshare_client(),
            )
        raise ValueError(f"暂不支持该 raw 数据源：{provider_code}")


def build_tushare_query_client(provider: DataProviderRecord) -> TushareQueryClient:
    settings = get_settings()
    config = initialize_dynamic_provider_config(provider.code, provider.config or {})
    provider.config = config
    token = config_text(config.get("api_token")) or settings.tushare_token
    base_url = str(config.get("base_url") or settings.tushare_base_url)
    return TushareProvider(token=token, base_url=base_url).get_pro_client()
