"""调用公共 RawReadPlan 与标准发布；宿主日志只记录冻结计划引用。"""

from __future__ import annotations

import json
import os
import re
import stat
from datetime import date
from pathlib import Path
from typing import Any

from app.application.quant_gateway import QuantGatewayArtifactError, QuantGatewayInputError
from app.domain.factor_observation_scope import observation_limits
from app.domain.risk_execution import canonical


def workspace_root(root: Path, key: str) -> Path:
    if not key:
        return root
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise QuantGatewayInputError("受管准备目录身份无效。")
    selected = root / "preparations" / key
    if any(p.is_symlink() for p in (selected, *selected.parents)):
        raise QuantGatewayArtifactError("受管准备目录不能包含符号链接。")
    return selected


def preflight(root: Path, *, expanded: bool = False) -> None:
    """遍历宿主目录项并 fail closed；不解释库文件名、索引或 manifest。"""
    # 大范围仍按受管目录、单文件和累计预算限界。
    max_entries = 2048 if expanded else 256
    max_bytes = 64 * 1024 * 1024 if expanded else 16 * 1024 * 1024
    pending = [root]
    count = total = 0
    while pending:
        path = pending.pop()
        info = path.lstat()
        count += 1
        if count > max_entries or stat.S_ISLNK(info.st_mode):
            raise QuantGatewayArtifactError("准备目录条目数或类型超出受管边界。")
        if stat.S_ISDIR(info.st_mode):
            for child in path.iterdir():
                if count + len(pending) >= max_entries:
                    raise QuantGatewayArtifactError("准备目录条目数超过 256。")
                pending.append(child)
        elif stat.S_ISREG(info.st_mode):
            total += info.st_size
            if info.st_size > 8 * 1024 * 1024 or total > max_bytes:
                raise QuantGatewayArtifactError("准备目录超过 16 MiB 受管预算。")
        else:
            raise QuantGatewayArtifactError("准备目录包含非普通文件。")


