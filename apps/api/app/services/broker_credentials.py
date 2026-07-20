from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.time import now_china
from app.models import BrokerConnection, BrokerCredential
from app.security.broker_vault import (
    BrokerCredentialVault,
    BrokerVaultError,
    decode_master_key,
)
from app.services.auth import write_audit

KEY_NAME_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,79}$")
LOCAL_ENCRYPTION_VERSION = "envelope-aes256-gcm-v1"
REVOKED_ENCRYPTION_VERSION = "revoked-v1"
REVOKED_SECRET_REF = "revoked"


class BrokerCredentialError(ValueError):
    """券商凭证配置、归属或状态不合法。"""


class BrokerCredentialVaultUnavailable(BrokerCredentialError):
    """当前进程未配置券商凭证主密钥。"""


@dataclass(frozen=True)
class BrokerCredentialRewrapResult:
    rewrapped_count: int
    key_version: str


def build_broker_credential_vault(settings: Settings) -> BrokerCredentialVault:
    current_key_id = settings.broker_credential_current_key_id
    if not settings.broker_credential_master_keys or current_key_id is None:
        raise BrokerCredentialVaultUnavailable("券商凭证加密服务尚未配置。")
    try:
        return BrokerCredentialVault(
            master_keys={
                key_id: decode_master_key(secret.get_secret_value())
                for key_id, secret in settings.broker_credential_master_keys.items()
            },
            current_key_id=current_key_id,
        )
    except BrokerVaultError as exc:
        raise BrokerCredentialVaultUnavailable("券商凭证加密服务配置无效。") from exc


def list_broker_credentials(
    db: Session,
    *,
    user_id: str,
    connection_id: str,
) -> list[BrokerCredential]:
    _require_owned_connection(
        db,
        user_id=user_id,
        connection_id=connection_id,
    )
    return list(
        db.scalars(
            select(BrokerCredential)
            .where(BrokerCredential.connection_id == connection_id)
            .order_by(BrokerCredential.key_name.asc())
        )
    )


def upsert_broker_credential(
    db: Session,
    *,
    user_id: str,
    connection_id: str,
    key_name: str,
    secret_value: str,
    vault: BrokerCredentialVault,
) -> BrokerCredential:
    _validate_key_name(key_name)
    _require_owned_connection(
        db,
        user_id=user_id,
        connection_id=connection_id,
        lock=True,
    )
    try:
        envelope = vault.encrypt(
            secret_value,
            connection_id=connection_id,
            key_name=key_name,
        )
    except BrokerVaultError as exc:
        raise BrokerCredentialError(str(exc)) from exc

    credential = db.scalar(
        select(BrokerCredential)
        .where(
            BrokerCredential.connection_id == connection_id,
            BrokerCredential.key_name == key_name,
        )
        .with_for_update()
    )
    timestamp = now_china()
    is_rotation = credential is not None
    if credential is None:
        credential = BrokerCredential(
            connection_id=connection_id,
            key_name=key_name,
            encrypted_secret_ref=envelope.ciphertext_ref,
            secret_hint=_secret_hint(secret_value),
            status="active",
            encryption_version=envelope.encryption_version,
            key_version=envelope.key_id,
            secret_version=1,
        )
        db.add(credential)
    else:
        credential.encrypted_secret_ref = envelope.ciphertext_ref
        credential.secret_hint = _secret_hint(secret_value)
        credential.status = "active"
        credential.encryption_version = envelope.encryption_version
        credential.key_version = envelope.key_id
        credential.secret_version += 1
        credential.rotated_at = timestamp
        credential.rewrapped_at = None

    db.flush()
    write_audit(
        db,
        action=("broker.credential_rotate" if is_rotation else "broker.credential_create"),
        entity_type="broker_credential",
        entity_id=credential.id,
        user_id=user_id,
        message="券商凭证已加密保存。" if not is_rotation else "券商凭证值已轮换。",
        details={
            "connection_id": connection_id,
            "key_name": credential.key_name,
            "secret_version": credential.secret_version,
            "key_version": credential.key_version,
            "encryption_version": credential.encryption_version,
        },
    )
    db.flush()
    db.refresh(credential)
    return credential


