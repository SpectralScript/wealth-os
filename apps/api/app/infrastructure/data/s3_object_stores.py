"""S3 兼容的不可变数据平台对象存储适配器。"""

from __future__ import annotations

import hashlib
import os
import tempfile
from collections.abc import Iterable, Mapping
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import pyarrow as pa
import pyarrow.parquet as pq
from botocore.exceptions import BotoCoreError, ClientError

from app.application.data.commands.canonical_commit import (
    CanonicalArtifactKind,
    CanonicalManifestStageRequest,
    CanonicalParquetStageRequest,
    CanonicalStorageError,
    CommittedCanonicalArtifact,
    StagedCanonicalArtifact,
)
from app.application.data.commands.raw_ingestion import (
    CommittedRawObject,
    RawObjectStageRequest,
    RawObjectStoreError,
    RawObjectTooLargeError,
    StagedRawObject,
)
from app.application.data.commands.snapshot_release import (
    CommittedSnapshotManifest,
    SnapshotManifestStageRequest,
    SnapshotStorageError,
    StagedSnapshotManifest,
)
from app.application.data.contract_preflight import arrow_schema_hash
from app.application.data.exports import (
    AssetExportFormat,
    AssetExportStorageError,
    AssetExportWrite,
    CommittedAssetExport,
)
from app.application.data.querying import QueryExecutionError
from app.domain.data import ContentHash


class S3Client(Protocol):
    def put_object(self, **kwargs: object) -> Mapping[str, object]: ...

    def get_object(self, **kwargs: object) -> Mapping[str, object]: ...

    def delete_object(self, **kwargs: object) -> Mapping[str, object]: ...


class ImmutableObjectBackend(Protocol):
    """本地文件系统与 S3 共用的不可变对象后端端口。"""

    @property
    def public_uri_prefix(self) -> str: ...

    def uri(self, object_key: str) -> str: ...

    def object_key(self, object_uri: str) -> str: ...

    def stage(
        self,
        body: bytes,
        *,
        suffix: str,
        media_type: str,
        content_encoding: str | None = None,
    ) -> str: ...

    def promote(
        self,
        *,
        staging_key: str,
        object_key: str,
        expected_hash: ContentHash,
        expected_size: int,
        media_type: str,
        content_encoding: str | None = None,
    ) -> bool: ...

    def read(
        self,
        object_key: str,
        *,
        max_bytes: int,
        expected_hash: ContentHash | None = None,
        expected_size: int | None = None,
    ) -> bytes: ...

    def delete(self, object_key: str) -> None: ...


@runtime_checkable
class _ReadableBody(Protocol):
    def read(self, amount: int) -> bytes: ...

    def close(self) -> None: ...


