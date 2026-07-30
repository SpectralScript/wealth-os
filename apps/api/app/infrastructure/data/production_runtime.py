"""production 数据访问、Source 探测和对象存储装配。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import cast

import boto3
from botocore.client import Config

from app.application.data import (
    AssetCheckRunner,
    AuditedAssetExporter,
    DataAccessService,
    DataPlaneTaskExecutor,
    DataPlatformUnitOfWorkFactory,
    QueryConsumptionRecorder,
    RepositorySnapshotResolver,
    UnifiedDataQueryService,
)
from app.core.config import Settings
from app.infrastructure.data.duckdb_query_port import (
    DuckDBPointInTimeQueryPort,
    DuckDBSnapshotQueryPort,
)
from app.infrastructure.data.execution import (
    ProductionDataPlaneTaskExecutor,
)
from app.infrastructure.data.production_registries import (
    build_production_check_registry,
    build_production_connector_registry,
    build_production_transform_registry,
)
from app.infrastructure.data.query_receipt_signer import Ed25519QueryReceiptSigner
from app.infrastructure.data.s3_object_stores import (
    S3AssetExportStore,
    S3CanonicalObjectLocator,
    S3Client,
    S3ImmutableObjectBackend,
)
from app.infrastructure.data.source_probe_gateway import ConnectorSourceProbeGateway
from app.infrastructure.data.vault_credentials import (
    HashiCorpVaultCredentialResolver,
)


class DataPlatformRuntimeConfigurationError(RuntimeError):
    """production 数据面缺少强制安全配置。"""


def build_s3_data_object_backend(
    settings: Settings,
    *,
    client: S3Client | None = None,
) -> S3ImmutableObjectBackend:
    if settings.artifact_storage_backend != "s3":
        raise DataPlatformRuntimeConfigurationError(
            "production 数据面要求 ARTIFACT_STORAGE_BACKEND=s3。"
        )
    if client is None:
        client = cast(
            S3Client,
            boto3.client(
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
                    connect_timeout=2,
                    read_timeout=10,
                    retries={"max_attempts": 3, "mode": "standard"},
                ),
            ),
        )
    return S3ImmutableObjectBackend(
        client,
        bucket=settings.artifact_s3_bucket,
        public_uri_prefix=settings.data_object_public_uri_prefix,
    )


def build_production_data_access_service(
    *,
    settings: Settings,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    backend: S3ImmutableObjectBackend | None = None,
) -> DataAccessService:
    selected_backend = backend or build_s3_data_object_backend(settings)
    secret = settings.data_query_receipt_signing_secret
    if secret is None:
        raise DataPlatformRuntimeConfigurationError(
            "production 查询必须配置 DATA_QUERY_RECEIPT_SIGNING_SECRET。"
        )
    signing_seed = hashlib.sha256(secret.get_secret_value().encode()).digest()
    signer = Ed25519QueryReceiptSigner(
        key_id="production/data-platform/query-receipt/v1",
        private_key_bytes=signing_seed,
    )
    locator = S3CanonicalObjectLocator(
        selected_backend,
        Path(settings.data_query_cache_root),
        max_object_bytes=settings.artifact_download_limit_bytes,
    )
    query_service = UnifiedDataQueryService(
        resolver=RepositorySnapshotResolver(
            uow_factory=unit_of_work_factory,
        ),
        snapshot_query_port=DuckDBSnapshotQueryPort(locator=locator),
        point_in_time_query_port=DuckDBPointInTimeQueryPort(locator=locator),
        consumption_recorder=QueryConsumptionRecorder(
            uow_factory=unit_of_work_factory,
            signer=signer,
        ),
    )
    return DataAccessService(
        uow_factory=unit_of_work_factory,
        query_service=query_service,
        export_port=AuditedAssetExporter(
            store=S3AssetExportStore(selected_backend),
            signature_verifier=signer,
        ),
    )


def build_production_source_probe_gateway(
    *,
    settings: Settings,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    backend: S3ImmutableObjectBackend | None = None,
) -> ConnectorSourceProbeGateway:
    if settings.data_vault_url is None or settings.data_vault_token is None:
        raise DataPlatformRuntimeConfigurationError(
            "production Source 探测必须配置 DATA_VAULT_URL 与 DATA_VAULT_TOKEN。"
        )
    selected_backend = backend or build_s3_data_object_backend(settings)
    return ConnectorSourceProbeGateway(
        unit_of_work_factory=unit_of_work_factory,
        connector_registry=build_production_connector_registry(selected_backend),
        credential_resolver=HashiCorpVaultCredentialResolver(
            base_url=settings.data_vault_url,
            token=settings.data_vault_token.get_secret_value(),
            timeout_seconds=settings.data_vault_timeout_seconds,
        ),
    )


def build_production_data_plane_executor(
    *,
    settings: Settings,
    unit_of_work_factory: DataPlatformUnitOfWorkFactory,
    backend: S3ImmutableObjectBackend | None = None,
) -> DataPlaneTaskExecutor:
    if settings.data_vault_url is None or settings.data_vault_token is None:
        raise DataPlatformRuntimeConfigurationError(
            "production Data Worker 必须配置 DATA_VAULT_URL 与 DATA_VAULT_TOKEN。"
        )
    selected_backend = backend or build_s3_data_object_backend(settings)
    return ProductionDataPlaneTaskExecutor(
        unit_of_work_factory=unit_of_work_factory,
        backend=selected_backend,
        connector_registry=build_production_connector_registry(selected_backend),
        transform_registry=build_production_transform_registry(),
        check_runner=AssetCheckRunner(build_production_check_registry()),
        credential_resolver=HashiCorpVaultCredentialResolver(
            base_url=settings.data_vault_url,
            token=settings.data_vault_token.get_secret_value(),
            timeout_seconds=settings.data_vault_timeout_seconds,
        ),
        max_object_bytes=settings.artifact_download_limit_bytes,
    )


__all__ = (
    "DataPlatformRuntimeConfigurationError",
    "build_production_data_access_service",
    "build_production_data_plane_executor",
    "build_production_source_probe_gateway",
    "build_s3_data_object_backend",
)
