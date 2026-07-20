from __future__ import annotations

from app.core.time import now_china
from app.datahub.providers.common import ProviderHealth


class LicensedGicsProvider:
    provider_code = "sp_global_gics"
    provider_type = "licensed"
    supported_datasets = {"global_gics_classifications"}

    def __init__(
        self,
        *,
        license_reference: str | None,
        delivery_channel: str | None = None,
    ) -> None:
        self.license_reference = (license_reference or "").strip()
        self.delivery_channel = (delivery_channel or "manual_export").strip()

    async def health_check(self) -> ProviderHealth:
        if not self.license_reference:
            return ProviderHealth(
                provider_code=self.provider_code,
                status="DEGRADED",
                message="尚未配置 GICS 授权参考，不能接收授权分类文件。",
                checked_at=now_china(),
                details={
                    "provider_type": self.provider_type,
                    "probe_mode": "configuration_only",
                    "network_probe_performed": False,
                    "suggested_action": "保存合同、订阅或交付单中的授权参考后重新测试。",
                },
            )
        return ProviderHealth(
            provider_code=self.provider_code,
            status="OK",
            message="GICS 授权来源已配置，可执行受控文件导入。",
            checked_at=now_china(),
            details={
                "provider_type": self.provider_type,
                "probe_mode": "configuration_only",
                "network_probe_performed": False,
                "delivery_channel": self.delivery_channel,
                "ingestion_mode": "licensed_file_import",
                "suggested_action": "导入前核对数据包版本、交付时间和永久证券标识。",
            },
        )