class S3ImmutableObjectBackend:
    """以 staging + 条件 Put 实现内容对象的不可覆盖提交。"""

    def __init__(
        self,
        client: S3Client,
        *,
        bucket: str,
        public_uri_prefix: str,
    ) -> None:
        if not isinstance(bucket, str) or not bucket.strip():
            raise ValueError("S3 bucket 不能为空。")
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
        self._client = client
        self._bucket = bucket
        self._public_uri_prefix = public_uri_prefix.rstrip("/")

    @property
    def public_uri_prefix(self) -> str:
        return self._public_uri_prefix

    def uri(self, object_key: str) -> str:
        _validate_key(object_key)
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
            raise ValueError("object_uri 不属于已配置 S3 数据存储。")
        base_path = prefix.path.rstrip("/")
        decoded = unquote(parsed.path)
        expected = f"{base_path}/" if base_path else "/"
        if not decoded.startswith(expected):
            raise ValueError("object_uri 越过已配置 S3 前缀。")
        key = decoded.removeprefix(expected)
        _validate_key(key)
        return key

    def stage(
        self,
        body: bytes,
        *,
        suffix: str,
        media_type: str,
        content_encoding: str | None = None,
    ) -> str:
        key = f".staging/{uuid4()}{suffix}.part"
        arguments: dict[str, object] = {
            "Bucket": self._bucket,
            "Key": key,
            "Body": body,
            "ContentType": media_type,
            "Metadata": {"sha256": hashlib.sha256(body).hexdigest()},
        }
        if content_encoding:
            arguments["ContentEncoding"] = content_encoding
        try:
            self._client.put_object(**arguments)
        except (BotoCoreError, ClientError, OSError) as exc:
            raise OSError("S3 staging 写入失败。") from exc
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
        _validate_key(staging_key, require_staging=True)
        _validate_key(object_key)
        body = self.read(
            staging_key,
            max_bytes=expected_size,
            expected_hash=expected_hash,
            expected_size=expected_size,
        )
        arguments: dict[str, object] = {
            "Bucket": self._bucket,
            "Key": object_key,
            "Body": body,
            "ContentType": media_type,
            "IfNoneMatch": "*",
            "Metadata": {
                "sha256": expected_hash.value.removeprefix("sha256:"),
                "immutable": "true",
            },
        }
        if content_encoding:
            arguments["ContentEncoding"] = content_encoding
        reused = False
        try:
            self._client.put_object(**arguments)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code not in {"PreconditionFailed", "412", "ConditionalRequestConflict"}:
                raise OSError("S3 immutable object 提交失败。") from exc
            reused = True
        except (BotoCoreError, OSError) as exc:
            raise OSError("S3 immutable object 提交失败。") from exc
        self.read(
            object_key,
            max_bytes=expected_size,
            expected_hash=expected_hash,
            expected_size=expected_size,
        )
        self.delete(staging_key)
        return reused

    def read(
        self,
        object_key: str,
        *,
        max_bytes: int,
        expected_hash: ContentHash | None = None,
        expected_size: int | None = None,
    ) -> bytes:
        _validate_key(object_key)
        if isinstance(max_bytes, bool) or max_bytes < 1:
            raise ValueError("max_bytes 必须是正整数。")
        try:
            response = self._client.get_object(
                Bucket=self._bucket,
                Key=object_key,
            )
            raw_length = response.get("ContentLength", 0)
            if isinstance(raw_length, bool) or not isinstance(raw_length, int):
                raise TypeError("S3 ContentLength 类型无效。")
            length = raw_length
            stream = response["Body"]
            if not isinstance(stream, _ReadableBody):
                raise TypeError("S3 Body 类型无效。")
            if length > max_bytes:
                stream.close()
                raise OSError("S3 对象超过读取上限。")
            value = stream.read(max_bytes + 1)
            stream.close()
        except OSError:
            raise
        except (BotoCoreError, ClientError, KeyError, TypeError, ValueError) as exc:
            raise OSError("S3 对象读取失败。") from exc
        if not isinstance(value, (bytes, bytearray)) or len(value) > max_bytes:
            raise OSError("S3 对象正文无效或超过读取上限。")
        body = bytes(value)
        actual = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")
        if expected_size is not None and len(body) != expected_size:
            raise OSError("S3 对象 byte_size 与提交证据不一致。")
        if expected_hash is not None and actual != expected_hash:
            raise OSError("S3 对象 SHA-256 与提交证据不一致。")
        return body

    def delete(self, object_key: str) -> None:
        _validate_key(object_key)
        try:
            self._client.delete_object(Bucket=self._bucket, Key=object_key)
        except (BotoCoreError, ClientError, OSError) as exc:
            raise OSError("S3 对象删除失败。") from exc


