"""用于开发与测试的本地不可变受审导出存储。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from app.application.data.exports import (
    AssetExportFormat,
    AssetExportStorageError,
    AssetExportStore,
    AssetExportWrite,
    CommittedAssetExport,
)
from app.domain.data import ContentHash


class LocalAssetExportStore(AssetExportStore):
    """artifact 与审计 manifest 都以不可覆盖方式提交。"""

    def __init__(
        self,
        root: Path,
        *,
        public_uri_prefix: str = "https://exports.local",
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
        self._staging = self._root / ".staging"
        self._staging.mkdir(parents=True, exist_ok=True)

    def publish_immutable(self, write: AssetExportWrite) -> CommittedAssetExport:
        suffix = ".arrow" if write.format is AssetExportFormat.ARROW_IPC else ".parquet"
        base = f"exports/{write.snapshot_id}/{write.export_id}"
        object_key = f"{base}/data{suffix}"
        manifest_key = f"{base}/manifest.json"
        artifact_stage = self._stage(write.artifact, suffix=suffix)
        manifest_stage = self._stage(write.manifest, suffix=".json")
        object_path = self._resolve(object_key)
        manifest_path = self._resolve(manifest_key)
        try:
            object_reused = self._link_and_verify(
                source=artifact_stage,
                target=object_path,
                expected_hash=write.artifact_hash,
            )
            manifest_reused = self._link_and_verify(
                source=manifest_stage,
                target=manifest_path,
                expected_hash=write.manifest_hash,
            )
        except OSError as error:
            raise AssetExportStorageError("受审导出原子提交失败。") from error
        finally:
            artifact_stage.unlink(missing_ok=True)
            manifest_stage.unlink(missing_ok=True)
        return CommittedAssetExport(
            object_uri=f"{self._public_uri_prefix}/{object_key}",
            manifest_uri=f"{self._public_uri_prefix}/{manifest_key}",
            reused=object_reused and manifest_reused,
        )

    def _stage(self, body: bytes, *, suffix: str) -> Path:
        path = self._staging / f"{uuid4()}{suffix}.part"
        try:
            with path.open("xb") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
            return path
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def _link_and_verify(
        self,
        *,
        source: Path,
        target: Path,
        expected_hash: ContentHash,
    ) -> bool:
        target.parent.mkdir(parents=True, exist_ok=True)
        reused = False
        try:
            os.link(source, target)
        except FileExistsError:
            reused = True
        self._verify(target, expected_hash)
        self._fsync_directory(target.parent)
        return reused

    @staticmethod
    def _verify(path: Path, expected_hash: ContentHash) -> None:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        actual = ContentHash(f"sha256:{digest.hexdigest()}")
        if actual != expected_hash:
            raise AssetExportStorageError("相同 export_id 已存在不同内容，禁止覆盖。")

    def _resolve(self, key: str) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise AssetExportStorageError("export object key 非法。")
        path = (self._root / key).resolve()
        if self._root not in path.parents:
            raise AssetExportStorageError("export object key 越过存储根目录。")
        return path

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
