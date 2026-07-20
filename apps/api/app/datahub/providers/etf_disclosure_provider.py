from __future__ import annotations

from app.core.time import now_china
from app.datahub.providers.common import ProviderHealth


class OfficialEtfDisclosureProvider:
    provider_code = "official_etf_disclosure"
    provider_type = "official_disclosure"
    supported_datasets = {"global_etf_holding_snapshots"}

    async def health_check(self) -> ProviderHealth:
        return ProviderHealth(
            provider_code=self.provider_code,
            status="OK",
            message="ETF 正式披露受控导入入口可用。",
            checked_at=now_china(),
            details={
                "provider_type": self.provider_type,
                "probe_mode": "local_contract_validation",
                "network_probe_performed": False,
                "ingestion_mode": "reviewed_import",
                "source_types": [
                    "daily_portfolio_holdings",
                    "periodic_portfolio_report",
                    "creation_redemption_basket",
                ],
                "suggested_action": "导入前核对披露日期、原始来源 URL、文件哈希和证券身份覆盖率。",
            },
        )
