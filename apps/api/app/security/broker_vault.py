from __future__ import annotations

import base64
import binascii
import json
import secrets
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENVELOPE_PREFIX = "enc:v1:"
ENVELOPE_VERSION = 1
NONCE_BYTES = 12
DATA_KEY_BYTES = 32
MAX_SECRET_BYTES = 4096


class BrokerVaultError(ValueError):
    """券商凭证密文配置、完整性或上下文不合法。"""


@dataclass(frozen=True)
class BrokerCredentialEnvelope:
    ciphertext_ref: str
    key_id: str
    encryption_version: str = "envelope-aes256-gcm-v1"


class BrokerCredentialVault:
    def __init__(
        self,
        *,
        master_keys: dict[str, bytes],
        current_key_id: str,
    ) -> None:
        if current_key_id not in master_keys:
            raise BrokerVaultError("当前券商凭证主密钥版本不存在。")
        if not master_keys or any(
            len(master_key) != DATA_KEY_BYTES for master_key in master_keys.values()
        ):
            raise BrokerVaultError("券商凭证主密钥必须全部为 32 字节。")
        self._master_keys = dict(master_keys)
        self.current_key_id = current_key_id

    def encrypt(
        self,
        secret_value: str,
        *,
        connection_id: str,
        key_name: str,
    ) -> BrokerCredentialEnvelope:
        plaintext = secret_value.encode("utf-8")
        if not plaintext or len(plaintext) > MAX_SECRET_BYTES:
            raise BrokerVaultError("券商凭证长度必须在 1 至 4096 字节之间。")
        aad = _credential_aad(
            connection_id=connection_id,
            key_name=key_name,
        )
        data_key = AESGCM.generate_key(bit_length=256)
        data_nonce = secrets.token_bytes(NONCE_BYTES)
        ciphertext = AESGCM(data_key).encrypt(
            data_nonce,
            plaintext,
            b"payload:" + aad,
        )
        wrap_nonce = secrets.token_bytes(NONCE_BYTES)
        wrapped_data_key = AESGCM(self._master_keys[self.current_key_id]).encrypt(
            wrap_nonce,
            data_key,
            b"wrap:" + aad,
        )
        return BrokerCredentialEnvelope(
            ciphertext_ref=_serialize_envelope(
                key_id=self.current_key_id,
                wrap_nonce=wrap_nonce,
                wrapped_data_key=wrapped_data_key,
                data_nonce=data_nonce,
                ciphertext=ciphertext,
            ),
            key_id=self.current_key_id,
        )

    def decrypt(
        self,
        ciphertext_ref: str,
        *,
        connection_id: str,
        key_name: str,
    ) -> str:
        envelope = _parse_envelope(ciphertext_ref)
        aad = _credential_aad(
            connection_id=connection_id,
            key_name=key_name,
        )
        data_key = self._unwrap_data_key(envelope=envelope, aad=aad)
        try:
            plaintext: bytes = AESGCM(data_key).decrypt(
                envelope.data_nonce,
                envelope.ciphertext,
                b"payload:" + aad,
            )
            return plaintext.decode("utf-8")
        except (InvalidTag, UnicodeDecodeError) as exc:
            raise BrokerVaultError("券商凭证密文完整性校验失败。") from exc

    def rewrap(
        self,
        ciphertext_ref: str,
        *,
        connection_id: str,
        key_name: str,
    ) -> BrokerCredentialEnvelope:
        envelope = _parse_envelope(ciphertext_ref)
        aad = _credential_aad(
            connection_id=connection_id,
            key_name=key_name,
        )
        data_key = self._unwrap_data_key(envelope=envelope, aad=aad)
        wrap_nonce = secrets.token_bytes(NONCE_BYTES)
        wrapped_data_key = AESGCM(self._master_keys[self.current_key_id]).encrypt(
            wrap_nonce,
            data_key,
            b"wrap:" + aad,
        )
        return BrokerCredentialEnvelope(
            ciphertext_ref=_serialize_envelope(
                key_id=self.current_key_id,
                wrap_nonce=wrap_nonce,
                wrapped_data_key=wrapped_data_key,
                data_nonce=envelope.data_nonce,
                ciphertext=envelope.ciphertext,
            ),
            key_id=self.current_key_id,
        )

    def _unwrap_data_key(
        self,
        *,
        envelope: _ParsedEnvelope,
        aad: bytes,
    ) -> bytes:
        master_key = self._master_keys.get(envelope.key_id)
        if master_key is None:
            raise BrokerVaultError("券商凭证引用的主密钥版本不可用。")
        try:
            data_key: bytes = AESGCM(master_key).decrypt(
                envelope.wrap_nonce,
                envelope.wrapped_data_key,
                b"wrap:" + aad,
            )
        except InvalidTag as exc:
            raise BrokerVaultError("券商凭证数据密钥完整性校验失败。") from exc
        if len(data_key) != DATA_KEY_BYTES:
            raise BrokerVaultError("券商凭证数据密钥长度无效。")
        return data_key


