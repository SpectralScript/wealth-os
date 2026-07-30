"""Ed25519 QueryReceipt 签名适配器。"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.application.data.commands.access_evidence import (
    QueryReceiptSignatureVerifier,
    QueryReceiptSigner,
    ReceiptSignature,
    ReceiptSignatureAlgorithm,
    ReceiptSignatureError,
    SignedQueryReceipt,
    encode_ed25519_signature,
    receipt_signature_payload,
)
from app.domain.data.lineage import QueryReceipt


class Ed25519QueryReceiptSigner(QueryReceiptSigner):
    """私钥只保存在进程内；签名 envelope 不持久化私钥或结果正文。"""

    __slots__ = ("_key_id", "_private_key", "_public_key")

    def __init__(
        self,
        *,
        key_id: str,
        private_key_bytes: bytes,
    ) -> None:
        try:
            private_key = Ed25519PrivateKey.from_private_bytes(private_key_bytes)
        except (TypeError, ValueError) as error:
            raise ReceiptSignatureError("Ed25519 private key 必须是 32-byte seed。") from error
        self._key_id = key_id
        self._private_key = private_key
        self._public_key = private_key.public_key()

    def __repr__(self) -> str:
        return f"Ed25519QueryReceiptSigner(key_id={self._key_id!r}, private_key='***')"

    def public_key_bytes(self) -> bytes:
        public_key_bytes: bytes = self._public_key.public_bytes(
            Encoding.Raw,
            PublicFormat.Raw,
        )
        return public_key_bytes

    def sign(
        self,
        receipt: QueryReceipt,
        *,
        signed_at: datetime,
    ) -> SignedQueryReceipt:
        receipt_hash = receipt.receipt_hash
        if receipt_hash is None:
            raise ReceiptSignatureError("QueryReceipt 缺少 receipt_hash。")
        payload = receipt_signature_payload(
            receipt_hash=receipt_hash,
            algorithm=ReceiptSignatureAlgorithm.ED25519,
            key_id=self._key_id,
            signed_at=signed_at,
        )
        signature = ReceiptSignature(
            algorithm=ReceiptSignatureAlgorithm.ED25519,
            key_id=self._key_id,
            signed_payload_hash=receipt_hash,
            signed_at=signed_at,
            signature=encode_ed25519_signature(self._private_key.sign(payload)),
        )
        return SignedQueryReceipt(receipt=receipt, signature=signature)

    def verify(self, signed: SignedQueryReceipt) -> bool:
        return _verify_signature(
            signed=signed,
            key_id=self._key_id,
            public_key=self._public_key,
        )


class Ed25519QueryReceiptVerifier(QueryReceiptSignatureVerifier):
    """仅持有公钥的验签适配器，适用于查询网关和审计读取端。"""

    __slots__ = ("_key_id", "_public_key")

    def __init__(self, *, key_id: str, public_key_bytes: bytes) -> None:
        try:
            public_key = Ed25519PublicKey.from_public_bytes(public_key_bytes)
        except (TypeError, ValueError) as error:
            raise ReceiptSignatureError("Ed25519 public key 必须是 32 bytes。") from error
        self._key_id = key_id
        self._public_key = public_key

    def __repr__(self) -> str:
        return f"Ed25519QueryReceiptVerifier(key_id={self._key_id!r})"

    def verify(self, signed: SignedQueryReceipt) -> bool:
        return _verify_signature(
            signed=signed,
            key_id=self._key_id,
            public_key=self._public_key,
        )


def _verify_signature(
    *,
    signed: SignedQueryReceipt,
    key_id: str,
    public_key: Ed25519PublicKey,
) -> bool:
    signature = signed.signature
    if signature.algorithm is not ReceiptSignatureAlgorithm.ED25519 or signature.key_id != key_id:
        return False
    payload = receipt_signature_payload(
        receipt_hash=signature.signed_payload_hash,
        algorithm=signature.algorithm,
        key_id=signature.key_id,
        signed_at=signature.signed_at,
    )
    try:
        encoded = signature.signature
        raw = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
        public_key.verify(raw, payload)
    except (InvalidSignature, ValueError, binascii.Error):
        return False
    return True