def prepare(root: Path, values: dict[str, Any], identity: str) -> dict[str, object]:
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.artifacts import ArtifactKind, ArtifactRef
    from wealth_quant.data import RawDataRequest, RawReadPlan

    from app.infrastructure.wealth_quant.fixed_data import describe

    if "plan_ids" in values:
        return prepare_bundle(root, values, identity)

    if values["execution_environment_id"] != identity:
        raise QuantGatewayInputError("准备输入与量化源码环境不一致。")
    selected = workspace_root(root, values["workspace_key"])
    if not selected.is_dir():
        raise QuantGatewayInputError("未提供该范围的受管原始归档，不能发起在线采集。")
    preflight(selected)
    plan_path = selected / "preparation-plan.json"
    request = RawDataRequest(
        "daily_prices",
        tuple(values["symbols"]),
        date.fromisoformat(values["start"]),
        date.fromisoformat(values["end"]),
    )
    binding = {"workspace_key": values["workspace_key"], "execution_environment_id": identity}
    config = WorkspaceConfig(
        root=selected, raw_maximum_age=None, environment={"execution_environment_id": identity}
    )
    with open_workspace(config) as opened:
        if plan_path.exists():
            if plan_path.stat().st_size > 2048:
                raise QuantGatewayArtifactError("准备计划接收凭据超过预算。")
            saved = json.loads(plan_path.read_text())
            if saved.get("binding") != binding or set(saved) != {
                "binding",
                "plan_id",
                "plan_artifact",
            }:
                raise QuantGatewayArtifactError("准备计划接收凭据不属于当前冻结输入。")
            reference = ArtifactRef.from_dict(saved["plan_artifact"])
            if reference.byte_count > 16384 or reference.kind != ArtifactKind.DIAGNOSTICS:
                raise QuantGatewayArtifactError("冻结计划制品超过恢复预算。")
            frozen = RawReadPlan.from_value(json.loads(opened.artifacts.read_bytes(reference)))
            if str(frozen.plan_id) != saved["plan_id"]:
                raise QuantGatewayArtifactError("冻结计划身份不一致。")
            plan = opened.raw.read_plan(frozen.plan_id)
        else:
            try:
                plan = opened.raw.prepare(request, mode="cache_only")
            except LookupError as error:
                raise QuantGatewayInputError(
                    "原始归档未覆盖该证券或月份；请先提供受管归档后提交新任务。"
                ) from error
            packet = canonical(plan.to_canonical_value()).encode()
            if len(packet) > 16384:
                raise QuantGatewayArtifactError("冻结计划超过 16 KiB 恢复预算。")
            reference = opened.artifacts.put_bytes(
                ArtifactKind.DIAGNOSTICS,
                packet,
                media_type="application/json",
                created_at=min(s.record.observed_at for s in plan.slices),
                metadata={"contract": "wealth-os.preparation-plan/v1", **binding},
            )
            # 受管日志只保存公共制品引用；计划正文由公共 writer/reader 编解码和验真。
            saved = canonical(
                {
                    "binding": binding,
                    "plan_id": str(plan.plan_id),
                    "plan_artifact": {
                        "artifact_hash": str(reference.artifact_hash),
                        "manifest_hash": str(reference.manifest_hash),
                        "kind": reference.kind.value,
                        "media_type": reference.media_type,
                        "byte_count": reference.byte_count,
                        "locator": reference.locator,
                    },
                }
            )
            temporary = plan_path.with_suffix(".pending")
            with temporary.open("w") as stream:
                stream.write(saved)
                stream.flush()
                os.fsync(stream.fileno())
            temporary.replace(plan_path)
            descriptor = os.open(selected, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        plan = opened.raw.read_plan(plan.plan_id)
        if plan.request != request or len(plan.slices) > 2:
            raise QuantGatewayArtifactError("固定原始计划与准备请求范围不一致或超出预算。")
        publication = opened.raw.publish(plan)
        version_id = str(publication.version.version_id)
        detail = describe(opened.data, version_id, identity)
        if (
            detail.data_name != "daily_prices"
            or detail.kind != "standard"
            or detail.history_mode != "current_restated"
            or detail.physical_rows > 62
            or detail.encoded_bytes > 8 * 1024 * 1024
            or detail.partition_count > 2
            or set(detail.source_names) != {"tushare"}
        ):
            raise QuantGatewayArtifactError("公共准备结果未满足本轮数据与资源契约。")
    preflight(selected)
    return {
        "contract": "wealth-os.data-preparation/v1",
        "workspace_key": values["workspace_key"],
        "plan_id": str(plan.plan_id),
        "version_id": version_id,
        "data_name": "daily_prices",
        "history_mode": detail.history_mode,
        "source_identity": identity,
        "physical_rows": detail.physical_rows,
    }


def prepare_bundle(root: Path, values: dict[str, Any], identity: str) -> dict[str, object]:
    """从受管目录恢复原始计划和已发布的报告标准事实。"""
    from wealth_quant import WorkspaceConfig, open_workspace
    from wealth_quant.data import DataVersionId, Query, RevisionView

    from app.infrastructure.wealth_quant.fixed_data import describe

    if values["execution_environment_id"] != identity:
        raise QuantGatewayInputError("准备输入与源码身份不一致。")
    selected = workspace_root(root, values["workspace_key"])
    if not selected.is_dir():
        raise QuantGatewayInputError("固定输入组的完整归档尚未安装。")
    limits = observation_limits(values.get("observation_profile"))
    expanded = values.get("observation_profile") is not None
    preflight(selected, expanded=expanded)
    prepared: dict[str, dict[str, str | None]] = {}
    config = WorkspaceConfig(
        root=selected, raw_maximum_age=None, environment={"execution_environment_id": identity}
    )
    with open_workspace(config) as opened:
        plans = {
            name: opened.raw.read_plan(identifier)
            for name, identifier in sorted(values["plan_ids"].items())
        }
        output_start = date.fromisoformat(values["start"])
        output_end = date.fromisoformat(values["end"])
        warmup_start = plans["daily_prices"].request.start
        for name, plan in plans.items():
            request = plan.request
            identifier = values["plan_ids"][name]
            if (
                request.start is None
                or request.end is None
                or request.data_name != name
                or str(plan.plan_id) != identifier
                or len(plan.slices) > limits.raw_slices
                or not 0 < (request.end - request.start).days <= limits.preparation_days
                or (name != "trading_calendar" and set(request.entities) != set(values["symbols"]))
                or (name == "trading_calendar" and not set(request.entities) <= {"SSE", "SZSE"})
                or (
                    name == "daily_prices"
                    and (request.start > output_start or request.end != output_end)
                )
                or (
                    warmup_start is not None
                    and name in {"trading_calendar", "adjustment_factors"}
                    and (request.start > warmup_start or request.end < output_end)
                )
            ):
                raise QuantGatewayInputError("固定公共计划与资产、证券或预热范围预算不一致。")
            published = opened.raw.publish(plan)
            version_id = str(published.version.version_id)
            detail = describe(opened.data, version_id, identity)
            if (
                detail.kind != "standard"
                or detail.data_name != name
                or detail.encoded_bytes > 8 * 1024 * 1024
                or detail.physical_rows > 2000
                or detail.partition_count > limits.partitions
                or set(detail.source_names) != {"tushare"}
                or (name == "daily_prices" and detail.physical_rows > limits.price_rows)
            ):
                raise QuantGatewayArtifactError("输入依赖发布结果超过准入规格或预算。")
            prepared[name] = {"version_id": version_id, "plan_id": identifier}
        for name, identifier in values.get("fixed_versions", {}).items():
            detail = describe(opened.data, identifier, identity)
            if (
                detail.kind != "standard"
                or detail.data_name != name
                or detail.encoded_bytes > 8 * 1024 * 1024
                or detail.physical_rows > 2000
                or detail.partition_count > limits.partitions
                or set(detail.source_names) != {"tushare"}
            ):
                raise QuantGatewayArtifactError("已发布报告与冻结的数据类型、来源或预算不同。")
            # 扫描整个固定报告的证券，避免先过滤后把其他证券登记进授权组。
            query = Query(
                DataVersionId(identifier),
                revision_view=RevisionView.PHYSICAL_HISTORY,
                columns=("symbol",),
                maximum_rows=2000,
            )
            with opened.data.query(query, maximum_scan_bytes=8 * 1024 * 1024).batches as reader:
                reported = set(reader.read_all()["symbol"].to_pylist())
            if not reported or not reported <= set(values["symbols"]):
                raise QuantGatewayInputError("已发布报告的证券超出冻结授权范围。")
            prepared[name] = {"version_id": identifier, "plan_id": None}
        if values.get("fixed_dataset_id"):
            fixed = opened.datasets.load(values["fixed_dataset_id"])
            manifest = fixed.manifest
            if manifest is None:
                raise QuantGatewayArtifactError("已发布 Dataset 缺少固定快照。")
            expected = {(name, row["version_id"]) for name, row in prepared.items()}
            actual = {
                (version.data_name, str(version.version_id))
                for version in manifest.versions
                if str(version.spec.kind) == "standard"
            }
            if (
                actual != expected
                or manifest.environment.get("execution_environment_id") not in {None, identity}
                or not set(values["symbols"]) <= set(fixed.symbols)
                or not fixed.start <= output_start < output_end <= fixed.end
            ):
                raise QuantGatewayInputError("已发布 Dataset 的固定依赖或范围超出受管授权。")
            fixed.verify()
        primary = describe(opened.data, str(prepared["daily_prices"]["version_id"]), identity)
    preflight(selected, expanded=expanded)
    return {
        "contract": "wealth-os.data-preparation/v2",
        "workspace_key": values["workspace_key"],
        "plan_id": prepared["daily_prices"]["plan_id"],
        "version_id": primary.version_id,
        "data_name": "daily_prices",
        "history_mode": primary.history_mode,
        "source_identity": identity,
        "physical_rows": primary.physical_rows,
        "prepared_inputs": prepared,
    }
