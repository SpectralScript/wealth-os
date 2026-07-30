"""用于开发与测试的本地内容寻址 RawObject 存储。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from app.application.data.commands.raw_ingestion import (
    CommittedRawObject,
    RawObjectStageRequest,
    RawObjectStoreError,
    RawObjectTooLargeError,
    StagedRawObject,
)
from app.domain.data import ContentHash


class LocalRawObjectStore:
    """在同一文件系统中以 hard-link 原子提交，避免覆盖并发胜者。"""

    def __init__(
        self,
        root: Path,
        *,
        public_uri_prefix: str = "https://objects.local",
    ) -> None:
        self._root = root.resolve()
        parsed = urlsplit(public_uri_prefix)
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("public_uri_prefix 必须是无凭证和 query 的 HTTPS 地址。")
        self._public_uri_prefix = public_uri_prefix.rstrip("/")
        self._staging_root = self._root / ".staging"
        self._staging_root.mkdir(parents=True, exist_ok=True)

    def stage(self, request: RawObjectStageRequest) -> StagedRawObject:
        staging_key = f".staging/{uuid4()}.part"
        path = self._resolve(staging_key)
        digest = hashlib.sha256()
        byte_size = 0
        try:
            with path.open("xb") as stream:
                for chunk in request.body:
                    if not isinstance(chunk, bytes):
                        raise TypeError("RawObject 正文流只能产生 bytes。")
                    byte_size += len(chunk)
                    if byte_size > request.max_bytes:
                        raise RawObjectTooLargeError(
                            f"RawObject 超过 {request.max_bytes} 字节上限。"
                        )
                    digest.update(chunk)
                    stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise

        hex_digest = digest.hexdigest()
        identity_digest = hashlib.sha256(
            "\0".join(
                (
                    hex_digest,
                    request.media_type,
                    request.content_encoding,
                    request.retention_class.value,
                )
            ).encode()
        ).hexdigest()
        object_key = (
            f"raw/sha256/{hex_digest[:2]}/{hex_digest[2:4]}/{hex_digest}-{identity_digest[:16]}.bin"
        )
        return StagedRawObject(
            staging_key=staging_key,
            object_key=object_key,
            object_uri=f"{self._public_uri_prefix}/{object_key}",
            sha256=ContentHash(f"sha256:{hex_digest}"),
            byte_size=byte_size,
            media_type=request.media_type,
            content_encoding=request.content_encoding,
            retention_class=request.retention_class,
        )

    def commit(self, staged: StagedRawObject) -> CommittedRawObject:
        source = self._resolve(staged.staging_key)
        target = self._resolve(staged.object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        reused = False
        try:
            os.link(source, target)
        except FileExistsError:
            reused = True
        except FileNotFoundError:
            if not target.is_file():
                raise RawObjectStoreError("暂存对象丢失且不存在可复用的提交对象。") from None
            reused = True
        except OSError as exc:
            raise RawObjectStoreError("对象存储原子提交失败。") from exc
        finally:
            source.unlink(missing_ok=True)
        self._verify(target, staged)
        self._fsync_directory(target.parent)
        return CommittedRawObject(staged.object_key, staged.object_uri, reused)

    def abort(self, staging_key: str) -> None:
        self._resolve(staging_key, require_staging=True).unlink(missing_ok=True)

    def delete(self, object_key: str) -> None:
        path = self._resolve(object_key)
        if path.is_dir():
            raise RawObjectStoreError("对象 key 不能指向目录。")
        path.unlink(missing_ok=True)
        if path.parent.exists():
            self._fsync_directory(path.parent)

    def _verify(self, path: Path, staged: StagedRawObject) -> None:
        digest = hashlib.sha256()
        byte_size = 0
        try:
            with path.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    byte_size += len(chunk)
                    digest.update(chunk)
        except OSError as exc:
            raise RawObjectStoreError("读取已提交对象进行校验时失败。") from exc
        if byte_size != staged.byte_size or f"sha256:{digest.hexdigest()}" != str(staged.sha256):
            raise RawObjectStoreError("已提交对象的大小或 SHA-256 与暂存证据不一致。")

    def _resolve(self, key: str, *, require_staging: bool = False) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise RawObjectStoreError("对象 key 非法。")
        if require_staging and not key.startswith(".staging/"):
            raise RawObjectStoreError("只能中止 staging key。")
        path = (self._root / key).resolve()
        if path != self._root and self._root not in path.parents:
            raise RawObjectStoreError("对象 key 越过存储根目录。")
        return path

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
