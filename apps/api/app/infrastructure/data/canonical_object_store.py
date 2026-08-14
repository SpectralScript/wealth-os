"""用于开发与测试的本地 immutable canonical Parquet/manifest 存储。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq

from app.application.data.commands.canonical_commit import (
    CanonicalArtifactKind,
    CanonicalManifestStageRequest,
    CanonicalObjectStore,
    CanonicalParquetStageRequest,
    CanonicalStorageError,
    CommittedCanonicalArtifact,
    StagedCanonicalArtifact,
)
from app.application.data.contract_preflight import arrow_schema_hash
from app.domain.data.canonical import ContentHash


class LocalCanonicalObjectStore(CanonicalObjectStore):
    """内容寻址、不可覆盖；canonical 与 quarantine 使用物理隔离前缀。"""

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

    def stage_parquet(
        self,
        request: CanonicalParquetStageRequest,
    ) -> StagedCanonicalArtifact:
        staging_key = f".staging/{uuid4()}.parquet.part"
        path = self._resolve(staging_key)
        row_count = sum(batch.num_rows for batch in request.batches)
        source_schema = request.batches[0].schema
        metadata = {
            b"wealth_quant.data_layer": request.data_layer.value.encode(),
            b"wealth_quant.contract_id": request.contract_id.encode(),
            b"wealth_quant.contract_version": str(request.contract_version).encode(),
            b"wealth_quant.contract_schema_hash": str(
                request.contract_schema_hash
            ).encode(),
            b"wealth_quant.contract_definition_hash": str(
                request.contract_definition_hash
            ).encode(),
            b"wealth_quant.partition_key_hash": str(
                request.partition_key_hash
            ).encode(),
        }
        if request.storage_policy_hash is not None:
            metadata[b"wealth_quant.storage_policy_hash"] = str(
                request.storage_policy_hash
            ).encode()
        schema = source_schema.with_metadata(metadata)
        try:
            writer = pq.ParquetWriter(
                path,
                schema,
                compression="zstd",
                use_dictionary=False,
                write_statistics=True,
                version="2.6",
            )
            try:
                for batch in request.batches:
                    table = pa.Table.from_batches([batch]).replace_schema_metadata(
                        metadata
                    )
                    writer.write_table(table)
            finally:
                writer.close()
            self._fsync_file(path)
            byte_size = path.stat().st_size
            if byte_size > request.max_bytes:
                raise CanonicalStorageError(
                    f"Parquet 超过 {request.max_bytes} 字节上限。"
                )
            file_hash = self._hash_file(path)
            object_key = self._content_key(
                disposition=request.disposition.value,
                kind="partitions",
                file_hash=file_hash,
                suffix=".parquet",
            )
            return StagedCanonicalArtifact(
                staging_key=staging_key,
                object_key=object_key,
                object_uri=f"{self._public_uri_prefix}/{object_key}",
                kind=CanonicalArtifactKind.PARQUET,
                disposition=request.disposition,
                file_hash=file_hash,
                byte_size=byte_size,
                row_count=row_count,
                arrow_schema_hash=arrow_schema_hash(source_schema),
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def stage_manifest(
        self,
        request: CanonicalManifestStageRequest,
    ) -> StagedCanonicalArtifact:
        if len(request.body) > request.max_bytes:
            raise CanonicalStorageError(
                f"partition manifest 超过 {request.max_bytes} 字节上限。"
            )
        staging_key = f".staging/{uuid4()}.manifest.part"
        path = self._resolve(staging_key)
        try:
            with path.open("xb") as stream:
                stream.write(request.body)
                stream.flush()
                os.fsync(stream.fileno())
            file_hash = ContentHash(
                f"sha256:{hashlib.sha256(request.body).hexdigest()}"
            )
            object_key = self._content_key(
                disposition=request.disposition.value,
                kind="manifests",
                file_hash=file_hash,
                suffix=".json",
            )
            return StagedCanonicalArtifact(
                staging_key=staging_key,
                object_key=object_key,
                object_uri=f"{self._public_uri_prefix}/{object_key}",
                kind=CanonicalArtifactKind.PARTITION_MANIFEST,
                disposition=request.disposition,
                file_hash=file_hash,
                byte_size=len(request.body),
                row_count=None,
                arrow_schema_hash=None,
            )
        except BaseException:
            path.unlink(missing_ok=True)
            raise

    def commit(
        self,
        staged: StagedCanonicalArtifact,
    ) -> CommittedCanonicalArtifact:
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
                raise CanonicalStorageError(
                    "暂存 artifact 丢失且不存在可复用的提交对象。"
                ) from None
            reused = True
        except OSError as error:
            raise CanonicalStorageError("canonical artifact 原子提交失败。") from error
        finally:
            source.unlink(missing_ok=True)
        self._verify(target, staged)
        self._fsync_directory(target.parent)
        return CommittedCanonicalArtifact(
            object_key=staged.object_key,
            object_uri=staged.object_uri,
            reused=reused,
        )

    def abort(self, staging_key: str) -> None:
        self._resolve(staging_key, require_staging=True).unlink(missing_ok=True)

    @staticmethod
    def _content_key(
        *,
        disposition: str,
        kind: str,
        file_hash: ContentHash,
        suffix: str,
    ) -> str:
        digest = file_hash.value.removeprefix("sha256:")
        return (
            f"{disposition}/{kind}/sha256/{digest[:2]}/{digest[2:4]}/"
            f"{digest}{suffix}"
        )

    def _verify(
        self,
        path: Path,
        staged: StagedCanonicalArtifact,
    ) -> None:
        if path.stat().st_size != staged.byte_size:
            raise CanonicalStorageError("artifact 提交后的 byte_size 已漂移。")
        if self._hash_file(path) != staged.file_hash:
            raise CanonicalStorageError("artifact 提交后的 SHA-256 已漂移。")

    @staticmethod
    def _hash_file(path: Path) -> ContentHash:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return ContentHash(f"sha256:{digest.hexdigest()}")

    def _resolve(self, key: str, *, require_staging: bool = False) -> Path:
        if not key or key.startswith(("/", "\\")) or ".." in Path(key).parts:
            raise CanonicalStorageError("canonical object key 非法。")
        if require_staging and not key.startswith(".staging/"):
            raise CanonicalStorageError("只能中止 staging key。")
        path = (self._root / key).resolve()
        if path != self._root and self._root not in path.parents:
            raise CanonicalStorageError("canonical object key 越过存储根目录。")
        return path

    @staticmethod
    def _fsync_file(path: Path) -> None:
        with path.open("rb") as stream:
            os.fsync(stream.fileno())

    @staticmethod
    def _fsync_directory(path: Path) -> None:
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
