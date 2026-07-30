from __future__ import annotations

import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Protocol

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings


class ObjectStorageError(RuntimeError):
    pass


@dataclass(frozen=True)
class ArtifactObject:
    backend: str
    bucket: str
    object_key: str
    size_bytes: int
    sha256: str


class ObjectStorage(Protocol):
    def healthcheck(self) -> None: ...

    def put_bytes(
        self,
        *,
        object_key: str,
        content: bytes,
        media_type: str,
        content_encoding: str | None = None,
    ) -> ArtifactObject: ...

    def get_bytes(
        self,
        *,
        object_key: str,
        max_bytes: int,
        expected_sha256: str | None = None,
    ) -> bytes: ...


class LocalObjectStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).expanduser().resolve()

    def healthcheck(self) -> None:
        if not self.root.exists():
            raise ObjectStorageError("本地制品根目录不存在。")
        if not self.root.is_dir():
            raise ObjectStorageError("本地制品根路径不是目录。")
        if not os.access(self.root, os.R_OK | os.X_OK):
            raise ObjectStorageError("本地制品根目录不可读。")

    def put_bytes(
        self,
        *,
        object_key: str,
        content: bytes,
        media_type: str,
        content_encoding: str | None = None,
    ) -> ArtifactObject:
        del media_type, content_encoding
        destination = self._resolve_key(object_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_path = tempfile.mkstemp(
            prefix=".artifact-",
            dir=destination.parent,
        )
        try:
            with os.fdopen(descriptor, "wb") as temporary_file:
                temporary_file.write(content)
                temporary_file.flush()
                os.fsync(temporary_file.fileno())
            os.replace(temporary_path, destination)
        finally:
            if os.path.exists(temporary_path):
                os.unlink(temporary_path)
        return ArtifactObject(
            backend="local",
            bucket="local",
            object_key=object_key,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
        )

    def get_bytes(
        self,
        *,
        object_key: str,
        max_bytes: int,
        expected_sha256: str | None = None,
    ) -> bytes:
        path = self._resolve_key(object_key)
        try:
            size = path.stat().st_size
            if size > max_bytes:
                raise ObjectStorageError(f"制品大小 {size} 超过 {max_bytes} 字节下载上限。")
            content = path.read_bytes()
        except FileNotFoundError:
            raise ObjectStorageError("制品对象不存在。") from None
        verify_checksum(content, expected_sha256)
        return content

    def resolve_path_for_query(
        self,
        *,
        object_key: str,
        max_bytes: int,
        expected_sha256: str,
    ) -> str:
        self.get_bytes(
            object_key=object_key,
            max_bytes=max_bytes,
            expected_sha256=expected_sha256,
        )
        return str(self._resolve_key(object_key))

    def _resolve_key(self, object_key: str) -> Path:
        key = PurePosixPath(object_key)
        if key.is_absolute() or not key.parts or any(part in {"", ".", ".."} for part in key.parts):
            raise ObjectStorageError("制品对象 key 无效。")
        path = self.root.joinpath(*key.parts).resolve()
        if self.root != path and self.root not in path.parents:
            raise ObjectStorageError("制品对象 key 超出存储根目录。")
        return path


class S3ObjectStorage:
    def __init__(self, settings: Settings) -> None:
        self.bucket = settings.artifact_s3_bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.artifact_s3_endpoint_url,
            region_name=settings.artifact_s3_region,
            aws_access_key_id=settings.artifact_s3_access_key,
            aws_secret_access_key=(
                None
                if settings.artifact_s3_secret_key is None
                else settings.artifact_s3_secret_key.get_secret_value()
            ),
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=1,
                read_timeout=2,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )

    def healthcheck(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"S3 bucket 不可用：{exc}") from None

    def put_bytes(
        self,
        *,
        object_key: str,
        content: bytes,
        media_type: str,
        content_encoding: str | None = None,
    ) -> ArtifactObject:
        checksum = hashlib.sha256(content).hexdigest()
        arguments: dict[str, object] = {
            "Bucket": self.bucket,
            "Key": object_key,
            "Body": content,
            "ContentType": media_type,
            "Metadata": {"sha256": checksum},
        }
        if content_encoding:
            arguments["ContentEncoding"] = content_encoding
        try:
            self.client.put_object(**arguments)
        except (BotoCoreError, ClientError) as exc:
            raise ObjectStorageError(f"S3 制品写入失败：{exc}") from None
        return ArtifactObject(
            backend="s3",
            bucket=self.bucket,
            object_key=object_key,
            size_bytes=len(content),
            sha256=checksum,
        )

    def get_bytes(
        self,
        *,
        object_key: str,
        max_bytes: int,
        expected_sha256: str | None = None,
    ) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=object_key)
            size = int(response.get("ContentLength", 0))
            if size > max_bytes:
                response["Body"].close()
                raise ObjectStorageError(f"制品大小 {size} 超过 {max_bytes} 字节下载上限。")
            raw_content = response["Body"].read(max_bytes + 1)
            response["Body"].close()
        except ObjectStorageError:
            raise
        except (BotoCoreError, ClientError, OSError) as exc:
            raise ObjectStorageError(f"S3 制品读取失败：{exc}") from None
        if not isinstance(raw_content, (bytes, bytearray)):
            raise ObjectStorageError("S3 制品响应不是二进制内容。")
        content = bytes(raw_content)
        if len(content) > max_bytes:
            raise ObjectStorageError(f"制品超过 {max_bytes} 字节下载上限。")
        verify_checksum(content, expected_sha256)
        return content


def build_object_storage(settings: Settings) -> ObjectStorage:
    if settings.artifact_storage_backend == "local":
        return LocalObjectStorage(settings.artifact_local_root)
    if settings.artifact_storage_backend == "s3":
        return S3ObjectStorage(settings)
    raise ObjectStorageError(f"不支持的制品存储后端：{settings.artifact_storage_backend}")


def verify_checksum(content: bytes, expected_sha256: str | None) -> None:
    if expected_sha256 is None:
        return
    actual = hashlib.sha256(content).hexdigest()
    if actual != expected_sha256:
        raise ObjectStorageError("制品完整性校验失败。")