class S3RawObjectStore:
    def __init__(self, backend: ImmutableObjectBackend) -> None:
        self._backend = backend

    def stage(self, request: RawObjectStageRequest) -> StagedRawObject:
        body = _bounded_body(
            request.body,
            max_bytes=request.max_bytes,
            too_large=RawObjectTooLargeError,
        )
        digest = hashlib.sha256(body).hexdigest()
        identity_digest = hashlib.sha256(
            "\0".join(
                (
                    digest,
                    request.media_type,
                    request.content_encoding,
                    request.retention_class.value,
                )
            ).encode()
        ).hexdigest()
        object_key = (
            f"raw/sha256/{digest[:2]}/{digest[2:4]}/"
            f"{digest}-{identity_digest[:16]}.bin"
        )
        try:
            staging_key = self._backend.stage(
                body,
                suffix=".raw",
                media_type=request.media_type,
                content_encoding=request.content_encoding,
            )
        except OSError as exc:
            raise RawObjectStoreError(str(exc)) from exc
        return StagedRawObject(
            staging_key=staging_key,
            object_key=object_key,
            object_uri=self._backend.uri(object_key),
            sha256=ContentHash(f"sha256:{digest}"),
            byte_size=len(body),
            media_type=request.media_type,
            content_encoding=request.content_encoding,
            retention_class=request.retention_class,
        )

    def commit(self, staged: StagedRawObject) -> CommittedRawObject:
        try:
            reused = self._backend.promote(
                staging_key=staged.staging_key,
                object_key=staged.object_key,
                expected_hash=staged.sha256,
                expected_size=staged.byte_size,
                media_type=staged.media_type,
                content_encoding=staged.content_encoding,
            )
        except OSError as exc:
            raise RawObjectStoreError(str(exc)) from exc
        return CommittedRawObject(staged.object_key, staged.object_uri, reused)

    def abort(self, staging_key: str) -> None:
        try:
            self._backend.delete(staging_key)
        except OSError:
            return

    def delete(self, object_key: str) -> None:
        try:
            self._backend.delete(object_key)
        except OSError as exc:
            raise RawObjectStoreError(str(exc)) from exc


class S3CanonicalObjectStore:
    def __init__(self, backend: ImmutableObjectBackend) -> None:
        self._backend = backend

    def stage_parquet(
        self,
        request: CanonicalParquetStageRequest,
    ) -> StagedCanonicalArtifact:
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
        sink = pa.BufferOutputStream()
        schema = request.batches[0].schema.with_metadata(metadata)
        writer = pq.ParquetWriter(
            sink,
            schema,
            compression="zstd",
            use_dictionary=False,
            write_statistics=True,
            version="2.6",
        )
        try:
            for batch in request.batches:
                writer.write_table(
                    pa.Table.from_batches((batch,)).replace_schema_metadata(metadata)
                )
        finally:
            writer.close()
        body = sink.getvalue().to_pybytes()
        if len(body) > request.max_bytes:
            raise CanonicalStorageError(
                f"Parquet 超过 {request.max_bytes} 字节上限。"
            )
        return self._stage(
            body,
            disposition=request.disposition.value,
            kind="partitions",
            suffix=".parquet",
            media_type="application/vnd.apache.parquet",
            artifact_kind=CanonicalArtifactKind.PARQUET,
            request=request,
        )

    def stage_manifest(
        self,
        request: CanonicalManifestStageRequest,
    ) -> StagedCanonicalArtifact:
        if len(request.body) > request.max_bytes:
            raise CanonicalStorageError(
                f"partition manifest 超过 {request.max_bytes} 字节上限。"
            )
        return self._stage(
            request.body,
            disposition=request.disposition.value,
            kind="manifests",
            suffix=".json",
            media_type="application/json",
            artifact_kind=CanonicalArtifactKind.PARTITION_MANIFEST,
            request=request,
        )

    def _stage(
        self,
        body: bytes,
        *,
        disposition: str,
        kind: str,
        suffix: str,
        media_type: str,
        artifact_kind: CanonicalArtifactKind,
        request: CanonicalParquetStageRequest | CanonicalManifestStageRequest,
    ) -> StagedCanonicalArtifact:
        file_hash = ContentHash(f"sha256:{hashlib.sha256(body).hexdigest()}")
        digest = file_hash.value.removeprefix("sha256:")
        object_key = (
            f"{disposition}/{kind}/sha256/{digest[:2]}/{digest[2:4]}/"
            f"{digest}{suffix}"
        )
        try:
            staging_key = self._backend.stage(
                body,
                suffix=suffix,
                media_type=media_type,
            )
        except OSError as exc:
            raise CanonicalStorageError(str(exc)) from exc
        parquet = (
            request
            if isinstance(request, CanonicalParquetStageRequest)
            else None
        )
        return StagedCanonicalArtifact(
            staging_key=staging_key,
            object_key=object_key,
            object_uri=self._backend.uri(object_key),
            kind=artifact_kind,
            disposition=request.disposition,
            file_hash=file_hash,
            byte_size=len(body),
            row_count=(
                sum(batch.num_rows for batch in parquet.batches)
                if parquet is not None
                else None
            ),
            arrow_schema_hash=(
                arrow_schema_hash(parquet.batches[0].schema)
                if parquet is not None
                else None
            ),
        )

    def commit(
        self,
        staged: StagedCanonicalArtifact,
    ) -> CommittedCanonicalArtifact:
        media_type = (
            "application/vnd.apache.parquet"
            if staged.kind is CanonicalArtifactKind.PARQUET
            else "application/json"
        )
        try:
            reused = self._backend.promote(
                staging_key=staged.staging_key,
                object_key=staged.object_key,
                expected_hash=staged.file_hash,
                expected_size=staged.byte_size,
                media_type=media_type,
            )
        except OSError as exc:
            raise CanonicalStorageError(str(exc)) from exc
        return CommittedCanonicalArtifact(
            object_key=staged.object_key,
            object_uri=staged.object_uri,
            reused=reused,
        )

    def abort(self, staging_key: str) -> None:
        try:
            self._backend.delete(staging_key)
        except OSError:
            return


