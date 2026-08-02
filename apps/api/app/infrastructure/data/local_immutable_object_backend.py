"""开发与测试环境共用的本地不可变对象后端。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

from app.domain.data import ContentHash


class LocalImmutableObjectBackend:
    """使用同文件系统 hard-link 原子提交内容寻址对象。"""

    def __init__(self, root: Path, *, public_uri_prefix: str) -> None:
        self._root = root.resolve()
        parsed = urlsplit(public_uri_prefix.rstrip("/"))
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
        (self._root / ".staging").mkdir(parents=True, exist_ok=True)

    @property
    def public_uri_prefix(self) -> str:
        return self._public_uri_prefix

    def uri(self, object_key: str) -> str:
        self._resolve(object_key)
        return f"{self._public_uri_prefix}/{object_key}"

    def object_key(self, object_uri: str) -> str:
        parsed = urlsplit(object_uri)
        prefix = urlsplit(self._public_uri_prefix)
        if (
            parsed.scheme != prefix.scheme
            or parsed.netloc != prefix.netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("object_uri 不属于已配置的本地数据存储。")
        base_path = prefix.path.rstrip("/")
        decoded = unquote(parsed.path)
        expected = f"{base_path}/" if base_path else "/"
        if not decoded.startswith(expected):
            raise ValueError("object_uri 越过已配置的本地数据存储前缀。")
        key = decoded.removeprefix(expected)
        self._resolve(key)
        return key

    def stage(
        self,
        body: bytes,
        *,
        suffix: str,
        media_type: str,
        content_encoding: str | None = None,
    ) -> str:
        del media_type, content_encoding
        key = f".staging/{uuid4()}{suffix}.part"
        path = self._resolve(key, require_staging=True)
        try:
            with path.open("xb") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return key

    def promote(
        self,
        *,
        staging_key: str,
        object_key: str,
        expected_hash: ContentHash,
        expected_size: int,
        media_type: str,
        content_encoding: str | None = None,
    ) -> bool:
        del media_type, content_encoding
        source = self._resolve(staging_key, require_staging=True)
        target = self._resolve(object_key)
        self.read(
            staging_key,
            max_bytes=max(expected_size, 1),
            expected_hash=expected_hash,
            expected_size=expected_size,
        )
        target.parent.mkdir(parents=True, exist_ok=True)
        reused = False
        try:
            os.link(source, target)
        except FileExistsError:
            reused = True
        except FileNotFoundError:
            if not target.is_file():
                raise OSError("本地暂存对象不存在。") from None
            reused = True
        finally:
            source.unlink(missing_ok=True)
        self.read(
            object_key,
            max_bytes=max(expected_size, 1),
            expected_hash=expected_hash,
            expected_size=expected_size,
        )
        self._fsync_directory(target.parent)
        return reused

    def read(
        self,
        object_key: str,
        *,
        max_bytes: int,
        expected_hash: ContentHash | None = None,
        expected_size: int | None = None,
    ) -> bytes:
        if isinstance(max_bytes, bool) or max_bytes < 1:
            raise ValueError("max_bytes 必须是正整数。")
        path = self._resolve(object_key)
        try:
            size = path.stat().st_size
            if size > max_bytes:
                raise OSError("本地对象超过读取上限。")
            body = path.read_bytes()
        except OSError:
            raise
        if len(body) > max_bytes:
            raise OSError("本地对象超过读取上限。")
        actual = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")
        if expected_size is not None and len(body) != expected_size:
            raise OSError("本地对象 byte_size 与提交证据不一致。")
        if expected_hash is not None and actual != expected_hash:
            raise OSError("本地对象 SHA-256 与提交证据不一致。")
        return body

    def delete(self, object_key: str) -> None:
        path = self._resolve(object_key)
        path.unlink(missing_ok=True)

    def _resolve(self, key: str, *, require_staging: bool = False) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise ValueError("对象 key 非法。")
        if require_staging and not key.startswith(".staging/"):
            raise ValueError("对象 key 不是 staging key。")
        path = (self._root / key).resolve()
        if path != self._root and self._root not in path.parents:
            raise ValueError("对象 key 越过存储根目录。")
        return path

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


__all__ = ("LocalImmutableObjectBackend",)
