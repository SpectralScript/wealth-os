import io

import pytest
from botocore.response import StreamingBody
from botocore.stub import Stubber

from app.artifacts.storage import (
    LocalObjectStorage,
    ObjectStorageError,
    S3ObjectStorage,
)
from app.core.config import Settings
from app.services.run_artifacts import build_result_artifact_payloads


def test_local_object_storage_round_trip_and_integrity(tmp_path) -> None:
    storage = LocalObjectStorage(str(tmp_path))
    content = b'{"result":"ok"}'

    storage.healthcheck()
    stored = storage.put_bytes(
        object_key="research/user/job/result.json.gz",
        content=content,
        media_type="application/json",
    )
    restored = storage.get_bytes(
        object_key=stored.object_key,
        max_bytes=1024,
        expected_sha256=stored.sha256,
    )

    assert restored == content
    assert stored.backend == "local"
    assert stored.size_bytes == len(content)


def test_local_object_storage_healthcheck_rejects_missing_root(tmp_path) -> None:
    storage = LocalObjectStorage(str(tmp_path / "missing"))

    with pytest.raises(ObjectStorageError, match="根目录不存在"):
        storage.healthcheck()


def test_local_object_storage_rejects_traversal_and_size_overflow(tmp_path) -> None:
    storage = LocalObjectStorage(str(tmp_path))

    with pytest.raises(ObjectStorageError):
        storage.put_bytes(
            object_key="../secret",
            content=b"secret",
            media_type="text/plain",
        )

    stored = storage.put_bytes(
        object_key="safe/result",
        content=b"12345",
        media_type="text/plain",
    )
    with pytest.raises(ObjectStorageError):
        storage.get_bytes(object_key=stored.object_key, max_bytes=4)


def test_strategy_validation_artifact_keeps_engine_comparison_evidence() -> None:
    payloads = build_result_artifact_payloads(
        "python_strategy_validation",
        {
            "engine": "wealthquant-walk-forward-validation-v2",
            "acceptance_status": "ready",
            "fold_count": 3,
            "minimum_folds": 3,
            "aggregate_metrics": {"total_return": "0.10"},
            "parameter_stability": {"score": "1"},
            "cost_stress": [],
            "engine_comparison": {
                "contract": "wealthquant-engine-comparison-v1",
                "status": "passed",
                "candidate_engine": "vectorbt-order-replay-v1",
            },
            "findings": [],
            "folds": [{"fold": 1}, {"fold": 2}, {"fold": 3}],
        },
    )

    artifact = next(item for item in payloads if item.kind == "strategy_validation")

    assert artifact.row_count == 3
    assert artifact.metadata["engine_comparison_status"] == "passed"
    assert isinstance(artifact.value, dict)
    assert artifact.value["engine_comparison"] == {
        "contract": "wealthquant-engine-comparison-v1",
        "status": "passed",
        "candidate_engine": "vectorbt-order-replay-v1",
    }


def test_vectorized_scan_artifacts_keep_target_weights_and_dual_path_evidence() -> None:
    payloads = build_result_artifact_payloads(
        "python_vectorized_scan",
        {
            "contract": "wealthquant-vectorized-target-weights-v1",
            "contract_status": "passed",
            "promotion_eligible": False,
            "best_parameters": {"lookback": 20},
            "sort_metric": "sharpe_ratio",
            "candidate_count": 2,
            "results": [{"fast_rank": 1}, {"fast_rank": 2}],
            "selected_target_weights": [
                {
                    "signal_date": "2026-05-11",
                    "weights": {"600000.SS": "0.5"},
                }
            ],
            "point_in_time_audit": {"status": "passed"},
            "signal_comparison": {"status": "passed"},
            "order_replay": {"status": "passed"},
            "cost_model": {"fast_stage": {"status": "screening_approximation"}},
            "findings": [],
            "disclosure": "全样本探索性扫描。",
        },
    )

    target_weights = next(item for item in payloads if item.kind == "target_weights")
    validation = next(
        item for item in payloads if item.kind == "dual_path_validation"
    )

    assert target_weights.row_count == 1
    assert target_weights.metadata["point_in_time_audit_status"] == "passed"
    assert validation.metadata == {
        "contract": "wealthquant-vectorized-target-weights-v1",
        "contract_status": "passed",
        "promotion_eligible": False,
    }


def test_s3_object_storage_uses_compatible_put_and_verified_get() -> None:
    settings = Settings(
        artifact_storage_backend="s3",
        artifact_s3_endpoint_url="http://minio:9000",
        artifact_s3_bucket="wealthquant-artifacts",
        artifact_s3_access_key="access",
        artifact_s3_secret_key="secret",
    )
    storage = S3ObjectStorage(settings)
    assert "artifact_s3_secret_key='secret'" not in repr(settings)
    assert "artifact_s3_secret_key=SecretStr('**********')" in repr(settings)
    content = b"compressed-artifact"
    with Stubber(storage.client) as stubber:
        stubber.add_response(
            "head_bucket",
            {},
            {"Bucket": "wealthquant-artifacts"},
        )
        storage.healthcheck()
        stubber.add_response(
            "put_object",
            {},
            {
                "Bucket": "wealthquant-artifacts",
                "Key": "research/run/result.json.gz",
                "Body": content,
                "ContentType": "application/json",
                "ContentEncoding": "gzip",
                "Metadata": {
                    "sha256": (
                        "aaabffe7c4a7f883e3aeff22bc5a99b5f47e14762b6715b55a2968913f1a5d12"
                    )
                },
            },
        )
        stored = storage.put_bytes(
            object_key="research/run/result.json.gz",
            content=content,
            media_type="application/json",
            content_encoding="gzip",
        )
        stubber.add_response(
            "get_object",
            {
                "ContentLength": len(content),
                "Body": StreamingBody(io.BytesIO(content), len(content)),
            },
            {
                "Bucket": "wealthquant-artifacts",
                "Key": "research/run/result.json.gz",
            },
        )
        restored = storage.get_bytes(
            object_key=stored.object_key,
            max_bytes=1024,
            expected_sha256=stored.sha256,
        )

    assert restored == content