class S3SnapshotManifestStore:
    def __init__(self, backend: ImmutableObjectBackend) -> None:
        self._backend = backend

    def stage(
        self,
        request: SnapshotManifestStageRequest,
    ) -> StagedSnapshotManifest:
        if len(request.body) > request.max_bytes:
            raise SnapshotStorageError(
                f"Snapshot manifest 超过 {request.max_bytes} 字节上限。"
            )
        actual = ContentHash(
            f"sha256:{hashlib.sha256(request.body).hexdigest()}"
        )
        if actual != request.expected_hash:
            raise SnapshotStorageError("Snapshot manifest SHA-256 与预期不一致。")
        digest = actual.value.removeprefix("sha256:")
        object_key = (
            f"snapshots/manifests/sha256/{digest[:2]}/{digest[2:4]}/"
            f"{digest}.json"
        )
        try:
            staging_key = self._backend.stage(
                request.body,
                suffix=".snapshot.json",
                media_type="application/json",
            )
        except OSError as exc:
            raise SnapshotStorageError(str(exc)) from exc
        return StagedSnapshotManifest(
            staging_key=staging_key,
            object_key=object_key,
            object_uri=self._backend.uri(object_key),
            manifest_hash=actual,
            byte_size=len(request.body),
        )

    def commit(
        self,
        staged: StagedSnapshotManifest,
    ) -> CommittedSnapshotManifest:
        try:
            reused = self._backend.promote(
                staging_key=staged.staging_key,
                object_key=staged.object_key,
                expected_hash=staged.manifest_hash,
                expected_size=staged.byte_size,
                media_type="application/json",
            )
        except OSError as exc:
            raise SnapshotStorageError(str(exc)) from exc
        return CommittedSnapshotManifest(
            object_key=staged.object_key,
            object_uri=staged.object_uri,
            reused=reused,
        )

    def abort(self, staging_key: str) -> None:
        try:
            self._backend.delete(staging_key)
        except OSError:
            return