@dataclass(frozen=True)
class _ParsedEnvelope:
    key_id: str
    wrap_nonce: bytes
    wrapped_data_key: bytes
    data_nonce: bytes
    ciphertext: bytes


def decode_master_key(encoded_key: str) -> bytes:
    try:
        decoded = _urlsafe_b64decode(encoded_key)
    except (ValueError, binascii.Error) as exc:
        raise BrokerVaultError("券商凭证主密钥必须是 URL-safe Base64。") from exc
    if len(decoded) != DATA_KEY_BYTES:
        raise BrokerVaultError("券商凭证主密钥解码后必须为 32 字节。")
    return decoded


def _credential_aad(*, connection_id: str, key_name: str) -> bytes:
    if not connection_id or not key_name:
        raise BrokerVaultError("券商凭证加密上下文不能为空。")
    return (f"wealthquant:broker-credential:{connection_id}:{key_name}").encode()


def _serialize_envelope(
    *,
    key_id: str,
    wrap_nonce: bytes,
    wrapped_data_key: bytes,
    data_nonce: bytes,
    ciphertext: bytes,
) -> str:
    payload = {
        "ct": _urlsafe_b64encode(ciphertext),
        "dn": _urlsafe_b64encode(data_nonce),
        "kid": key_id,
        "v": ENVELOPE_VERSION,
        "wk": _urlsafe_b64encode(wrapped_data_key),
        "wn": _urlsafe_b64encode(wrap_nonce),
    }
    encoded = _urlsafe_b64encode(
        json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    )
    return ENVELOPE_PREFIX + encoded


def _parse_envelope(ciphertext_ref: str) -> _ParsedEnvelope:
    if not ciphertext_ref.startswith(ENVELOPE_PREFIX):
        raise BrokerVaultError("券商凭证不是受支持的本地加密格式。")
    try:
        decoded = _urlsafe_b64decode(ciphertext_ref.removeprefix(ENVELOPE_PREFIX))
        payload = json.loads(decoded)
        if not isinstance(payload, dict):
            raise ValueError
        if payload.get("v") != ENVELOPE_VERSION:
            raise ValueError
        key_id = payload["kid"]
        if not isinstance(key_id, str) or not key_id:
            raise ValueError
        wrap_nonce = _decode_envelope_field(payload, "wn")
        wrapped_data_key = _decode_envelope_field(payload, "wk")
        data_nonce = _decode_envelope_field(payload, "dn")
        ciphertext = _decode_envelope_field(payload, "ct")
    except (
        KeyError,
        TypeError,
        ValueError,
        json.JSONDecodeError,
        binascii.Error,
    ) as exc:
        raise BrokerVaultError("券商凭证密文格式无效。") from exc
    if (
        len(wrap_nonce) != NONCE_BYTES
        or len(data_nonce) != NONCE_BYTES
        or len(wrapped_data_key) != DATA_KEY_BYTES + 16
        or len(ciphertext) < 17
    ):
        raise BrokerVaultError("券商凭证密文长度无效。")
    return _ParsedEnvelope(
        key_id=key_id,
        wrap_nonce=wrap_nonce,
        wrapped_data_key=wrapped_data_key,
        data_nonce=data_nonce,
        ciphertext=ciphertext,
    )


def _decode_envelope_field(
    payload: dict[str, object],
    field: str,
) -> bytes:
    value = payload[field]
    if not isinstance(value, str) or not value:
        raise ValueError
    return _urlsafe_b64decode(value)


def _urlsafe_b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _urlsafe_b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.b64decode(
        value + padding,
        altchars=b"-_",
        validate=True,
    )
