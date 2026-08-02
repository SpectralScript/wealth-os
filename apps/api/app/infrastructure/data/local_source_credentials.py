"""外部数据源 Token 的本地加密存储与兼容解析。"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
from collections.abc import Mapping

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.application.data import ConnectorCredentials
from app.application.data.credential_resolution import (
    CredentialResolutionError,
    SourceCredentialResolver,
)
from app.domain.data import CredentialRef

_AAD = b"wealthquant:data-source-credentials:v1"
_NONCE_BYTES = 12
_PREFIX = "vault://platform-token/"
_MAX_PAYLOAD_BYTES = 4096


class EncryptedSourceCredentialStore:
    """使用服务端密钥加密 Token；数据库只保存不可回显的密文引用。"""

    def __init__(self, secret: str) -> None:
        if not isinstance(secret, str) or len(secret) < 32:
            raise ValueError("数据源凭证加密密钥长度必须至少为 32 个字符。")
        self._key = hashlib.sha256(
            b"wealthquant:data-source-credential-key:" + secret.encode("utf-8")
        ).digest()

    def protect(self, credentials: Mapping[str, str]) -> CredentialRef:
        try:
            normalized = ConnectorCredentials(credentials)
            payload = json.dumps(
                {key: normalized.require(key) for key in normalized.keys},
                ensure_ascii=True,
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise CredentialResolutionError("Token 格式无效。") from exc
        if not payload or len(payload) > _MAX_PAYLOAD_BYTES:
            raise CredentialResolutionError("Token 长度超出允许范围。")
        nonce = secrets.token_bytes(_NONCE_BYTES)
        ciphertext = AESGCM(self._key).encrypt(nonce, payload, _AAD)
        encoded = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii").rstrip("=")
        return CredentialRef(f"{_PREFIX}{encoded}")

    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials:
        if not credential_ref.value.startswith(_PREFIX):
            raise CredentialResolutionError("这不是平台加密保存的 Token。")
        encoded = credential_ref.value.removeprefix(_PREFIX)
        try:
            raw = base64.b64decode(
                encoded + "=" * (-len(encoded) % 4),
                altchars=b"-_",
                validate=True,
            )
            if len(raw) <= _NONCE_BYTES:
                raise ValueError
            plaintext = AESGCM(self._key).decrypt(raw[:_NONCE_BYTES], raw[_NONCE_BYTES:], _AAD)
            values = json.loads(plaintext)
            if not isinstance(values, dict):
                raise ValueError
            return ConnectorCredentials(values)
        except (InvalidTag, UnicodeDecodeError, ValueError, json.JSONDecodeError) as exc:
            raise CredentialResolutionError("已保存的 Token 无法解密。") from exc


class RoutedSourceCredentialResolver:
    """优先解析平台加密 Token，同时兼容既有 Vault 引用。"""

    def __init__(
        self,
        *,
        encrypted: EncryptedSourceCredentialStore | None,
        vault: SourceCredentialResolver | None = None,
        legacy_local: SourceCredentialResolver | None = None,
    ) -> None:
        self._encrypted = encrypted
        self._vault = vault
        self._legacy_local = legacy_local

    def resolve(self, credential_ref: CredentialRef) -> ConnectorCredentials:
        if credential_ref.value.startswith(_PREFIX) and self._encrypted is not None:
            return self._encrypted.resolve(credential_ref)
        if credential_ref.value.startswith(_PREFIX):
            raise CredentialResolutionError("当前运行环境未配置数据源 Token 解密密钥。")
        if self._vault is not None:
            return self._vault.resolve(credential_ref)
        if self._legacy_local is not None:
            return self._legacy_local.resolve(credential_ref)
        raise CredentialResolutionError("当前运行环境无法读取既有凭证引用，请重新填写 Token。")


class LocalSettingsCredentialResolver:
    """从进程环境读取 TuShare token，不缓存也不记录到来源目录。"""

    def __init__(self, *, tushare_token: str | None) -> None:
        self._tushare_token = tushare_token

    def resolve(self, _credential_ref: CredentialRef) -> ConnectorCredentials:
        if not self._tushare_token:
            raise CredentialResolutionError(
                "本地环境未配置 TUSHARE_TOKEN，无法测试 TuShare 连接。"
            )
        return ConnectorCredentials({"access_token": self._tushare_token})


__all__ = (
    "EncryptedSourceCredentialStore",
    "LocalSettingsCredentialResolver",
    "RoutedSourceCredentialResolver",
)
