import base64

import pytest

from app.security.broker_vault import (
    BrokerCredentialVault,
    BrokerVaultError,
    decode_master_key,
)


def master_key(byte: bytes) -> bytes:
    return byte * 32


def test_broker_vault_encrypts_with_randomized_authenticated_envelopes() -> None:
    vault = BrokerCredentialVault(
        master_keys={"key-2026-07": master_key(b"a")},
        current_key_id="key-2026-07",
    )

    first = vault.encrypt(
        "broker-secret-value",
        connection_id="connection-1",
        key_name="api_secret",
    )
    second = vault.encrypt(
        "broker-secret-value",
        connection_id="connection-1",
        key_name="api_secret",
    )

    assert first.ciphertext_ref != second.ciphertext_ref
    assert "broker-secret-value" not in first.ciphertext_ref
    assert first.key_id == "key-2026-07"
    assert first.encryption_version == "envelope-aes256-gcm-v1"
    assert (
        vault.decrypt(
            first.ciphertext_ref,
            connection_id="connection-1",
            key_name="api_secret",
        )
        == "broker-secret-value"
    )


def test_broker_vault_binds_ciphertext_to_connection_and_key_name() -> None:
    vault = BrokerCredentialVault(
        master_keys={"current": master_key(b"b")},
        current_key_id="current",
    )
    envelope = vault.encrypt(
        "private-value",
        connection_id="connection-1",
        key_name="api_key",
    )

    with pytest.raises(BrokerVaultError, match="完整性"):
        vault.decrypt(
            envelope.ciphertext_ref,
            connection_id="connection-2",
            key_name="api_key",
        )
    with pytest.raises(BrokerVaultError, match="完整性"):
        vault.decrypt(
            envelope.ciphertext_ref,
            connection_id="connection-1",
            key_name="api_secret",
        )

    replacement = "A" if envelope.ciphertext_ref[-1] != "A" else "B"
    tampered = envelope.ciphertext_ref[:-1] + replacement
    with pytest.raises(BrokerVaultError):
        vault.decrypt(
            tampered,
            connection_id="connection-1",
            key_name="api_key",
        )


def test_broker_vault_rewraps_data_key_without_old_key_dependency() -> None:
    old_key = master_key(b"c")
    new_key = master_key(b"d")
    old_vault = BrokerCredentialVault(
        master_keys={"old": old_key},
        current_key_id="old",
    )
    original = old_vault.encrypt(
        "rotated-secret",
        connection_id="connection-1",
        key_name="api_key",
    )
    rotating_vault = BrokerCredentialVault(
        master_keys={"old": old_key, "new": new_key},
        current_key_id="new",
    )

    rewrapped = rotating_vault.rewrap(
        original.ciphertext_ref,
        connection_id="connection-1",
        key_name="api_key",
    )
    new_only_vault = BrokerCredentialVault(
        master_keys={"new": new_key},
        current_key_id="new",
    )

    assert rewrapped.key_id == "new"
    assert (
        new_only_vault.decrypt(
            rewrapped.ciphertext_ref,
            connection_id="connection-1",
            key_name="api_key",
        )
        == "rotated-secret"
    )
    with pytest.raises(BrokerVaultError, match="主密钥版本不可用"):
        new_only_vault.decrypt(
            original.ciphertext_ref,
            connection_id="connection-1",
            key_name="api_key",
        )


def test_master_key_decoder_requires_urlsafe_base64_32_bytes() -> None:
    encoded = base64.urlsafe_b64encode(master_key(b"e")).decode()
    assert decode_master_key(encoded) == master_key(b"e")

    with pytest.raises(BrokerVaultError, match="32 字节"):
        decode_master_key(base64.urlsafe_b64encode(b"short").decode())
    with pytest.raises(BrokerVaultError, match="Base64"):
        decode_master_key("***not-base64***")