def read_broker_credential_secret(
    db: Session,
    *,
    credential: BrokerCredential,
    vault: BrokerCredentialVault,
    mark_used: bool = True,
) -> str:
    if credential.status != "active":
        raise BrokerCredentialError("券商凭证已停用。")
    if credential.encryption_version != LOCAL_ENCRYPTION_VERSION:
        raise BrokerCredentialError("券商凭证不是可由当前进程读取的本地加密格式。")
    try:
        secret_value = vault.decrypt(
            credential.encrypted_secret_ref,
            connection_id=credential.connection_id,
            key_name=credential.key_name,
        )
    except BrokerVaultError as exc:
        raise BrokerCredentialError("券商凭证解密失败。") from exc
    if mark_used:
        credential.last_used_at = now_china()
        db.flush()
    return secret_value


def rewrap_broker_credentials(
    db: Session,
    *,
    user_id: str,
    connection_id: str,
    vault: BrokerCredentialVault,
) -> BrokerCredentialRewrapResult:
    _require_owned_connection(
        db,
        user_id=user_id,
        connection_id=connection_id,
        lock=True,
    )
    credentials = list(
        db.scalars(
            select(BrokerCredential)
            .where(
                BrokerCredential.connection_id == connection_id,
                BrokerCredential.encryption_version == LOCAL_ENCRYPTION_VERSION,
                BrokerCredential.status == "active",
            )
            .order_by(BrokerCredential.id.asc())
            .with_for_update()
        )
    )
    timestamp = now_china()
    rewrapped_count = 0
    for credential in credentials:
        if credential.key_version == vault.current_key_id:
            continue
        try:
            envelope = vault.rewrap(
                credential.encrypted_secret_ref,
                connection_id=connection_id,
                key_name=credential.key_name,
            )
        except BrokerVaultError as exc:
            raise BrokerCredentialError(
                f"凭证 {credential.key_name} 无法使用当前密钥环重包裹。"
            ) from exc
        credential.encrypted_secret_ref = envelope.ciphertext_ref
        credential.key_version = envelope.key_id
        credential.encryption_version = envelope.encryption_version
        credential.rewrapped_at = timestamp
        rewrapped_count += 1

    write_audit(
        db,
        action="broker.credential_rewrap",
        entity_type="broker_connection",
        entity_id=connection_id,
        user_id=user_id,
        message="券商凭证数据密钥已使用当前主密钥重新包裹。",
        details={
            "connection_id": connection_id,
            "key_version": vault.current_key_id,
            "rewrapped_count": rewrapped_count,
        },
    )
    db.flush()
    return BrokerCredentialRewrapResult(
        rewrapped_count=rewrapped_count,
        key_version=vault.current_key_id,
    )


def revoke_broker_credential(
    db: Session,
    *,
    user_id: str,
    connection_id: str,
    credential_id: str,
) -> BrokerCredential:
    _require_owned_connection(
        db,
        user_id=user_id,
        connection_id=connection_id,
        lock=True,
    )
    credential = db.scalar(
        select(BrokerCredential)
        .where(
            BrokerCredential.id == credential_id,
            BrokerCredential.connection_id == connection_id,
        )
        .with_for_update()
    )
    if credential is None:
        raise BrokerCredentialError("未找到券商凭证。")
    if credential.status == "revoked":
        return credential

    credential.status = "revoked"
    credential.encrypted_secret_ref = REVOKED_SECRET_REF
    credential.encryption_version = REVOKED_ENCRYPTION_VERSION
    credential.key_version = None
    credential.secret_hint = "已吊销"
    write_audit(
        db,
        action="broker.credential_revoke",
        entity_type="broker_credential",
        entity_id=credential.id,
        user_id=user_id,
        message="券商凭证已吊销并清除密文。",
        details={
            "connection_id": connection_id,
            "key_name": credential.key_name,
            "secret_version": credential.secret_version,
        },
    )
    db.flush()
    db.refresh(credential)
    return credential


def _require_owned_connection(
    db: Session,
    *,
    user_id: str,
    connection_id: str,
    lock: bool = False,
) -> BrokerConnection:
    statement = select(BrokerConnection).where(
        BrokerConnection.id == connection_id,
        BrokerConnection.user_id == user_id,
    )
    if lock:
        statement = statement.with_for_update()
    connection = db.scalar(statement)
    if connection is None:
        raise BrokerCredentialError("未找到券商连接。")
    return connection


def _validate_key_name(key_name: str) -> None:
    if KEY_NAME_PATTERN.fullmatch(key_name) is None:
        raise BrokerCredentialError(
            "凭证 key_name 必须以英文字母开头，且只能包含字母、数字、点、下划线和连字符。"
        )


def _secret_hint(secret_value: str) -> str:
    if len(secret_value) < 8:
        return "•" * 8
    return f"••••{secret_value[-4:]}"
