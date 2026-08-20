"""来源控制面凭据组件的唯一组合根。"""

from app.application.source_credentials import SourceCredentialResolver
from app.core.config import Settings
from app.infrastructure.source_credentials import (
    EncryptedSourceCredentialStore,
    LocalSettingsCredentialResolver,
    RoutedSourceCredentialResolver,
)
from app.infrastructure.vault_credentials import HashiCorpVaultCredentialResolver


def build_source_credential_store(
    settings: Settings,
) -> EncryptedSourceCredentialStore | None:
    secret = settings.data_source_credential_secret
    if secret is not None:
        return EncryptedSourceCredentialStore(secret.get_secret_value())
    if settings.environment != "production":
        return EncryptedSourceCredentialStore(settings.jwt_secret_key)
    return None


def build_source_credential_resolver(settings: Settings) -> SourceCredentialResolver:
    vault_resolver = (
        HashiCorpVaultCredentialResolver(
            base_url=settings.data_vault_url,
            token=settings.data_vault_token.get_secret_value(),
            timeout_seconds=settings.data_vault_timeout_seconds,
        )
        if settings.data_vault_url is not None and settings.data_vault_token is not None
        else None
    )
    return RoutedSourceCredentialResolver(
        encrypted=build_source_credential_store(settings),
        vault=vault_resolver,
        legacy_local=LocalSettingsCredentialResolver(tushare_token=settings.tushare_token),
    )


__all__ = ("build_source_credential_resolver", "build_source_credential_store")
