"""按标准数据绑定与来源配置装配 TuShare 运行时。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, cast

from app.application.source_credentials import CredentialResolutionError, SourceCredentialRef
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.infrastructure.managed_data import (
    DataSourceNotAdmittedError,
    current_data_source,
    require_registered_endpoint,
)
from app.infrastructure.source_control_composition import build_source_credential_resolver

if TYPE_CHECKING:
    from app.infrastructure.wealth_quant.contracts.tushare import TushareProvider


@dataclass(frozen=True, slots=True)
class ManagedTushareSource:
    key: str
    token: str = field(repr=False)
    timeout: float
    source_id: str | None = None
    source_revision: int | None = None

    def resolve(self) -> str:
        return self.token

    def provider(self, *, candidate_endpoints: tuple[str, ...] = ()) -> TushareProvider:
        from app.infrastructure.wealth_quant.contracts.tushare import TushareConfig

        return TushareConfig(
            timeout_seconds=self.timeout,
            maximum_attempts=1,
            candidate_endpoints=candidate_endpoints,
        ).create_provider(
            token_provider=self,
            official_https=True,
            authorize_endpoint=self._authorize_endpoint,
        )

    def _authorize_endpoint(self, endpoint: str) -> None:
        from app.infrastructure.wealth_quant.contracts.tushare import (
            TushareErrorKind,
            TushareProviderError,
        )

        try:
            require_registered_endpoint("tushare", endpoint)
            if self.source_id is not None:
                with SessionLocal() as session:
                    source = current_data_source(session, "tushare")
                    if source is None or (source.id, source.lock_version) != (
                        self.source_id,
                        self.source_revision,
                    ):
                        raise DataSourceNotAdmittedError("TuShare 来源配置已变更，请重新读取。")
        except DataSourceNotAdmittedError as error:
            raise TushareProviderError(
                kind=TushareErrorKind.PERMISSION,
                endpoint=endpoint,
                parameters={},
                action=str(error),
                retryable=False,
            ) from None


def enabled_tushare_source() -> ManagedTushareSource | None:
    settings = get_settings()
    with SessionLocal() as session:
        record = current_data_source(session, "tushare")
        if record is None:
            return None
        try:
            token = (
                build_source_credential_resolver(settings)
                .resolve(SourceCredentialRef(record.credential_ref))
                .require("access_token")
            )
        except (CredentialResolutionError, ValueError):
            return None
        return ManagedTushareSource(
            f"standard-v1:{record.id}:{record.lock_version}",
            token,
            min(float(cast(float | str, record.config.get("timeout_seconds", 5))), 5),
            record.id,
            record.lock_version,
        )