class S3AssetExportStore:
    def __init__(self, backend: ImmutableObjectBackend) -> None:
        self._backend = backend

    def publish_immutable(self, write: AssetExportWrite) -> CommittedAssetExport:
        suffix = ".arrow" if write.format is AssetExportFormat.ARROW_IPC else ".parquet"
        media_type = (
            "application/vnd.apache.arrow.file"
            if write.format is AssetExportFormat.ARROW_IPC
            else "application/vnd.apache.parquet"
        )
        base = f"exports/{write.snapshot_id}/{write.export_id}"
        object_key = f"{base}/data{suffix}"
        manifest_key = f"{base}/manifest.json"
        try:
            artifact_stage = self._backend.stage(
                write.artifact,
                suffix=suffix,
                media_type=media_type,
            )
            manifest_stage = self._backend.stage(
                write.manifest,
                suffix=".json",
                media_type="application/json",
            )
            artifact_reused = self._backend.promote(
                staging_key=artifact_stage,
                object_key=object_key,
                expected_hash=write.artifact_hash,
                expected_size=len(write.artifact),
                media_type=media_type,
            )
            manifest_reused = self._backend.promote(
                staging_key=manifest_stage,
                object_key=manifest_key,
                expected_hash=write.manifest_hash,
                expected_size=len(write.manifest),
                media_type="application/json",
            )
        except OSError as exc:
            raise AssetExportStorageError(str(exc)) from exc
        return CommittedAssetExport(
            object_uri=self._backend.uri(object_key),
            manifest_uri=self._backend.uri(manifest_key),
            reused=artifact_reused and manifest_reused,
        )


class S3CanonicalObjectLocator:
    """把受控对象 URI 下载到有界、校验后由 DuckDB 只读打开的缓存。"""

    def __init__(
        self,
        backend: ImmutableObjectBackend,
        cache_root: Path,
        *,
        max_object_bytes: int,
    ) -> None:
        if isinstance(max_object_bytes, bool) or max_object_bytes < 1024:
            raise ValueError("max_object_bytes 不能小于 1024。")
        self._backend = backend
        self._root = cache_root.resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        parsed = urlsplit(backend.public_uri_prefix)
        self._scheme = parsed.scheme
        self._netloc = parsed.netloc
        self._path_prefix = parsed.path.rstrip("/")
        self._max_object_bytes = max_object_bytes

    def resolve(self, object_uri: str) -> Path:
        key = self._object_key(object_uri)
        cache_key = hashlib.sha256(key.encode()).hexdigest()
        destination = self._root / cache_key[:2] / f"{cache_key}.parquet"
        if destination.is_file():
            return destination
        try:
            body = self._backend.read(key, max_bytes=self._max_object_bytes)
        except OSError as exc:
            raise QueryExecutionError(str(exc)) from exc
        destination.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(
            prefix=".canonical-",
            dir=destination.parent,
        )
        try:
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
            try:
                os.link(temporary, destination)
            except FileExistsError:
                pass
        finally:
            Path(temporary).unlink(missing_ok=True)
        return destination

    def _object_key(self, object_uri: str) -> str:
        try:
            key = self._backend.object_key(object_uri)
        except ValueError as exc:
            raise QueryExecutionError(str(exc)) from exc
        return key


def _bounded_body(
    chunks: Iterable[bytes],
    *,
    max_bytes: int,
    too_large: type[Exception],
) -> bytes:
    body = bytearray()
    for chunk in chunks:
        if not isinstance(chunk, bytes):
            raise TypeError("对象正文流只能产生 bytes。")
        body.extend(chunk)
        if len(body) > max_bytes:
            raise too_large(f"对象超过 {max_bytes} 字节上限。")
    return bytes(body)


def _validate_key(key: str, *, require_staging: bool = False) -> None:
    if not isinstance(key, str):
        raise ValueError("S3 object key 非法。")
    value = PurePosixPath(key)
    if (
        value.is_absolute()
        or not value.parts
        or any(part in {"", ".", ".."} for part in value.parts)
    ):
        raise ValueError("S3 object key 非法。")
    if require_staging and value.parts[0] != ".staging":
        raise ValueError("只能提交 staging key。")


__all__ = (
    "ImmutableObjectBackend",
    "S3AssetExportStore",
    "S3CanonicalObjectLocator",
    "S3CanonicalObjectStore",
    "S3Client",
    "S3ImmutableObjectBackend",
    "S3RawObjectStore",
    "S3SnapshotManifestStore",
)
