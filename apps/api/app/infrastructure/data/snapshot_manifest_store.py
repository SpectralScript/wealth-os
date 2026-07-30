"""用于开发与测试的本地不可变 Snapshot manifest 存储。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from app.application.data.commands.snapshot_release import (
    CommittedSnapshotManifest,
    SnapshotManifestStageRequest,
    SnapshotManifestStore,
    SnapshotStorageError,
    StagedSnapshotManifest,
)
from app.domain.data.canonical import ContentHash


class LocalSnapshotManifestStore(SnapshotManifestStore):
    """以 SHA-256 内容寻址，并通过 hard-link 实现不可覆盖提交。"""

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

    def stage(
        self,
        request: SnapshotManifestStageRequest,
    ) -> StagedSnapshotManifest:
        if len(request.body) > request.max_bytes:
            raise SnapshotStorageError(f"Snapshot manifest 超过 {request.max_bytes} 字节上限。")
        actual_hash = ContentHash(f"sha256:{hashlib.sha256(request.body).hexdigest()}")
        if actual_hash != request.expected_hash:
            raise SnapshotStorageError(
                "Snapshot manifest 正文 SHA-256 与预期 canonical hash 不一致。"
            )
        staging_key = f".staging/{uuid4()}.snapshot-manifest.part"
        path = self._resolve(staging_key)
        try:
            with path.open("xb") as stream:
                stream.write(request.body)
                stream.flush()
                os.fsync(stream.fileno())
            object_key = self._content_key(actual_hash)
            return StagedSnapshotManifest(
                staging_key=staging_key,
                object_key=object_key,
                object_uri=f"{self._public_uri_prefix}/{object_key}",
                manifest_hash=actual_hash,
                byte_size=len(request.body),
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def commit(
        self,
        staged: StagedSnapshotManifest,
    ) -> CommittedSnapshotManifest:
        source = self._resolve(staged.staging_key, require_staging=True)
        target = self._resolve(staged.object_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        reused = False
        try:
            os.link(source, target)
        except FileExistsError:
            reused = True
        except FileNotFoundError:
            if not target.is_file():
                raise SnapshotStorageError(
                    "暂存 Snapshot manifest 丢失且不存在可复用对象。"
                ) from None
            reused = True
        except OSError as error:
            raise SnapshotStorageError("Snapshot manifest 原子提交失败。") from error
        finally:
            source.unlink(missing_ok=True)
        self._verify(target, staged)
        self._fsync_directory(target.parent)
        return CommittedSnapshotManifest(
            object_key=staged.object_key,
            object_uri=staged.object_uri,
            reused=reused,
        )

    def abort(self, staging_key: str) -> None:
        self._resolve(staging_key, require_staging=True).unlink(missing_ok=True)

    @staticmethod
    def _content_key(manifest_hash: ContentHash) -> str:
        digest = manifest_hash.value.removeprefix("sha256:")
        return f"snapshots/manifests/sha256/{digest[:2]}/{digest[2:4]}/{digest}.json"

    def _verify(
        self,
        path: Path,
        staged: StagedSnapshotManifest,
    ) -> None:
        if path.stat().st_size != staged.byte_size:
            raise SnapshotStorageError("Snapshot manifest byte_size 已漂移。")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if ContentHash(f"sha256:{digest}") != staged.manifest_hash:
            raise SnapshotStorageError("Snapshot manifest SHA-256 已漂移。")

    def _resolve(self, key: str, *, require_staging: bool = False) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise SnapshotStorageError("Snapshot manifest object key 非法。")
        if require_staging and not key.startswith(".staging/"):
            raise SnapshotStorageError("只能中止 staging key。")
        path = (self._root / key).resolve()
        if path != self._root and self._root not in path.parents:
            raise SnapshotStorageError("Snapshot manifest object key 越过存储根目录。")
        return path

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
